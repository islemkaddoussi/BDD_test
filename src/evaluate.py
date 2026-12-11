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
import os
import re
from contextlib import contextmanager
from pathlib import Path

from src.build_steps import feature_steps, step_patterns, undefined_steps
from src.llm import complete, resolve_provider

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


MODEL_VAR = {"groq": "GROQ_MODEL", "ollama": "OLLAMA_MODEL", "anthropic": "ANTHROPIC_MODEL"}


@contextmanager
def judge_model():
    """Si JUDGE_MODEL est défini, le juge utilise ce modèle (chez le même fournisseur) au lieu de celui qui génère
    les scénarios : un modèle qui note son propre travail est indulgent. Retourne (modèle utilisé, distinct ?)."""
    provider = resolve_provider()
    var = MODEL_VAR[provider]
    generator = os.getenv(var)
    judge = os.getenv("JUDGE_MODEL")
    if not judge:
        yield generator, False
        return
    os.environ[var] = judge
    try:
        yield judge, judge != generator
    finally:
        if generator is None:
            os.environ.pop(var, None)
        else:
            os.environ[var] = generator


JUDGE_CONTEXT = """

CONTEXTE MÉTIER (à utiliser pour juger) :
User story et critères d'acceptation :
<<STORY>>

En plus des trois notes demandées ci-dessus, ajoute dans chaque objet de "scenarios" le champ
"fidelite" (entier de 1 à 5) : le scénario vérifie-t-il réellement le critère d'acceptation indiqué par son tag
@AC<n> (5 = oui, fidèlement ; 1 = hors sujet ou tag incohérent) ? Le reste du format JSON est inchangé."""


def llm_judge(feature_text: str, story_text: str | None = None) -> dict:
    """Note chaque scénario de 1 à 5 (clarté, non-ambiguïté, atomicité) avec un LLM.
    Si la story est fournie, le juge reçoit aussi ses critères d'acceptation (contexte métier) et note la
    « fidélité » de chaque scénario au critère qu'il déclare couvrir.
    Par défaut c'est le MÊME modèle que celui qui génère (biais d'auto-évaluation) ; JUDGE_MODEL permet d'en changer."""
    prompt = (ROOT / "prompts" / "judge_clarity.md").read_text(encoding="utf-8").replace("<<FEATURE>>", feature_text)
    if story_text:
        prompt += JUDGE_CONTEXT.replace("<<STORY>>", story_text.strip())
    try:
        with judge_model() as (model, distinct):
            raw, provider = complete("Tu réponds uniquement par un objet JSON valide.", prompt, max_tokens=2000)
        data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        rows = data["scenarios"]
        keys = ("clarte", "non_ambiguite", "atomicite")
        mean = sum(r[k] for r in rows for k in keys) / (len(rows) * len(keys))
        out = {"fournisseur": provider, "modele": model, "modele_distinct_du_generateur": distinct,
               "avec_contexte_story": bool(story_text), "moyenne_sur_5": round(mean, 2), "scenarios": rows}
        fid = [r["fidelite"] for r in rows if isinstance(r.get("fidelite"), (int, float))]
        if fid:
            out["fidelite_moyenne_sur_5"] = round(sum(fid) / len(fid), 2)
        return out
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

STOP = {"avec", "dans", "pour", "dont", "sans", "sont", "être", "peut", "doit", "plus", "vers", "chaque", "tout", "tous",
        "page", "that", "with", "from", "when", "then", "given", "the", "and", "user", "utilisateur", "affiche",
        "afficher", "voir", "vois", "suis", "sur", "les", "des", "une", "est", "que", "qui", "pas"}
SUSPECT_BELOW = 0.2         # moins de 20 % des mots significatifs du critère retrouvés dans le scénario


def _tokens(text: str) -> set[str]:
    """Mots significatifs, tronqués à 5 lettres (racine grossière : « panier »/« paniers », « search »/« searching »)."""
    words = re.findall(r"[0-9a-zà-ÿ]+", text.lower())
    return {w[:5] for w in words if len(w) >= 4 and w not in STOP}


def tag_coherence(criteria: dict[str, str], scenarios: list[dict]) -> list[dict]:
    """Limite n°2 : la couverture repose sur les tags @AC<n> écrits par le LLM. Contrôle lexical (approximatif) :
    un scénario dont le texte partage très peu de mots avec le critère qu'il déclare couvrir est signalé « à vérifier »
    (avec le critère qui lui correspond le mieux, s'il y en a un). Ce n'est pas une preuve, juste une alerte."""
    ctoks = {ac: _tokens(text) for ac, text in criteria.items()}
    suspects = []
    for sc in scenarios:
        stoks = _tokens(sc["name"] + " " + " ".join(st["text"] for st in sc["steps"]))
        score = {ac: (len(t & stoks) / len(t) if t else 1.0) for ac, t in ctoks.items()}
        for tag in sc["tags"]:
            if tag in score and score[tag] < SUSPECT_BELOW:
                best = max(score, key=score.get)
                suspects.append({"scenario": sc["name"], "tag": tag, "similarite": round(score[tag], 2),
                                 "mieux_correspond": best if best != tag and score[best] >= SUSPECT_BELOW else None})
    return suspects


