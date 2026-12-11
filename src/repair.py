"""Réparation automatique des steps : quand des scénarios échouent à l'exécution, on renvoie au LLM
le code, les scénarios en échec et les erreurs, puis on ré-exécute. On garde la meilleure version.

Usage (en général appelé par le pipeline avec --repair N) :
    python -m src.repair --feature features/cart.feature --app saucedemo --rounds 2
"""
import argparse
import json
import re
from pathlib import Path

from src import run as rn
from src.build_steps import (HEADER, add_missing_step_types, build_prompt, check_code, extract_python,
                             feature_steps, steps_max_tokens)
from src.llm import LLMError, complete

ROOT = Path(__file__).resolve().parent.parent
SYSTEM = "Tu écris uniquement du code Python (pytest-bdd + Playwright) valide, sans commentaire autour."

REPAIR_HINTS = """Causes d'échec fréquentes :
- Un step « Given » de préparation (connexion, produit déjà dans le panier...) qui répète une action déjà faite
  par un autre step, ou qui suppose qu'on est sur une page où on n'est pas : ajoute `page.goto(...)` si besoin,
  et teste l'état avant d'agir (par ex. cliquer « Add to cart » seulement si ce bouton est visible).
- Un bouton qui change de libellé après un clic (« Add to cart » devient « Remove ») : ne le cherche plus sous l'ancien nom.
- Un champ de connexion cherché alors que la page n'est plus celle de connexion.
- Un élément désigné comme « button » alors que c'est un lien (ou l'inverse), par exemple « View Cart » : vérifie
  son rôle dans l'inventaire, ou utilise locate(nom), qui ne dépend pas du rôle.
- Un sélecteur ou une URL qui ne correspond pas à l'inventaire."""


def repair_prompt(feature_text: str, app: str, code: str, failing: list[dict]) -> str:
    failures = "\n\n".join(
        f"Scénario : {s['scenario']}\nErreur : {s['cause']}\nTrace :\n{s.get('detail') or '(non disponible)'}"
        for s in failing
    )
    return (
        build_prompt(feature_text, app)
        + "\n\nCODE ACTUEL DES STEPS (les tests ont été exécutés) :\n```python\n" + code + "\n```\n\n"
        + "SCÉNARIOS EN ÉCHEC :\n" + failures + "\n\n" + REPAIR_HINTS + "\n\n"
        + "Corrige le code pour que ces scénarios réussissent sans casser ceux qui réussissent. "
          "Renvoie le fichier complet dans un seul bloc ```python."
    )


def _write(steps_file: Path, feature: Path, code: str) -> None:
    steps_file.write_text(HEADER + code + f'\n\n\nscenarios("../features/{feature.name}")\n', encoding="utf-8")


def _body(steps_file: Path) -> str:
    """Code du fichier de steps sans l'en-tête ni la ligne scenarios(...), pour le renvoyer au LLM."""
    text = steps_file.read_text(encoding="utf-8").removeprefix(HEADER)
    return re.sub(r"^\s*scenarios\(.*\)\s*$", "", text, flags=re.M).strip()


def repair(feature: Path, app: str, summary: dict, rounds: int = 2) -> tuple[dict, dict]:
    """Retourne (meilleur résumé d'exécution, infos de réparation). Le fichier de steps contient la meilleure version."""
    stem = feature.stem
    steps_file = ROOT / "steps" / f"test_{stem}.py"
    feature_text = feature.read_text(encoding="utf-8")
    steps = feature_steps(feature_text)

    best_code, best = _body(steps_file), summary
    info = {"avant_pct": round(100 * summary["pass_rate"], 1), "tours": 0, "historique": []}

    for r in range(1, rounds + 1):
        failing = [s for s in best["scenarios"] if s["status"] != "réussi"]
        if not failing:
            break
        raw, provider = complete(SYSTEM, repair_prompt(feature_text, app, best_code, failing), max_tokens=steps_max_tokens())
        code = re.sub(r"^\s*scenarios\(.*\)\s*$", "", extract_python(raw), flags=re.M).strip()
        try:
            code, _ = add_missing_step_types(code, steps)
        except SyntaxError:
            pass
        problem = check_code(code, steps)
        if problem:                                   # réponse inutilisable : on garde la meilleure version
            info["historique"].append({"tour": r, "resultat": "code invalide", "detail": problem[:200]})
            continue
        _write(steps_file, feature, code)
        info["tours"] = r
        new = rn.run(feature, app)
        info["historique"].append({"tour": r, "reussis_avant": best["passed"], "reussis_apres": new["passed"]})
        was_ok = {x["scenario"] for x in best["scenarios"] if x["status"] == "réussi"}
        now_ok = {x["scenario"] for x in new["scenarios"] if x["status"] == "réussi"}
        regressed = sorted(was_ok - now_ok)           # un scénario qui réussissait ne doit pas se mettre à échouer
        if regressed:
            info["historique"][-1]["regression"] = regressed
        if new["passed"] > best["passed"] and not regressed:
            best_code, best = code, new
        else:                                         # pas d'amélioration (ou régression) : retour à la meilleure version
            _write(steps_file, feature, best_code)
            (ROOT / "results" / f"run_{stem}.json").write_text(
                json.dumps(best, ensure_ascii=False, indent=2), encoding="utf-8")
    info["apres_pct"] = round(100 * best["pass_rate"], 1)
    return best, info


def main() -> None:
    ap = argparse.ArgumentParser(description="Réparation automatique des steps après une exécution")
    ap.add_argument("--feature", required=True)
    ap.add_argument("--app", required=True)
    ap.add_argument("--rounds", type=int, default=2)
    args = ap.parse_args()
    feature = Path(args.feature)
    summary = json.loads((ROOT / "results" / f"run_{feature.stem}.json").read_text(encoding="utf-8"))
    try:
        best, info = repair(feature, args.app, summary, args.rounds)
    except LLMError as e:
        raise SystemExit(f"Réparation impossible : {e}")
    print(f"[ok] réussite {info['avant_pct']} % -> {info['apres_pct']} % en {info['tours']} tour(s)")


if __name__ == "__main__":
    main()