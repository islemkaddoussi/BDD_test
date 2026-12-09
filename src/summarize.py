"""Reconstitue results/summary.csv et summary.md à partir des évaluations déjà produites
(results/eval_<story>.json et, s'il existe, results/repair_<story>.json), sans appeler le LLM
ni relancer les tests. Utile après plusieurs runs partiels (--only).

Usage :
    python -m src.summarize
"""
import json

from src.pipeline import ROOT, flatten, write_summary


def main() -> None:
    results = ROOT / "results"
    rows = []
    for f in sorted(results.glob("eval_*.json")):
        stem = f.stem.removeprefix("eval_")
        row = {"story": stem, "statut": "ok", **flatten(json.loads(f.read_text(encoding="utf-8")))}
        rep = results / f"repair_{stem}.json"
        if rep.exists():
            data = json.loads(rep.read_text(encoding="utf-8"))
            row["avant_reparation_pct"] = data["avant_pct"]
            row["tours_reparation"] = data["tours"]
        rows.append(row)
    if not rows:
        raise SystemExit("Aucun results/eval_*.json trouvé : lancez d'abord src.pipeline.")
    print(write_summary(rows))
    print("\n[ok] results/summary.csv et results/summary.md")


if __name__ == "__main__":
    main()