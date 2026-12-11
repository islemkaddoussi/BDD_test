"""Contrôle négatif : vérifie que les tests générés détectent vraiment une erreur.

Principe : dans chaque scénario, on falsifie la valeur attendue d'un step « Then » (par exemple
« Logged in as » devient « ZZ_INEXISTANT_ZZ »), puis on ré-exécute. Un test qui vérifie réellement quelque chose
doit alors ÉCHOUER. Un test qui passe encore est « survivant » : il ne vérifie pas ce que son scénario annonce.
Aucun appel au LLM : seulement une ré-exécution du navigateur.

Limites : seuls les steps « Then » positifs avec une valeur entre guillemets sont falsifiés (un « I do not see
"X" » ne l'est pas, il passerait trivialement), un scénario par run, et un seul step par scénario (le dernier).

Usage :
    python -m src.negative_control --app automationexercise --only ae_connexion,ae_panier
Résultat : results/negctl_<story>.json
"""
import argparse
import json
import re
from pathlib import Path

from src import run as rn

ROOT = Path(__file__).resolve().parent.parent
BOGUS = "ZZ_INEXISTANT_ZZ"
SC_RE = re.compile(r"^\s*(?:Scenario Outline|Scenario):\s*(.+?)\s*$")
STEP_RE = re.compile(r"^\s*(Given|When|Then|And|But)\s+(.+?)\s*$")
QUOTED = re.compile(r'"([^"]*)"')
NEGATIVE = re.compile(
    r"\b(not|no|never|without|absent|disappear\w*|hidden|gone|cannot|empty|none"
    r"|pas|jamais|aucune?|sans|absente?|disparaît|disparait|disparu\w*|vide|invisible|masquée?|cachée?|introuvable)\b"
    r"|n't\b|\bn['’]\w+\s+plus\b", re.I)


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-zà-ÿ]", "", s.lower())


def mutate_feature(text: str, skip: set[str] | None = None) -> tuple[str, list[dict]]:
    """Retourne (feature falsifiée, [{scenario, step, mutated, ignored}]). Falsifie le dernier step Then positif
    ayant une valeur entre guillemets, dans chaque scénario. `skip` : noms normalisés de scénarios à ne pas falsifier
    (ceux qui échouent déjà : leur échec ne prouverait rien)."""
    lines = text.splitlines()
    names, target, kind, current = [], {}, "given", None
    for i, line in enumerate(lines):
        m = SC_RE.match(line)
        if m:
            current, kind = m.group(1), "given"
            names.append(current)
            target[current] = None
            continue
        m = STEP_RE.match(line)
        if m and current:
            kw, body = m.groups()
            if kw in ("Given", "When", "Then"):
                kind = kw.lower()
            if kind == "then" and QUOTED.search(body) and not NEGATIVE.search(QUOTED.sub("", body)):
                target[current] = i
    info = []
    for name in names:
        i = target[name]
        ignored = i is not None and norm(name) in (skip or set())
        step = STEP_RE.match(lines[i]).group(2) if i is not None else None
        if i is not None and not ignored:
            lines[i] = QUOTED.sub(f'"{BOGUS}"', lines[i], count=1)
        info.append({"scenario": name, "step": step, "mutated": i is not None and not ignored, "ignored": ignored})
    return "\n".join(lines) + "\n", info


def classify(result: dict | None) -> str:
    """détecté / survivant / indéterminé / non applicable, d'après le résultat d'exécution du scénario falsifié."""
    if result is None:
        return "indéterminé"
    if result["status"] == "réussi":
        return "survivant"
    text = (result.get("cause", "") + " " + result.get("detail", ""))
    if "stepdefinitionnotfound" in text.lower().replace(" ", "") or "step definition is not found" in text.lower():
        return "non applicable"          # le step n'est pas paramétré par la valeur : la falsification n'a rien changé
    return "détecté" if BOGUS in text else "indéterminé"   # échec qui ne cite pas la valeur falsifiée : cause incertaine


