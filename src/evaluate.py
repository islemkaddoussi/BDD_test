"""Évaluation d'un .feature selon les trois critères du sujet : clarté, exécutabilité, couverture.

Usage :
    python -m src.evaluate --story stories/login.md --feature features/login.feature
    python -m src.evaluate --story stories/login.md --feature features/login.feature --judge   # + LLM juge

Entrées lues : le .feature, la story, steps/test_<nom>.py, results/run_<nom>.json (src.run),
results/generation_<nom>.json et results/steps_<nom>.json (si présents).
Sortie : résumé affiché + results/eval_<nom>.json
"""
import argparse
import json
import re
from pathlib import Path

from src.build_steps import feature_steps, step_patterns, undefined_steps
from src.llm import complete

ROOT = Path(__file__).resolve().parent.parent

SC_RE = re.compile(r"^\s*(?:Scenario Outline|Scenario):\s*(.+?)\s*$")
STEP_LINE = re.compile(r"^\s*(Given|When|Then|And|But)\s+(.+?)\s*$")
TECH = re.compile(r"(#[A-Za-z][\w-]*|//\w|\bxpath\b|\bcss\b|\bselector\b|https?://|\bdiv\b|\bclass=|\bid=)", re.I)
ORDER = {"given": 0, "when": 1, "then": 2}


# ---------- lecture des fichiers ----------

def parse_feature(text: str) -> list[dict]:
    """Liste de scénarios : nom, tags, steps (mot-clé, type effectif, texte)."""
    scenarios, tags, cur, last = [], [], None, "given"
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("@"):
            tags += re.findall(r"@(\w+)", s)
            continue
        m = SC_RE.match(line)
        if m:
            cur = {"name": m.group(1), "tags": tags, "steps": []}
            scenarios.append(cur)
            tags, last = [], "given"
            continue
        m = STEP_LINE.match(line)
        if m and cur is not None:
            kw, body = m.groups()
            if kw in ("Given", "When", "Then"):
                last = kw.lower()
            cur["steps"].append({"keyword": kw, "type": last, "text": body})
    return scenarios


def parse_story_criteria(text: str) -> dict[str, str]:
    """Critères d'acceptation numérotés de la story -> {"AC1": "...", ...}."""
    criteria, in_section = {}, False
    for line in text.splitlines():
        if re.match(r"^#+\s*(crit[èe]res d'acceptation|acceptance criteria)", line.strip(), re.I):
            in_section = True
            continue
        if in_section and line.startswith("#"):
            break
        m = re.match(r"^\s*(\d+)[.)]\s+(.+)$", line) if in_section else None
        if m:
            criteria[f"AC{m.group(1)}"] = m.group(2).strip()
    return criteria


def load_json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-zà-ÿ]", "", s.lower())


# ---------- 1. clarté ----------

def clarity_checks(sc: dict, names: list[str]) -> dict[str, bool]:
    steps = sc["steps"]
    types = [s["type"] for s in steps]
    order = [ORDER[t] for t in types]
    return {
        "commence_par_given": bool(types) and types[0] == "given",
        "ordre_given_when_then": order == sorted(order),
        "a_when_et_then": "when" in types and "then" in types,
        "longueur_3_a_8_steps": 3 <= len(steps) <= 8,
        "steps_courts": all(len(s["text"]) <= 120 for s in steps),
        "sans_detail_technique": not any(TECH.search(s["text"]) for s in steps),
        "sans_chaine_vide": not any('""' in s["text"] for s in steps),
        "au_plus_3_then": types.count("then") <= 3,
        "titre_unique": names.count(sc["name"]) == 1,
        "tag_critere": any(re.fullmatch(r"AC\d+", t) for t in sc["tags"]),
    }


