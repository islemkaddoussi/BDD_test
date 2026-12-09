"""Enchaîne génération des scénarios, génération des steps, exécution et évaluation
sur plusieurs user stories, puis écrit un tableau récapitulatif.

Usage :
    python -m src.pipeline --app saucedemo                      # toutes les stories de stories/
    python -m src.pipeline --app saucedemo --only login,cart    # certaines stories
    python -m src.pipeline --app saucedemo --reuse              # réutilise les .feature et steps déjà générés
    python -m src.pipeline --app saucedemo --judge              # ajoute la note du juge LLM
Résultat : results/summary.csv (ouvrable dans Excel) et results/summary.md
"""
import argparse
import csv
import json
import time
from pathlib import Path

from src import build_steps as bs
from src import evaluate as ev
from src import generate as gen
from src import repair as rp
from src import run as rn
from src.llm import LLMError

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = [
    "story", "statut", "scenarios", "clarte_regles_pct", "clarte_juge_sur_5", "steps_definis_pct",
    "taux_reussite_pct", "couverture_pct", "couverture_verifiee_pct",
    "avant_reparation_pct", "tours_reparation",
    "essais_scenarios", "essais_steps", "causes_echecs", "erreur",
]
NUMERIC = ["clarte_regles_pct", "clarte_juge_sur_5", "steps_definis_pct", "taux_reussite_pct",
           "couverture_pct", "couverture_verifiee_pct"]


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def flatten(r: dict) -> dict:
    c, e, v = r["clarte"], r["executabilite"], r["couverture"]
    return {
        "scenarios": r["scenarios"],
        "clarte_regles_pct": c["score_regles_pct"],
        "clarte_juge_sur_5": c.get("llm_juge", {}).get("moyenne_sur_5"),
        "steps_definis_pct": e["steps_definis_pct"],
        "taux_reussite_pct": e["taux_reussite_pct"],
        "couverture_pct": v["couverture_pct"],
        "couverture_verifiee_pct": v["couverture_verifiee_pct"],
        "essais_scenarios": e["essais_generation_scenarios"],
        "essais_steps": e["essais_generation_steps"],
        "causes_echecs": "; ".join(f"{n} x {k}" for k, n in e.get("causes_echecs", {}).items()),
    }


def process(story: Path, app: str, reuse_features: bool, reuse_steps: bool, judge: bool, language: str | None,
            repair_rounds: int = 0) -> dict:
    stem = story.stem
    feature = ROOT / "features" / f"{stem}.feature"
    steps_file = ROOT / "steps" / f"test_{stem}.py"
    row = {"story": stem, "statut": "ok"}
    stage = "génération des scénarios"
    try:
        if not (reuse_features and feature.exists()):
            text, info = gen.generate_feature(story.read_text(encoding="utf-8"), app, language)
            feature.parent.mkdir(exist_ok=True)
            feature.write_text(text, encoding="utf-8")
            write_json(ROOT / "results" / f"generation_{stem}.json", info)
        stage = "génération des steps"
        if not (reuse_steps and steps_file.exists()):
            code, info = bs.build_steps(feature, app)
            steps_file.write_text(code, encoding="utf-8")
            write_json(ROOT / "results" / f"steps_{stem}.json", info)
        stage = "exécution"
        run_summary = rn.run(feature, app)
        for sc in run_summary["scenarios"]:
            print(f"   [{sc['status']}] {sc['scenario']}" + (f" -> {sc['cause'][:160]}" if sc["cause"] else ""))
        if repair_rounds and run_summary["pass_rate"] < 1:
            stage = "réparation des steps"
            print(f"   -> réparation automatique ({repair_rounds} tour(s) max)...")
            try:
                run_summary, rep_info = rp.repair(feature, app, run_summary, repair_rounds)
                write_json(ROOT / "results" / f"repair_{stem}.json", rep_info)
                row["avant_reparation_pct"] = rep_info["avant_pct"]
                row["tours_reparation"] = rep_info["tours"]
                print(f"   -> {rep_info['avant_pct']} % -> {rep_info['apres_pct']} %")
            except LLMError as e:       # LLM indisponible (limite de requêtes...) : on garde le résultat non réparé
                print(f"   -> réparation impossible, résultat conservé : {' '.join(str(e).split())[:120]}")
        stage = "évaluation"
        result = ev.evaluate(story, feature, judge)
        write_json(ROOT / "results" / f"eval_{stem}.json", result)
        row.update(flatten(result))
    except (Exception, SystemExit) as e:  # une story en échec ne doit pas arrêter les autres
        row["statut"] = f"échec : {stage}"
        row["erreur"] = " ".join(str(e).split())[:200]
    return row


