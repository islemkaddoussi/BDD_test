"""Tests des corrections apportées aux limites de l'évaluation (tags @AC, couverture stricte, juge)."""
from src import evaluate as ev

CRIT = {"AC1": "L'utilisateur peut ajouter un produit au panier",
        "AC2": "Le formulaire de contact refuse un e-mail invalide"}


def _sc(name, tags, texts=()):
    return {"name": name, "tags": tags, "steps": [{"keyword": "Given", "type": "given", "text": t} for t in texts]}


# ---------- limite 2 : cohérence des tags ----------

def test_tag_coherence_ok_when_words_match():
    sc = [_sc("Ajouter un produit au panier", ["AC1"], ["je vois le produit dans le panier"])]
    assert ev.tag_coherence(CRIT, sc) == []


def test_tag_coherence_flags_wrong_tag_and_suggests_better():
    sc = [_sc("Refuser un e-mail invalide dans le formulaire de contact", ["AC1"])]
    s = ev.tag_coherence(CRIT, sc)
    assert len(s) == 1 and s[0]["tag"] == "AC1" and s[0]["mieux_correspond"] == "AC2"


def test_tag_coherence_ignores_unknown_tag_and_untagged():
    assert ev.tag_coherence(CRIT, [_sc("x", ["AC9"]), _sc("y", [])]) == []


def test_coverage_reports_suspect_tags(project):
    r = ev.evaluate_coverage(CRIT, [_sc("Refuser un e-mail invalide du formulaire de contact", ["AC1"])], "none")
    assert r["tags_suspects"] and r["couverture_pct"] == 50.0


# ---------- limite 3 : couverture stricte, justifiée, + variante partielle ----------

def test_coverage_partial_vs_strict(project, write_json):
    scs = [_sc("A", ["AC1"]), _sc("B", ["AC1"]), _sc("C", ["AC2"])]
    write_json(project / "results" / "run_x.json", {"scenarios": [
        {"scenario": "test_a", "status": "réussi"}, {"scenario": "test_b", "status": "échoué"},
        {"scenario": "test_c", "status": "réussi"}]})
    r = ev.evaluate_coverage(CRIT, scs, "x")
    assert r["couverture_verifiee_pct"] == 50.0           # AC2 seulement
    assert r["couverture_partielle_pct"] == 100.0         # AC1 a au moins un scénario réussi
    assert r["criteres_partiellement_verifies"] == ["AC1"]
    assert "TOUS" in r["note_methode"]


def test_coverage_partial_none_without_run(project):
    assert ev.evaluate_coverage(CRIT, [_sc("A", ["AC1"])], "none")["couverture_partielle_pct"] is None


# ---------- limite 4 : juge avec contexte ----------

def test_judge_receives_story_and_returns_fidelity(project, monkeypatch):
    (project / "prompts" / "judge_clarity.md").write_text("Note : <<FEATURE>>", encoding="utf-8")
    seen = {}

    def fake(system, user, max_tokens=0):
        seen["user"] = user
        return ('{"scenarios": [{"clarte": 4, "non_ambiguite": 4, "atomicite": 4, "fidelite": 5},'
                ' {"clarte": 4, "non_ambiguite": 4, "atomicite": 4, "fidelite": 3}]}'), "groq"

    monkeypatch.setattr(ev, "complete", fake)
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    r = ev.llm_judge("Feature: F", "# Story\n1. Critère métier précis")
    assert "Critère métier précis" in seen["user"] and "fidelite" in seen["user"]
    assert r["avec_contexte_story"] is True and r["fidelite_moyenne_sur_5"] == 4.0 and r["moyenne_sur_5"] == 4.0


def test_judge_without_story_keeps_old_behaviour(project, monkeypatch):
    (project / "prompts" / "judge_clarity.md").write_text("<<FEATURE>>", encoding="utf-8")
    monkeypatch.setattr(ev, "complete", lambda *a, **k: ('{"scenarios": [{"clarte": 3, "non_ambiguite": 3, "atomicite": 3}]}', "groq"))
    monkeypatch.setattr(ev, "resolve_provider", lambda: "groq")
    r = ev.llm_judge("Feature: F")
    assert r["avec_contexte_story"] is False and "fidelite_moyenne_sur_5" not in r


def test_evaluate_end_to_end_includes_limits_and_template(project, feature_text, story_text, monkeypatch):
    (project / "stories" / "cart.md").write_text(story_text, encoding="utf-8")
    (project / "features" / "cart.feature").write_text(feature_text, encoding="utf-8")
    r = ev.evaluate(project / "stories" / "cart.md", project / "features" / "cart.feature")
    assert set(r["limites"]) == {"clarte", "couverture", "juge"}
    assert not list((project / "results").glob("revue_humaine*"))
    ev.show(r)                                              # l'affichage ne doit pas planter