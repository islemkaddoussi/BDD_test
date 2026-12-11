import os

import pytest

from src import evaluate as ev


# ---------- parsing ----------

def test_parse_feature_scenarios_tags_and_step_types(feature_text):
    scs = ev.parse_feature(feature_text)
    assert [s["name"] for s in scs] == ["Ajouter un produit", "Voir le panier"]
    assert scs[0]["tags"] == ["AC1"]
    assert scs[1]["tags"] == ["AC2", "AC3"]
    # And/But héritent du type précédent, le mot-clé d'origine est conservé
    assert [(s["keyword"], s["type"]) for s in scs[1]["steps"]] == [
        ("Given", "given"), ("When", "when"), ("And", "when"), ("Then", "then"), ("But", "then")]


def test_parse_feature_ignores_steps_before_first_scenario():
    assert ev.parse_feature("Feature: x\n  Given orphelin\n") == []


def test_parse_story_criteria_numbering_and_section_end(story_text):
    assert ev.parse_story_criteria(story_text) == {
        "AC1": "Ajouter un produit", "AC2": "Voir le panier", "AC3": "Supprimer un produit"}


def test_parse_story_criteria_english_header_and_none():
    assert ev.parse_story_criteria("## Acceptance criteria\n1. a\n") == {"AC1": "a"}
    assert ev.parse_story_criteria("# Titre\n1. pas de section\n") == {}


def test_norm_removes_punctuation_and_case():
    assert ev.norm("Ajouter, un Produit !") == "ajouterunproduit"
    assert ev.norm("Écran d'accueil") == "écrandaccueil"


# ---------- clarté ----------

def _sc(steps, name="S", tags=("AC1",)):
    return {"name": name, "tags": list(tags), "steps": [{"keyword": k, "type": k.lower(), "text": t} for k, t in steps]}


GOOD = [("Given", "a"), ("When", "b"), ("Then", "c")]


def test_clarity_all_rules_pass_for_good_scenario():
    assert all(ev.clarity_checks(_sc(GOOD), ["S"]).values())


@pytest.mark.parametrize("steps,rule", [
    ([("When", "b"), ("Given", "a"), ("Then", "c")], "commence_par_given"),
    ([("Given", "a"), ("Then", "c"), ("When", "b")], "ordre_given_when_then"),
    ([("Given", "a"), ("Given", "a2"), ("Then", "c")], "a_when_et_then"),
    ([("Given", "a"), ("When", "b")], "longueur_3_a_8_steps"),
    ([("Given", "a"), ("When", "b"), ("Then", "x" * 121)], "steps_courts"),
    ([("Given", "a"), ("When", "je clique sur #submit"), ("Then", "c")], "sans_detail_technique"),
    ([("Given", "a"), ("When", "je saisis \"\""), ("Then", "c")], "sans_chaine_vide"),
    ([("Given", "a"), ("When", "b"), ("Then", "1"), ("Then", "2"), ("Then", "3"), ("Then", "4")], "au_plus_3_then"),
])
def test_clarity_each_rule_can_fail(steps, rule):
    assert ev.clarity_checks(_sc(steps), ["S"])[rule] is False


def test_clarity_duplicate_title_and_missing_tag():
    assert ev.clarity_checks(_sc(GOOD), ["S", "S"])["titre_unique"] is False
    assert ev.clarity_checks(_sc(GOOD, tags=("smoke",)), ["S"])["tag_critere"] is False


def test_clarity_technical_detail_urls():
    assert ev.clarity_checks(_sc([("Given", "https://x.com"), ("When", "b"), ("Then", "c")]), ["S"])["sans_detail_technique"] is False


def test_evaluate_clarity_score_and_empty():
    r = ev.evaluate_clarity([_sc(GOOD)])
    assert r["score_regles_pct"] == 100.0 and r["scenarios"][0]["echecs"] == []
    r = ev.evaluate_clarity([_sc(GOOD, tags=())])
    assert r["score_regles_pct"] == 90.0 and r["scenarios"][0]["echecs"] == ["tag_critere"]
    assert ev.evaluate_clarity([])["score_regles_pct"] == 0.0


# ---------- modèle du juge ----------

def test_judge_model_without_override(monkeypatch):
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    monkeypatch.setenv("GROQ_MODEL", "gen")
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    with ev.judge_model() as (model, distinct):
        assert (model, distinct) == ("gen", False)


def test_judge_model_override_is_restored(monkeypatch):
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    monkeypatch.setenv("GROQ_MODEL", "gen")
    monkeypatch.setenv("JUDGE_MODEL", "juge")
    with ev.judge_model() as (model, distinct):
        assert (model, distinct) == ("juge", True) and os.environ["GROQ_MODEL"] == "juge"
    assert os.environ["GROQ_MODEL"] == "gen"


def test_judge_model_restored_even_on_error_and_unset(monkeypatch):
    monkeypatch.setattr(ev, "resolve_provider", lambda: "ollama")
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("JUDGE_MODEL", "juge")
    with pytest.raises(RuntimeError):
        with ev.judge_model():
            raise RuntimeError("boom")
    assert "OLLAMA_MODEL" not in os.environ


def test_judge_model_same_model_is_not_distinct(monkeypatch):
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    monkeypatch.setenv("GROQ_MODEL", "m")
    monkeypatch.setenv("JUDGE_MODEL", "m")
    with ev.judge_model() as (_, distinct):
        assert distinct is False


# ---------- juge LLM ----------

ROWS = '{"scenarios": [{"clarte": 5, "non_ambiguite": 4, "atomicite": 3}, {"clarte": 3, "non_ambiguite": 3, "atomicite": 3}]}'