COVERAGE_NOTE = (
    "« Couvert » = au moins un scénario porte le tag du critère (déclaratif). « Vérifié » exige que TOUS les scénarios "
    "de ce critère réussissent : choix volontairement strict, car un critère n'est garanti que si chacun de ses "
    "scénarios passe ; un seul échec laisse une partie du critère non démontrée. « Partiel » (au moins un scénario "
    "réussi) est donné en plus pour mesurer l'écart.")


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

    ok = lambda sc: status.get(norm(sc["name"])) == "réussi"
    covered = [ac for ac, scs in by_ac.items() if scs]
    verified = [ac for ac in covered if all(ok(sc) for sc in by_ac[ac])] if run else None
    partial = [ac for ac in covered if any(ok(sc) for sc in by_ac[ac])] if run else None
    share = lambda items: (round(100 * len(items) / len(criteria), 1) if criteria else None) if run else None
    return {
        "criteres_total": len(criteria),
        "criteres_couverts": len(covered),
        "couverture_pct": round(100 * len(covered) / len(criteria), 1) if criteria else None,
        "criteres_non_couverts": [ac for ac in criteria if ac not in covered],
        "couverture_verifiee_pct": share(verified),
        "couverture_partielle_pct": share(partial),
        "criteres_partiellement_verifies": [ac for ac in (partial or []) if ac not in (verified or [])],
        "scenarios_par_critere": {ac: len(scs) for ac, scs in by_ac.items()},
        "scenarios_sans_tag": untagged,
        "tags_inconnus": sorted(unknown_tags),
        "tags_suspects": tag_coherence(criteria, scenarios),
        "note_methode": COVERAGE_NOTE,
    }


# ---------- programme ----------

LIMITES = {
    "clarte": "Le score de clarté mesure des règles structurelles (ordre Given/When/Then, longueur, absence de détail "
              "technique...), pas la clarté ressentie par un lecteur humain ; le juge LLM n'est qu'un second indicateur.",
    "couverture": "La couverture dépend des tags @AC<n> posés par le LLM : « tags_suspects » signale les incohérences "
                  "probables, mais seule une relecture humaine les confirme.",
    "juge": "Le juge LLM reçoit la story et ses critères (contexte métier), mais il reste un modèle : sa note est un "
            "indicateur, pas une vérité ; utiliser JUDGE_MODEL pour un juge distinct du générateur.",
}


def evaluate(story: Path, feature: Path, judge: bool = False) -> dict:
    feature_text = feature.read_text(encoding="utf-8")
    story_text = story.read_text(encoding="utf-8")
    scenarios = parse_feature(feature_text)
    result = {
        "story": str(story), "feature": str(feature), "scenarios": len(scenarios),
        "clarte": evaluate_clarity(scenarios),
        "executabilite": evaluate_execution(feature.stem, feature_steps(feature_text)),
        "couverture": evaluate_coverage(parse_story_criteria(story_text), scenarios, feature.stem),
        "limites": LIMITES,
    }
    if judge:
        result["clarte"]["llm_juge"] = llm_judge(feature_text, story_text)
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
        if "fidelite_moyenne_sur_5" in j:
            print(f"  Fidélité aux critères (juge, avec la story) : {j['fidelite_moyenne_sur_5']}/5")
    print(f"\nEXÉCUTABILITÉ : steps définis {pct(e['steps_definis_pct'])} ; scénarios réussis "
          f"{e.get('scenarios_reussis', '?')}/{e.get('scenarios_total', '?')} ({pct(e['taux_reussite_pct'])})")
    for cause, n in e.get("causes_echecs", {}).items():
        print(f"  - échecs : {n} x {cause}")
    print(f"  Essais de génération : scénarios {e['essais_generation_scenarios']}, steps {e['essais_generation_steps']}")
    print(f"\nCOUVERTURE : {v['criteres_couverts']}/{v['criteres_total']} critères ({pct(v['couverture_pct'])}) ; "
          f"vérifiée (stricte) : {pct(v['couverture_verifiee_pct'])} ; partielle : {pct(v.get('couverture_partielle_pct'))}")
    for t in v.get("tags_suspects", []):
        hint = f" (correspond mieux à {t['mieux_correspond']})" if t["mieux_correspond"] else ""
        print(f"  - tag à vérifier : « {t['scenario']} » porte @{t['tag']} mais s'en rapproche peu{hint}")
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