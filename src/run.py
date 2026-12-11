"""Exécution des scénarios (pytest-bdd + Playwright) et résumé des résultats.

Usage :
    python -m src.run --feature features/login.feature --app saucedemo
    python -m src.run --feature features/login.feature --app saucedemo --headed
Résultat : results/run_<nom>.json (par scénario : réussi / échoué + cause), results/junit_<nom>.xml,
et reports/<nom>.html si pytest-html est installé.
"""
import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _safe_print(text: str) -> None:
    """Affiche sans planter si la console (cp1252 sous Windows) ne sait pas encoder certains caractères."""
    enc = sys.stdout.encoding or "utf-8"
    print(text.encode(enc, "replace").decode(enc, "replace"))


def _cause(problem) -> str:
    """Cause d'un échec : première ligne « E ... » de la trace pytest (le vrai message d'erreur),
    à défaut le message du rapport."""
    text = problem.text or ""
    for line in text.splitlines():
        if line.startswith("E ") and line[1:].strip():
            return line[1:].strip()
    lines = (problem.get("message") or text).strip().splitlines()
    return lines[0] if lines else ""


def _detail(problem) -> str:
    """Extrait utile de la trace pour réparer un step : lignes d'erreur « E ... » et lignes du fichier de steps
    (avec le code de la ligne fautive), sans les lignes internes de Playwright/pytest."""
    lines = (problem.text or "").splitlines()
    keep = []
    for i, line in enumerate(lines):
        if line.startswith("E ") or line.startswith(("steps\\", "steps/")):
            keep.append(line.rstrip())
            if line.startswith(("steps\\", "steps/")) and i + 1 < len(lines):
                keep.append(lines[i + 1].rstrip())
    return "\n".join(keep)[:1500]


def parse_junit(path: Path) -> list[dict]:
    results = []
    for case in ET.parse(path).getroot().iter("testcase"):
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        problem = failure if failure is not None else error
        if problem is not None:
            status = "échoué" if failure is not None else "erreur"
            cause = _cause(problem)
        elif skipped is not None:
            status, cause = "ignoré", skipped.get("message") or ""
        else:
            status, cause = "réussi", ""
        results.append({"scenario": case.get("name"), "status": status, "cause": cause[:300],
                        "detail": _detail(problem) if problem is not None else ""})
    return results


def run(feature: Path, app: str, headed: bool = False, quiet: bool = False) -> dict:
    stem = feature.stem
    test_file = ROOT / "steps" / f"test_{stem}.py"
    if not test_file.exists():
        raise SystemExit(f"{test_file} introuvable : lancez d'abord src.build_steps.")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "reports").mkdir(exist_ok=True)
    junit = ROOT / "results" / f"junit_{stem}.xml"

    junit.unlink(missing_ok=True)     # sinon une erreur de collecte relirait le rapport d'une exécution précédente
    cmd = [sys.executable, "-m", "pytest", str(test_file), f"--junitxml={junit}", "-q", "--tb=short"]
    try:
        import pytest_html  # noqa: F401
        cmd += [f"--html={ROOT / 'reports' / (stem + '.html')}", "--self-contained-html"]
    except ImportError:
        pass

    # pytest écrit en UTF-8 ; sans cela, Windows décode sa sortie en cp1252 et plante sur certains caractères.
    env = {**os.environ, "STORY2BDD_APP": app, "HEADED": "1" if headed else "0",
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out, err = proc.stdout or "", proc.stderr or ""
    if not quiet:
        _safe_print(out[-3000:])
    if not junit.exists():
        raise SystemExit("pytest n'a produit aucun résultat (erreur de collecte ?) :\n" + out[-1500:] + err[-1500:])

    scenarios = parse_junit(junit)
    passed = sum(s["status"] == "réussi" for s in scenarios)
    summary = {
        "feature": str(feature), "app": app,
        "total": len(scenarios), "passed": passed,
        "pass_rate": round(passed / len(scenarios), 2) if scenarios else 0.0,
        "scenarios": scenarios,
    }
    (ROOT / "results" / f"run_{stem}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Exécute les scénarios d'un .feature")
    ap.add_argument("--feature", required=True)
    ap.add_argument("--app", required=True)
    ap.add_argument("--headed", action="store_true", help="afficher le navigateur")
    args = ap.parse_args()
    s = run(Path(args.feature), args.app, args.headed)
    print(f"\n=== {s['passed']}/{s['total']} scénarios réussis ({int(s['pass_rate'] * 100)} %) ===")
    for sc in s["scenarios"]:
        print(f"  [{sc['status']}] {sc['scenario']}" + (f"\n      {sc['cause']}" if sc["cause"] else ""))


if __name__ == "__main__":
    main()