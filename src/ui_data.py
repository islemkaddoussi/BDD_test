"""Logique de l'interface (app.py), sans aucune dépendance à Streamlit : construire la configuration d'une
application à partir d'un formulaire, écrire les stories, lancer le pipeline, lire les résultats, et
enregistrer / rejouer des démonstrations.

Une démo enregistrée est un dossier demos/<nom>/ : copie des résultats, des .feature, des steps, de la config
et des stories d'une exécution. La rejouer ne nécessite ni LLM, ni navigateur, ni accès au site.

Enregistrer l'exécution courante en ligne de commande :
    python -m src.ui_data snapshot --name saucedemo_final --app saucedemo --url https://www.saucedemo.com \
        --stories cart,checkout,inventory_sort,login,logout
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEMOS = ROOT / "demos"

STORY_TEMPLATE = """# Panier

**En tant qu'** utilisateur connecté,
**je veux** ajouter un produit à mon panier,
**afin de** préparer ma commande.

## Critères d'acceptation

1. Quand l'utilisateur ajoute un produit au panier, le compteur du panier indique 1.
2. Le panier affiche les produits que l'utilisateur a ajoutés.

---

# Déconnexion

**En tant qu'** utilisateur connecté,
**je veux** me déconnecter,
**afin de** protéger mon compte.

## Critères d'acceptation

1. Après la déconnexion, l'utilisateur revient sur la page de connexion.
"""


# ---------- configuration de l'application ----------

def slugify(text: str, default: str = "story") -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower().strip().replace("é", "e").replace("è", "e").replace("ê", "e")
               .replace("à", "a").replace("ç", "c").replace("ô", "o").replace("î", "i").replace("ù", "u"))
    return s.strip("_") or default


def app_name_from_url(url: str) -> str:
    host = urlparse(url if "://" in url else "https://" + url).hostname or ""
    host = host.removeprefix("www.")
    return slugify(host.split(".")[0] if host else "", default="app")


def build_config(url: str, language: str = "français", login: dict | None = None,
                 locked_user: dict | None = None, wrong_password: str | None = None,
                 pages: list[str] | None = None, extra_test_data: dict | None = None) -> dict:
    """Configuration au format de config/<app>.yaml. `login` : url, username_field, password_field,
    submit_button, username, password (None si l'application n'a pas de connexion)."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    cfg: dict = {"name": app_name_from_url(url), "base_url": base, "language": language}
    path = urlparse(url).path or "/"
    test_data: dict = {}
    if login:
        # Les libellés et l'identifiant sont nettoyés (une espace en fin de champ est une faute de saisie fréquente) ;
        # le mot de passe est conservé tel quel.
        login = {**login, **{k: login[k].strip() for k in ("url", "username_field", "password_field",
                                                          "submit_button", "username") if login.get(k)}}
        cfg["login"] = {
            "url": login.get("url") or path,
            "username_field": login["username_field"], "password_field": login["password_field"],
            "submit_button": login["submit_button"],
            "username": login["username"], "password": login["password"],
        }
        test_data["valid_user"] = {"username": login["username"], "password": login["password"]}
        if locked_user and locked_user.get("username"):
            test_data["locked_user"] = {"username": locked_user["username"],
                                        "password": locked_user.get("password") or login["password"]}
        test_data["wrong_password"] = wrong_password or "wrong_password_123"
    test_data.update(extra_test_data or {})          # données propres à l'application (comptes, termes, formulaires...)
    cfg["test_data"] = test_data
    cfg["pages_to_discover"] = [p.strip() for p in (pages or []) if p.strip()] or ([] if login else [path])
    return cfg


def write_config(cfg: dict) -> Path:
    out = ROOT / "config" / f"{cfg['name']}.yaml"
    out.parent.mkdir(exist_ok=True)
    out.write_text("# Généré par l'interface (app.py).\n" + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False),
                   encoding="utf-8")
    return out


# ---------- user stories ----------

