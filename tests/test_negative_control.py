import json

from src import negative_control as nc

FEATURE = """\
Feature: F

  Scenario: Positif
    Given je suis sur la page
    When je cherche "robe"
    Then je vois le résultat "Blue Top"
    And je vois le titre "Produits"

  Scenario: Négatif seulement
    Given je suis sur la page
    When je valide
    Then je ne vois pas le message "Erreur"

  Scenario: Sans valeur
    Given je suis sur la page
    When je valide
    Then je vois un message
"""


def test_mutate_only_last_positive_then_with_value():
    text, info = nc.mutate_feature(FEATURE)
    by = {i["scenario"]: i for i in info}
    assert by["Positif"]["mutated"] and by["Positif"]["step"] == 'je vois le titre "Produits"'
    assert f'And je vois le titre "{nc.BOGUS}"' in text and '"Blue Top"' in text       # seul le dernier est falsifié
    assert not by["Négatif seulement"]["mutated"]      # assertion négative : falsifier la valeur n'aurait aucun sens
    assert not by["Sans valeur"]["mutated"]
    assert '"robe"' in text                            # les When ne sont jamais touchés


def test_mutate_skips_scenarios_already_failing():
    text, info = nc.mutate_feature(FEATURE, skip={nc.norm("Positif")})
    by = {i["scenario"]: i for i in info}
    assert by["Positif"]["ignored"] and not by["Positif"]["mutated"]
    assert nc.BOGUS not in text


def test_classify():
    assert nc.classify(None) == "indéterminé"
    assert nc.classify({"status": "réussi"}) == "survivant"
    assert nc.classify({"status": "échoué", "cause": f"expected {nc.BOGUS}", "detail": ""}) == "détecté"
    assert nc.classify({"status": "échoué", "cause": "Timeout", "detail": ""}) == "indéterminé"
    assert nc.classify({"status": "erreur", "cause": "StepDefinitionNotFoundError", "detail": ""}) == "non applicable"
    assert nc.classify({"status": "erreur", "cause": "", "detail": "Step definition is not found: Then x"}) == "non applicable"


def _setup(project, write_json, run_status):
    (project / "features" / "f.feature").write_text(FEATURE, encoding="utf-8")
    (project / "steps" / "test_f.py").write_text('scenarios("../features/f.feature")\n', encoding="utf-8")
    if run_status is not None:
        write_json(project / "results" / "run_f.json", {"scenarios": run_status})


def test_run_negative_scores_and_cleans_temp_files(project, write_json, monkeypatch):
    _setup(project, write_json, [{"scenario": "test_positif", "status": "réussi"}])
    seen = {}

    def fake_run(feature, app, quiet=False):
        seen["feature"] = feature.read_text(encoding="utf-8")
        seen["steps"] = (project / "steps" / f"test_{feature.stem}.py").read_text(encoding="utf-8")
        return {"scenarios": [{"scenario": "test_positif", "status": "échoué", "cause": f"x {nc.BOGUS}", "detail": ""}]}

    monkeypatch.setattr(nc.rn, "run", fake_run)
    out = nc.run_negative(project / "features" / "f.feature", "app")
    assert nc.BOGUS in seen["feature"] and "_mut_f.feature" in seen["steps"]
    assert (out["mutables"], out["detectes"], out["survivants"], out["score_pct"]) == (1, 1, 0, 100.0)
    assert not list((project / "features").glob("_mut_*")) and not list((project / "steps").glob("test__mut_*"))


def test_run_negative_survivor(project, write_json, monkeypatch):
    _setup(project, write_json, None)
    monkeypatch.setattr(nc.rn, "run", lambda *a, **k: {"scenarios": [{"scenario": "test_positif", "status": "réussi", "cause": ""}]})
    out = nc.run_negative(project / "features" / "f.feature", "app")
    assert out["survivants"] == 1 and out["score_pct"] == 0.0


def test_run_negative_ignores_initially_failing_without_running(project, write_json, monkeypatch):
    _setup(project, write_json, [{"scenario": "test_positif", "status": "échoué", "cause": "x"}])

    def boom(*a, **k):
        raise AssertionError("ne doit pas exécuter pytest quand rien n'est mutable")

    monkeypatch.setattr(nc.rn, "run", boom)
    out = nc.run_negative(project / "features" / "f.feature", "app")
    assert out["ignores"] == 1 and out["score_pct"] is None and out["mutables"] == 0
    assert {s["statut"] for s in out["scenarios"]} == {"ignoré (échec initial)", "non mutable"}


import pytest


@pytest.mark.parametrize("step,negative", [
    ('je ne vois pas le message "Erreur"', True),
    ('le message "Erreur" n\'est plus affiché', True),
    ('aucun produit "Blue Top" n\'apparaît', True),
    ('le panier est vide "x"', True),
    ('I do not see "Error"', True),
    ('je vois plus de 3 résultats "robe"', False),
    ('je vois le titre "Produits"', False),
])
def test_negative_assertions_are_detected_in_french_and_english(step, negative):
    from src.negative_control import NEGATIVE, QUOTED
    assert bool(NEGATIVE.search(QUOTED.sub("", step))) is negative