def test_llm_judge_parses_json_even_with_noise(project, monkeypatch):
    (project / "prompts" / "judge_clarity.md").write_text("Note : <<FEATURE>>", encoding="utf-8")
    seen = {}

    def fake(system, user, max_tokens=0):
        seen["user"] = user
        return "Voici :\n" + ROWS + "\nfin", "groq"

    monkeypatch.setattr(ev, "complete", fake)
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    r = ev.llm_judge("Feature: X")
    assert "Feature: X" in seen["user"]
    assert r["moyenne_sur_5"] == 3.5 and r["fournisseur"] == "groq"


def test_llm_judge_never_raises(project, monkeypatch):
    (project / "prompts" / "judge_clarity.md").write_text("<<FEATURE>>", encoding="utf-8")
    monkeypatch.setattr(ev, "complete", lambda *a, **k: ("pas du json", "groq"))
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    assert "erreur" in ev.llm_judge("x")


# ---------- classification des échecs ----------

@pytest.mark.parametrize("cause,expected", [
    ("Executable doesn't exist at /x", "environnement"),
    ("fixture 'locate' not found", "fixture manquante"),
    ("Page.goto: invalid URL", "navigation"),
    ("net::ERR_NAME_NOT_RESOLVED", "navigation"),
    ("Timeout 10000ms exceeded", "élément introuvable"),
    ("strict mode violation", "élément introuvable"),
    ("AttributeError: x", "erreur dans le code"),
    ("AssertionError: expected", "assertion fausse"),
    ("???", "autre"),
])
def test_classify_failure(cause, expected):
    assert expected in ev.classify_failure(cause)


# ---------- exécutabilité ----------

def test_evaluate_execution_full(project, write_json):
    (project / "steps" / "test_cart.py").write_text(
        'from pytest_bdd import given, when\n\n@given("a")\ndef a(): pass\n\n@when("b")\ndef b(): pass\n', encoding="utf-8")
    write_json(project / "results" / "run_cart.json", {
        "total": 3, "passed": 1, "pass_rate": 0.33,
        "scenarios": [{"scenario": "s1", "status": "réussi", "cause": ""},
                      {"scenario": "s2", "status": "échoué", "cause": "Timeout 1ms"},
                      {"scenario": "s3", "status": "erreur", "cause": "fixture 'page' not found"}]})
    write_json(project / "results" / "generation_cart.json", {"attempts": 2})
    write_json(project / "results" / "steps_cart.json", {"attempts": 1})
    r = ev.evaluate_execution("cart", [("given", "a"), ("when", "b"), ("then", "c"), ("then", "c")])
    assert r["steps_definis_pct"] == 66.7 and r["steps_sans_definition"] == ["c"]
    assert (r["scenarios_total"], r["scenarios_reussis"], r["taux_reussite_pct"]) == (3, 1, 33.0)
    assert sum(r["causes_echecs"].values()) == 2
    assert (r["essais_generation_scenarios"], r["essais_generation_steps"]) == (2, 1)


def test_evaluate_execution_without_files(project):
    r = ev.evaluate_execution("none", [("given", "a")])
    assert r["steps_definis_pct"] is None and r["taux_reussite_pct"] is None
    assert r["essais_generation_scenarios"] is None


# ---------- couverture ----------

CRIT = {"AC1": "a", "AC2": "b", "AC3": "c"}


def test_coverage_structural_and_verified(project, write_json, feature_text):
    scs = ev.parse_feature(feature_text)
    write_json(project / "results" / "run_cart.json", {"scenarios": [
        {"scenario": "test_ajouter_un_produit", "status": "réussi"},
        {"scenario": "test_voir_le_panier", "status": "échoué"}]})
    r = ev.evaluate_coverage(CRIT, scs, "cart")
    assert r["criteres_couverts"] == 3 and r["couverture_pct"] == 100.0
    assert r["couverture_verifiee_pct"] == 33.3        # seul AC1 est vérifié : AC2/AC3 reposent sur un scénario en échec
    assert r["scenarios_par_critere"] == {"AC1": 1, "AC2": 1, "AC3": 1}


def test_coverage_strict_all_scenarios_must_pass(project, write_json):
    scs = [{"name": "A", "tags": ["AC1"], "steps": []}, {"name": "B", "tags": ["AC1"], "steps": []}]
    write_json(project / "results" / "run_x.json", {"scenarios": [
        {"scenario": "test_a", "status": "réussi"}, {"scenario": "test_b", "status": "échoué"}]})
    assert ev.evaluate_coverage({"AC1": "x"}, scs, "x")["couverture_verifiee_pct"] == 0.0


def test_coverage_untagged_unknown_and_uncovered(project):
    scs = [{"name": "Sans tag", "tags": [], "steps": []}, {"name": "Tag faux", "tags": ["AC9"], "steps": []}]
    r = ev.evaluate_coverage(CRIT, scs, "nope")
    assert r["scenarios_sans_tag"] == ["Sans tag"] and r["tags_inconnus"] == ["AC9"]
    assert r["criteres_non_couverts"] == ["AC1", "AC2", "AC3"] and r["couverture_pct"] == 0.0
    assert r["couverture_verifiee_pct"] is None        # aucune exécution disponible


def test_coverage_without_criteria(project):
    r = ev.evaluate_coverage({}, [], "x")
    assert r["couverture_pct"] is None and r["criteres_total"] == 0


def test_pct_formatting():
    assert ev.pct(None).startswith("n/a")
    assert ev.pct(50.0) == "50.0 %"