def parse_stories(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Sépare le texte saisi en stories (séparées par une ligne « --- »). Le nom vient du titre « # ... ».
    Retourne ([(nom, markdown)], avertissements)."""
    stories, warnings, used = [], [], set()
    blocks = [b.strip() for b in re.split(r"^\s*---+\s*$", text, flags=re.M) if b.strip()]
    for i, block in enumerate(blocks, 1):
        m = re.search(r"^#\s+(.+)$", block, re.M)
        stem = slugify(m.group(1), default=f"story_{i}") if m else f"story_{i}"
        base, n = stem, 2
        while stem in used:
            stem, n = f"{base}_{n}", n + 1
        used.add(stem)
        if not re.search(r"^#+\s*(crit[èe]res d'acceptation|acceptance criteria)", block, re.I | re.M):
            warnings.append(f"« {stem} » : pas de section « ## Critères d'acceptation » (la couverture ne sera pas mesurée).")
        elif not re.search(r"^\s*\d+[.)]\s+\S", block, re.M):
            warnings.append(f"« {stem} » : les critères d'acceptation doivent être numérotés (1. 2. 3.).")
        stories.append((stem, block + "\n"))
    return stories, warnings


def write_stories(stories: list[tuple[str, str]]) -> list[str]:
    folder = ROOT / "stories"
    folder.mkdir(exist_ok=True)
    for stem, md in stories:
        (folder / f"{stem}.md").write_text(md, encoding="utf-8")
    return [s for s, _ in stories]


# ---------- exécution ----------

NOISE = ("PytestUnknownMarkWarning", "getattr(pytest.mark", "warnings summary", "docs.pytest.org",
         "Generated html report")


def is_noise(line: str) -> bool:
    s = line.strip()
    return not s or any(k in s for k in NOISE) or s.startswith((".venv", "D:\\")) or s == "mark"


def run_command(cmd: list[str], on_line=None) -> int:
    """Lance une commande dans le dossier du projet et transmet chaque ligne de sortie à on_line."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    for line in proc.stdout:
        if on_line:
            on_line(line.rstrip())
    return proc.wait()


def discover_cmd(app: str) -> list[str]:
    return [sys.executable, "-u", "-m", "src.discover", "--config", f"config/{app}.yaml"]


def pipeline_cmd(app: str, stories: list[str], repair: int = 2, judge: bool = False, pause: int = 0) -> list[str]:
    cmd = [sys.executable, "-u", "-m", "src.pipeline", "--app", app, "--only", ",".join(stories)]
    if repair:
        cmd += ["--repair", str(repair)]
    if judge:
        cmd.append("--judge")
    if pause:
        cmd += ["--pause", str(pause)]
    return cmd


def negctl_cmd(app: str, stories: list[str]) -> list[str]:
    return [sys.executable, "-u", "-m", "src.negative_control", "--app", app, "--only", ",".join(stories)]


# ---------- lecture des résultats ----------

def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _text(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


def load_run(base: Path = ROOT, only: list[str] | None = None) -> list[dict]:
    """Une entrée par story évaluée (results/eval_<story>.json), avec tout ce qu'il faut pour l'afficher."""
    out = []
    for f in sorted((base / "results").glob("eval_*.json")):
        stem = f.stem.removeprefix("eval_")
        if only is not None and stem not in only:
            continue
        ev = json.loads(f.read_text(encoding="utf-8"))
        run, rep = _json(base / "results" / f"run_{stem}.json"), _json(base / "results" / f"repair_{stem}.json")
        neg = _json(base / "results" / f"negctl_{stem}.json")
        c, e, v = ev["clarte"], ev["executabilite"], ev["couverture"]
        final = e.get("taux_reussite_pct")
        out.append({
            "story": stem,
            "scenarios": ev["scenarios"],
            "reussite_finale": final,
            "reussite_avant": rep["avant_pct"] if rep else final,
            "tours_reparation": rep["tours"] if rep else 0,
            "couverture_verifiee": v.get("couverture_verifiee_pct"),
            "couverture": v.get("couverture_pct"),
            "couverture_partielle": v.get("couverture_partielle_pct"),
            "tags_suspects": v.get("tags_suspects", []),
            "fidelite_juge": c.get("llm_juge", {}).get("fidelite_moyenne_sur_5"),
            "clarte_regles": c.get("score_regles_pct"),
            "clarte_juge": c.get("llm_juge", {}).get("moyenne_sur_5"),
            "steps_definis": e.get("steps_definis_pct"),
            "essais_scenarios": e.get("essais_generation_scenarios"),
            "essais_steps": e.get("essais_generation_steps"),
            "clarte_details": c.get("scenarios", []),
            "juge_details": c.get("llm_juge", {}).get("scenarios", []),
            "juge_info": {k: c.get("llm_juge", {}).get(k) for k in ("fournisseur", "modele", "modele_distinct_du_generateur")},
            "execution": (run or {}).get("scenarios", []),
            "causes": e.get("causes_echecs", {}),
            "criteres_non_couverts": v.get("criteres_non_couverts", []),
            "feature": _text(base / "features" / f"{stem}.feature"),
            "steps_code": _text(base / "steps" / f"test_{stem}.py"),
            "story_md": _text(base / "stories" / f"{stem}.md"),
            "rapport_html": base / "reports" / f"{stem}.html" if (base / "reports" / f"{stem}.html").exists() else None,
            "reparation": rep,
            "controle_negatif": neg,
            "negctl_pct": neg["score_pct"] if neg else None,
        })
    return out


def _mean(rows: list[dict], key: str):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return round(sum(vals) / len(vals), 1) if vals else None


def summarize(rows: list[dict]) -> dict:
    keys = ("reussite_finale", "reussite_avant", "couverture_verifiee", "couverture", "clarte_regles",
            "clarte_juge", "steps_definis", "negctl_pct")
    s = {k: _mean(rows, k) for k in keys}
    s["stories"] = len(rows)
    s["scenarios"] = sum(r["scenarios"] for r in rows)
    return s


# ---------- démos enregistrées ----------

def _provider_info() -> dict:
    try:
        from src.llm import resolve_provider
        provider = resolve_provider()
    except Exception:
        return {"provider": None, "model": None}
    model = {"groq": os.getenv("GROQ_MODEL"), "ollama": os.getenv("OLLAMA_MODEL"),
             "anthropic": os.getenv("ANTHROPIC_MODEL")}.get(provider)
    return {"provider": provider, "model": model}


def _secrets(app: str) -> list[tuple[str, str]]:
    """Valeurs à masquer dans une démo : mots de passe et adresses e-mail de connexion (d'après config/<app>.yaml)."""
    cfg = yaml.safe_load((ROOT / "config" / f"{app}.yaml").read_text(encoding="utf-8")) if (ROOT / "config" / f"{app}.yaml").exists() else {}
    cfg = cfg or {}
    users = [cfg.get("login") or {}, (cfg.get("test_data") or {}).get("valid_user") or {}]
    out = {}
    for u in users:
        pw, name = u.get("password"), u.get("username")
        if isinstance(pw, str) and len(pw) >= 4:
            out[pw] = "********"
        if isinstance(name, str) and "@" in name and not name.endswith("@example.com"):
            out[name] = "user@example.com"
    return sorted(out.items(), key=lambda kv: -len(kv[0]))


def redact_secrets(folder: Path, app: str) -> int:
    """Remplace, dans tous les fichiers texte d'un dossier de démo, les identifiants de connexion par des valeurs
    factices. Retourne le nombre de fichiers modifiés."""
    secrets, changed = _secrets(app), 0
    for f in folder.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in {".feature", ".py", ".yaml", ".yml", ".json", ".md", ".txt", ".html", ".xml"}:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        new = text
        for old, repl in secrets:
            new = new.replace(old, repl)
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def save_snapshot(name: str, app: str, url: str, stories: list[str], note: str = "") -> Path:
    """Copie les fichiers de l'exécution courante dans demos/<name>/ pour pouvoir la rejouer."""
    dest = DEMOS / slugify(name, default="demo")
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "results").mkdir(parents=True)
    for stem in stories:
        pat = re.compile(rf"^(eval|run|repair|negctl|generation|steps|junit)_{re.escape(stem)}(_derniere_reponse)?\.(json|xml|txt)$")
        for f in (ROOT / "results").glob("*"):
            if pat.match(f.name):
                shutil.copy2(f, dest / "results" / f.name)
        for src, sub in ((ROOT / "features" / f"{stem}.feature", "features"), (ROOT / "steps" / f"test_{stem}.py", "steps"),
                         (ROOT / "stories" / f"{stem}.md", "stories"), (ROOT / "reports" / f"{stem}.html", "reports")):
            if src.exists():
                (dest / sub).mkdir(exist_ok=True)
                shutil.copy2(src, dest / sub / src.name)
    if (ROOT / "config" / f"{app}.yaml").exists():
        (dest / "config").mkdir()
        shutil.copy2(ROOT / "config" / f"{app}.yaml", dest / "config")
    if (ROOT / "inventory" / app).exists():
        shutil.copytree(ROOT / "inventory" / app, dest / "inventory" / app)
    redact_secrets(dest, app)
    meta = {"name": dest.name, "app": app, "url": url, "stories": stories, "note": note,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"), **_provider_info()}
    (dest / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def list_snapshots() -> list[dict]:
    metas = []
    for f in sorted(DEMOS.glob("*/meta.json")) if DEMOS.exists() else []:
        metas.append(json.loads(f.read_text(encoding="utf-8")))
    return metas


def load_snapshot(name: str) -> tuple[dict, list[dict]]:
    base = DEMOS / name
    meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
    return meta, load_run(base, meta["stories"])


def main() -> None:
    ap = argparse.ArgumentParser(description="Enregistrer l'exécution courante comme démo rejouable")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("snapshot")
    sp.add_argument("--name", required=True)
    sp.add_argument("--app", required=True)
    sp.add_argument("--url", default="")
    sp.add_argument("--stories", required=True, help="noms de stories séparés par des virgules")
    sp.add_argument("--note", default="")
    args = ap.parse_args()
    dest = save_snapshot(args.name, args.app, args.url, [s.strip() for s in args.stories.split(",") if s.strip()], args.note)
    print(f"[ok] démo enregistrée dans {dest}")


if __name__ == "__main__":
    main()