def evaluate_clarity(scenarios: list[dict]) -> dict:
    names = [s["name"] for s in scenarios]
    per_scenario, passed, total = [], 0, 0
    for sc in scenarios:
        checks = clarity_checks(sc, names)
        passed += sum(checks.values())
        total += len(checks)
        per_scenario.append({"scenario": sc["name"], "echecs": [k for k, ok in checks.items() if not ok]})
    return {
        "score_regles_pct": round(100 * passed / total, 1) if total else 0.0,
        "scenarios": per_scenario,
    }


def llm_judge(feature_text: str) -> dict:
    """Note chaque scénario de 1 à 5 (clarté, non-ambiguïté, atomicité) avec un LLM."""
    prompt = (ROOT / "prompts" / "judge_clarity.md").read_text(encoding="utf-8").replace("<<FEATURE>>", feature_text)
    try:
        raw, provider = complete("Tu réponds uniquement par un objet JSON valide.", prompt, max_tokens=2000)
        data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        rows = data["scenarios"]
        keys = ("clarte", "non_ambiguite", "atomicite")
        mean = sum(r[k] for r in rows for k in keys) / (len(rows) * len(keys))
        return {"fournisseur": provider, "moyenne_sur_5": round(mean, 2), "scenarios": rows}
    except Exception as e:  # juge facultatif : ne doit jamais bloquer l'évaluation
        return {"erreur": f"{type(e).__name__}: {e}"}


# ---------- 2. exécutabilité ----------

def classify_failure(cause: str) -> str:
    c = cause.lower()
    if "executable doesn't exist" in c:
        return "environnement (navigateur absent)"
    if "fixture" in c and "not found" in c:
        return "configuration de test (fixture manquante : conftest.py à jour ?)"
    if "invalid url" in c or "net::err" in c:
        return "navigation (adresse invalide ou injoignable)"
    if "timeout" in c or "waiting for" in c or "strict mode" in c:
        return "élément introuvable ou ambigu / attente dépassée"
    if any(k in c for k in ("unsupported type", "attributeerror", "typeerror", "valueerror", "nameerror")):
        return "erreur dans le code des steps"
    if "assert" in c:
        return "assertion fausse"
    return "autre"


def evaluate_execution(stem: str, steps: list[tuple[str, str]]) -> dict:
    out: dict = {}
    test_file = ROOT / "steps" / f"test_{stem}.py"
    if test_file.exists():
        unique = list(dict.fromkeys(steps))
        missing = undefined_steps(unique, step_patterns(test_file.read_text(encoding="utf-8")))
        out["steps_definis_pct"] = round(100 * (len(unique) - len(missing)) / len(unique), 1) if unique else 0.0
        out["steps_sans_definition"] = [t for _, t in missing]
    else:
        out["steps_definis_pct"] = None

    run = load_json(ROOT / "results" / f"run_{stem}.json")
    if run:
        fails = [s for s in run["scenarios"] if s["status"] != "réussi"]
        causes: dict[str, int] = {}
        for s in fails:
            k = classify_failure(s["cause"])
            causes[k] = causes.get(k, 0) + 1
        out.update(scenarios_total=run["total"], scenarios_reussis=run["passed"],
                   taux_reussite_pct=round(100 * run["pass_rate"], 1), causes_echecs=causes)
    else:
        out["taux_reussite_pct"] = None

    gen = load_json(ROOT / "results" / f"generation_{stem}.json")
    stp = load_json(ROOT / "results" / f"steps_{stem}.json")
    out["essais_generation_scenarios"] = gen["attempts"] if gen else None
    out["essais_generation_steps"] = stp["attempts"] if stp else None
    return out


# ---------- 3. couverture ----------