def run_negative(feature: Path, app: str) -> dict:
    stem = feature.stem
    steps_file = ROOT / "steps" / f"test_{stem}.py"
    if not steps_file.exists():
        raise SystemExit(f"{steps_file} introuvable : générez d'abord les steps.")
    original = ROOT / "results" / f"run_{stem}.json"
    failed_before = set()
    if original.exists():           # un scénario déjà en échec ne peut pas prouver que son test détecte une erreur
        failed_before = {norm(r["scenario"].removeprefix("test_"))
                         for r in json.loads(original.read_text(encoding="utf-8"))["scenarios"] if r["status"] != "réussi"}
    mutated, scenarios = mutate_feature(feature.read_text(encoding="utf-8"), failed_before)
    out = {"story": stem, "scenarios": []}
    if not any(s["mutated"] for s in scenarios):
        out["scenarios"] = [{**s, "statut": "ignoré (échec initial)" if s["ignored"] else "non mutable", "cause": ""} for s in scenarios]
        out.update(mutables=0, detectes=0, survivants=0, indetermines=0, non_applicables=0,
                   ignores=sum(s["ignored"] for s in scenarios), score_pct=None)
        return out

    mut_stem = f"_mut_{stem}"
    mut_feature = ROOT / "features" / f"{mut_stem}.feature"
    mut_test = ROOT / "steps" / f"test_{mut_stem}.py"
    temp = [mut_feature, mut_test, ROOT / "results" / f"run_{mut_stem}.json",
            ROOT / "results" / f"junit_{mut_stem}.xml", ROOT / "reports" / f"{mut_stem}.html"]
    try:
        mut_feature.write_text(mutated, encoding="utf-8")
        code = steps_file.read_text(encoding="utf-8")
        mut_test.write_text(re.sub(r'scenarios\(".*?"\)', f'scenarios("../features/{mut_feature.name}")', code),
                            encoding="utf-8")
        summary = rn.run(mut_feature, app, quiet=True)
    finally:
        for f in temp:
            f.unlink(missing_ok=True)

    by_name = {norm(r["scenario"].removeprefix("test_")): r for r in summary["scenarios"]}
    for s in scenarios:
        result = by_name.get(norm(s["scenario"]))
        status = classify(result) if s["mutated"] else ("ignoré (échec initial)" if s["ignored"] else "non mutable")
        cause = (result or {}).get("cause", "")[:200] if status in ("indéterminé", "survivant") else ""
        out["scenarios"].append({**s, "statut": status, "cause": cause})
    count = lambda k: sum(s["statut"] == k for s in out["scenarios"])
    mutables = count("détecté") + count("survivant") + count("indéterminé")
    out.update(mutables=mutables, detectes=count("détecté"), survivants=count("survivant"),
               indetermines=count("indéterminé"), non_applicables=count("non applicable"),
               ignores=count("ignoré (échec initial)"),
               score_pct=round(100 * count("détecté") / mutables, 1) if mutables else None)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Contrôle négatif : les tests détectent-ils une valeur attendue fausse ?")
    ap.add_argument("--app", required=True)
    ap.add_argument("--only", help="noms de stories séparés par des virgules (défaut : toutes les features)")
    args = ap.parse_args()
    feats = sorted(p for p in (ROOT / "features").glob("*.feature") if not p.stem.startswith("_mut_"))
    if args.only:
        wanted = {s.strip() for s in args.only.split(",")}
        feats = [p for p in feats if p.stem in wanted]
    for feature in feats:
        print(f"\n##### contrôle négatif : {feature.stem} #####")
        res = run_negative(feature, args.app)
        (ROOT / "results").mkdir(exist_ok=True)
        (ROOT / "results" / f"negctl_{feature.stem}.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        for s in res["scenarios"]:
            print(f"   [{s['statut']}] {s['scenario']}" + (f" -> {s['cause']}" if s.get("cause") else ""))
        print(f"-> tests qui détectent l'erreur : {res['detectes']}/{res['mutables']}"
              + (f" ({res['score_pct']} %)" if res["score_pct"] is not None else "")
              + f" ; survivants : {res['survivants']} ; indéterminés : {res['indetermines']}")


if __name__ == "__main__":
    main()