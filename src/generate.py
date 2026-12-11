"""Génération de scénarios Gherkin (.feature) à partir d'une user story, avec un LLM.

Usage :
    python -m src.generate --story stories/login.md
    python -m src.generate --story stories/login.md --app saucedemo     # utilise l'inventaire découvert
    python -m src.generate --story stories/login.md --language anglais
"""
import argparse
import json
import re
from pathlib import Path

import yaml
from gherkin.parser import Parser

from src.llm import LLMError, complete

ROOT = Path(__file__).resolve().parent.parent
MAX_ATTEMPTS = 3

SYSTEM = "Tu génères uniquement du Gherkin valide, sans commentaire autour."


def load_config(app: str | None) -> dict:
    """Charge config/<app>.yaml (vide si pas d'application)."""
    if not app:
        return {}
    path = ROOT / "config" / f"{app}.yaml"
    if not path.exists():
        raise SystemExit(f"Configuration introuvable : {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def format_test_data(cfg: dict) -> str:
    """Met en forme les données de test de la configuration pour le prompt."""
    data = cfg.get("test_data")
    if not data:
        return "(aucune donnée de test fournie)"
    lines = []
    for key, value in data.items():
        if isinstance(value, dict):
            lines.append(f"- {key} : " + ", ".join(f"{k} = {v}" for k, v in value.items()))
        else:
            lines.append(f"- {key} : {value}")
    return "\n".join(lines)


MAX_SIMILAR = 8


def compress_lines(entries: list[tuple[str, str, str]]) -> list[str]:
    """Réduit la taille de l'inventaire envoyé au LLM. entries : (rôle, libellé, ligne).
    - les lignes identiques sont fusionnées (« × 34 ») ;
    - au-delà de MAX_SIMILAR éléments de même rôle et libellé (ex. 34 boutons « Add to cart » de contextes
      différents), les suivants sont résumés en une ligne : les exemples listés montrent le motif à suivre."""
    out, first, count, group, skipped = [], {}, {}, {}, {}
    for role, label, line in entries:
        if line in first:
            count[line] += 1
            continue
        key = (role, label)
        if group.get(key, 0) >= MAX_SIMILAR:
            skipped[key] = skipped.get(key, 0) + 1
            continue
        group[key] = group.get(key, 0) + 1
        first[line], count[line] = len(out), 1
        out.append(line)
    for line, i in first.items():
        if count[line] > 1:
            out[i] += f" (× {count[line]})"
    for (role, label), n in skipped.items():
        out.append(f"  - … et {n} autres {role} « {label} » semblables (même libellé, contextes différents ; "
                   f"utiliser .first ou le motif des exemples ci-dessus)")
    return out


def load_inventory_summary(app: str | None) -> str:
    """Résume l'inventaire (libellés, rôles, messages observés) pour le prompt."""
    if not app:
        return "(aucun inventaire fourni)"
    folder = ROOT / "inventory" / app
    if not folder.exists():
        raise SystemExit(f"Inventaire introuvable : {folder}. Lancez d'abord src.discover.")
    lines = []
    for f in sorted(folder.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        lines.append(f"Page « {data['title']} » ({data['url']}) :")
        entries = []
        for el in data["elements"]:
            if el["label"]:
                extra = ""
                if el.get("options"):
                    extra += " options : " + " | ".join(f"« {o} »" for o in el["options"])
                if el.get("revealed_by"):
                    extra += f" (visible seulement après un clic sur « {el['revealed_by']} »)"
                entries.append((el["role"], el["label"], f"  - {el['role']} « {el['label']} »{extra}"))
        lines += compress_lines(entries)
        for m in data.get("messages", []):
            lines.append(f"  - message observé : « {m} »")
        for pr in data.get("probes", []):
            msgs = " | ".join(pr["messages"]) if pr["messages"] else "aucun message affiché"
            stay = "reste sur la page de connexion" if pr["stayed_on_login_page"] else f"va sur {pr['url_after']}"
            lines.append(f"  - essai réel « {pr['case']} » -> message : « {msgs} » ; {stay}")
    return "\n".join(lines)


def extract_gherkin(text: str) -> str:
    """Récupère le contenu du bloc ```gherkin (ou, à défaut, tout le texte)."""
    m = re.search(r"```(?:gherkin|feature)?\s*\n(.*?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip() + "\n"


def validate_gherkin(text: str) -> str | None:
    """Retourne None si valide, sinon le message d'erreur du parseur."""
    try:
        doc = Parser().parse(text)
    except Exception as e:  # CompositeParserException et autres
        return str(e)
    feature = doc.get("feature")
    if not feature:
        return "Aucune ligne 'Feature:' trouvée."
    scenarios = [c for c in feature["children"] if "scenario" in c]
    if not scenarios:
        return "Aucun scénario trouvé."
    return None


def generate_feature(story_text: str, app: str | None = None, language: str | None = None) -> tuple[str, dict]:
    """Retourne (contenu .feature, informations de génération).
    Langue : argument > config de l'application > français."""
    cfg = load_config(app)
    language = language or cfg.get("language") or "français"
    template = (ROOT / "prompts" / "generate_feature.md").read_text(encoding="utf-8")
    prompt = template.format(
        language=language,
        story=story_text,
        test_data=format_test_data(cfg),
        inventory=load_inventory_summary(app),
    )
    info = {"attempts": 0, "provider": None, "errors": []}
    user = prompt
    for attempt in range(1, MAX_ATTEMPTS + 1):
        raw, provider = complete(SYSTEM, user)
        info.update(attempts=attempt, provider=provider)
        gherkin = extract_gherkin(raw)
        error = validate_gherkin(gherkin)
        if error is None:
            return gherkin, info
        info["errors"].append(error)
        user = (
            prompt
            + "\n\nTa réponse précédente est invalide pour le parseur Gherkin :\n"
            + error
            + "\n\nRéponse précédente :\n```gherkin\n"
            + gherkin
            + "```\nCorrige-la et renvoie le fichier complet dans un seul bloc ```gherkin."
        )
    raise LLMError(f"Gherkin toujours invalide après {MAX_ATTEMPTS} essais : {info['errors'][-1]}")


def main() -> None:
    ap = argparse.ArgumentParser(description="User story -> fichier .feature")
    ap.add_argument("--story", required=True, help="fichier .md de la user story")
    ap.add_argument("--app", help="nom de l'application (dossier inventory/<app>) pour utiliser l'inventaire")
    ap.add_argument("--language", default=None, help="langue des scénarios (défaut : celle de la config, sinon français)")
    args = ap.parse_args()

    story_path = Path(args.story)
    gherkin, info = generate_feature(story_path.read_text(encoding="utf-8"), args.app, args.language)

    out = ROOT / "features" / (story_path.stem + ".feature")
    out.parent.mkdir(exist_ok=True)
    out.write_text(gherkin, encoding="utf-8")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / f"generation_{story_path.stem}.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[ok] {out} (fournisseur : {info['provider']}, essais : {info['attempts']})")


if __name__ == "__main__":
    main()