def evaluate_coverage(criteria: dict[str, str], scenarios: list[dict], stem: str) -> dict:
    run = load_json(ROOT / "results" / f"run_{stem}.json")
    status = {}
    if run:
        for r in run["scenarios"]:
            status[norm(r["scenario"].removeprefix("test_"))] = r["status"]

    by_ac: dict[str, list[dict]] = {ac: [] for ac in criteria}
    untagged, unknown_tags = [], set()
    for sc in scenarios:
        acs = [t for t in sc["tags"] if re.fullmatch(r"AC\d+", t)]
        if not acs:
            untagged.append(sc["name"])
        for ac in acs:
            if ac in by_ac:
                by_ac[ac].append(sc)
            else:
                unknown_tags.add(ac)

    covered = [ac for ac, scs in by_ac.items() if scs]
    verified = [ac for ac in covered
                if all(status.get(norm(sc["name"])) == "réussi" for sc in by_ac[ac])] if run else None
    return {
        "criteres_total": len(criteria),
        "criteres_couverts": len(covered),
        "couverture_pct": round(100 * len(covered) / len(criteria), 1) if criteria else None,
        "criteres_non_couverts": [ac for ac in criteria if ac not in covered],
        "couverture_verifiee_pct": (round(100 * len(verified) / len(criteria), 1) if criteria else None) if run else None,
        "scenarios_par_critere": {ac: len(scs) for ac, scs in by_ac.items()},
        "scenarios_sans_tag": untagged,
        "tags_inconnus": sorted(unknown_tags),
    }


# ---------- programme ----------

def evaluate(story: Path, feature: Path, judge: bool = False) -> dict:
    feature_text = feature.read_text(encoding="utf-8")
    scenarios = parse_feature(feature_text)
    result = {
        "story": str(story), "feature": str(feature), "scenarios": len(scenarios),
        "clarte": evaluate_clarity(scenarios),
        "executabilite": evaluate_execution(feature.stem, feature_steps(feature_text)),
        "couverture": evaluate_coverage(parse_story_criteria(story.read_text(encoding="utf-8")), scenarios, feature.stem),
    }
    if judge:
        result["clarte"]["llm_juge"] = llm_judge(feature_text)
    return result


def pct(x) -> str:
    return "n/a (lancez d'abord src.run)" if x is None else f"{x} %"


def show(r: dict) -> None:
    c, e, v = r["clarte"], r["executabilite"], r["couverture"]
    print(f"\n=== Évaluation de {r['feature']} ({r['scenarios']} scénarios) ===")
    print(f"\nCLARTÉ : {c['score_regles_pct']} % des règles respectées")
    for s in c["scenarios"]:
        if s["echecs"]:
            print(f"  - {s['scenario']} : {', '.join(s['echecs'])}")
    j = c.get("llm_juge")
    if j:
        print("  Juge LLM : " + (f"{j['moyenne_sur_5']}/5" if "moyenne_sur_5" in j else f"indisponible ({j['erreur']})"))
    print(f"\nEXÉCUTABILITÉ : steps définis {pct(e['steps_definis_pct'])} ; scénarios réussis "
          f"{e.get('scenarios_reussis', '?')}/{e.get('scenarios_total', '?')} ({pct(e['taux_reussite_pct'])})")
    for cause, n in e.get("causes_echecs", {}).items():
        print(f"  - échecs : {n} x {cause}")
    print(f"  Essais de génération : scénarios {e['essais_generation_scenarios']}, steps {e['essais_generation_steps']}")
    print(f"\nCOUVERTURE : {v['criteres_couverts']}/{v['criteres_total']} critères ({pct(v['couverture_pct'])}) ; "
          f"vérifiée par exécution : {pct(v['couverture_verifiee_pct'])}")
    if v["criteres_non_couverts"]:
        print(f"  - non couverts : {', '.join(v['criteres_non_couverts'])}")
    if v["scenarios_sans_tag"]:
        print(f"  - sans tag de critère : {', '.join(v['scenarios_sans_tag'])}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Clarté, exécutabilité et couverture d'un .feature")
    ap.add_argument("--story", required=True)
    ap.add_argument("--feature", required=True)
    ap.add_argument("--judge", action="store_true", help="ajoute une notation par un LLM juge (clarté)")
    args = ap.parse_args()
    feature = Path(args.feature)
    r = evaluate(Path(args.story), feature, args.judge)
    out = ROOT / "results" / f"eval_{feature.stem}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    show(r)
    print(f"\n[ok] {out}")


if __name__ == "__main__":
    main()