def write_summary(rows: list[dict]) -> str:
    (ROOT / "results").mkdir(exist_ok=True)
    with open(ROOT / "results" / "summary.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(rows)

    ok = [r for r in rows if r["statut"] == "ok"]
    means = {}
    for k in NUMERIC:
        vals = [r[k] for r in ok if r.get(k) is not None]
        means[k] = round(sum(vals) / len(vals), 1) if vals else "n/a"
    lines = ["| " + " | ".join(COLUMNS[:9]) + " |", "|" + "---|" * 9]
    for r in rows:
        lines.append("| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in COLUMNS[:9]) + " |")
    lines.append("| **moyenne** | | | " + " | ".join(str(means[k]) for k in NUMERIC[:2]) + " | "
                 + " | ".join(str(means[k]) for k in NUMERIC[2:]) + " |")
    before = [r["avant_reparation_pct"] for r in ok if r.get("avant_reparation_pct") is not None]
    if before:
        lines.append(f"\nRéparation automatique : réussite moyenne des stories réparées {round(sum(before) / len(before), 1)} % avant "
                     f"-> {round(sum(r['taux_reussite_pct'] for r in ok if r.get('avant_reparation_pct') is not None) / len(before), 1)} % après.")
    table = "\n".join(lines)
    (ROOT / "results" / "summary.md").write_text(table + "\n", encoding="utf-8")
    return table


def main() -> None:
    ap = argparse.ArgumentParser(description="Pipeline complet sur plusieurs user stories")
    ap.add_argument("--app", required=True)
    ap.add_argument("--only", help="noms de stories séparés par des virgules (sans .md)")
    ap.add_argument("--reuse", action="store_true", help="réutilise les .feature et steps existants")
    ap.add_argument("--regen-steps", action="store_true",
                    help="réutilise les .feature existants mais régénère les steps")
    ap.add_argument("--pause", type=int, default=0,
                    help="secondes d'attente entre deux stories (utile avec les limites de requêtes de Groq)")
    ap.add_argument("--repair", type=int, default=0, metavar="N",
                    help="si des scénarios échouent, tente jusqu'à N réparations automatiques des steps par le LLM")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--language", default=None)
    args = ap.parse_args()

    stories = sorted(p for p in (ROOT / "stories").glob("*.md") if p.stem.lower() != "readme")
    if args.only:
        wanted = {s.strip() for s in args.only.split(",")}
        stories = [p for p in stories if p.stem in wanted]
    if not stories:
        raise SystemExit("Aucune story trouvée dans stories/")

    reuse_features = args.reuse or args.regen_steps
    reuse_steps = args.reuse and not args.regen_steps
    rows = []
    for i, story in enumerate(stories):
        if i and args.pause:
            time.sleep(args.pause)
        print(f"\n##### {story.stem} #####")
        row = process(story, args.app, reuse_features, reuse_steps, args.judge, args.language, args.repair)
        print(f"-> {row['statut']}" + (f" ({row['erreur']})" if row.get("erreur") else ""))
        rows.append(row)

    print("\n" + write_summary(rows))
    print("\n[ok] results/summary.csv et results/summary.md")


if __name__ == "__main__":
    main()