import json

from src import repair as rp

FEATURE = "Feature: F\n  Scenario: S\n    Given a\n    When b\n    Then c\n"
GOOD = '@given("a")\ndef a(page): pass\n\n@when("b")\ndef b(page): pass\n\n@then("c")\ndef c(page): pass'
BETTER = GOOD + "\n# amélioré"
WORSE = GOOD + "\n# pire"


def _summary(passed, total=2):
    sc = [{"scenario": f"s{i}", "status": "réussi" if i < passed else "échoué", "cause": "Timeout", "detail": "d"}
          for i in range(total)]
    return {"total": total, "passed": passed, "pass_rate": round(passed / total, 2), "scenarios": sc}


def _setup(project):
    feature = project / "features" / "f.feature"
    feature.write_text(FEATURE, encoding="utf-8")
    steps = project / "steps" / "test_f.py"
    rp._write(steps, feature, GOOD)
    return feature, steps


def _patch(monkeypatch, replies, results):
    replies, results = iter(replies), iter(results)
    monkeypatch.setattr(rp, "complete", lambda *a, **k: (f"```python\n{next(replies)}\n```", "groq"))
    monkeypatch.setattr(rp.rn, "run", lambda *a, **k: next(results))
    monkeypatch.setattr(rp, "build_prompt", lambda *a: "PROMPT")


def test_repair_keeps_improvement(project, monkeypatch):
    feature, steps = _setup(project)
    _patch(monkeypatch, [BETTER], [_summary(2)])
    best, info = rp.repair(feature, "app", _summary(1), rounds=2)
    assert best["passed"] == 2 and info["avant_pct"] == 50.0 and info["apres_pct"] == 100.0 and info["tours"] == 1
    assert "amélioré" in steps.read_text(encoding="utf-8")        # le tour 2 n'a pas lieu : tout réussit


def test_repair_restores_best_version_on_regression(project, monkeypatch):
    feature, steps = _setup(project)
    _patch(monkeypatch, [WORSE, WORSE], [_summary(0), _summary(0)])
    best, info = rp.repair(feature, "app", _summary(1), rounds=2)
    assert best["passed"] == 1 and info["apres_pct"] == 50.0
    text = steps.read_text(encoding="utf-8")
    assert "pire" not in text and "@given" in text                   # retour à la meilleure version
    assert json.loads((project / "results" / "run_f.json").read_text(encoding="utf-8"))["passed"] == 1
    assert [h["reussis_apres"] for h in info["historique"]] == [0, 0]


def test_repair_rejects_invalid_code_without_running(project, monkeypatch):
    feature, steps = _setup(project)
    before = steps.read_text(encoding="utf-8")
    monkeypatch.setattr(rp, "complete", lambda *a, **k: ("```python\ndef broken(:\n```", "groq"))
    monkeypatch.setattr(rp, "build_prompt", lambda *a: "P")

    def boom(*a, **k):
        raise AssertionError("ne doit pas exécuter du code invalide")

    monkeypatch.setattr(rp.rn, "run", boom)
    best, info = rp.repair(feature, "app", _summary(1), rounds=1)
    assert info["historique"][0]["resultat"] == "code invalide" and info["tours"] == 0
    assert steps.read_text(encoding="utf-8") == before


def test_repair_nothing_to_do_does_not_call_llm(project, monkeypatch):
    feature, _ = _setup(project)
    monkeypatch.setattr(rp, "complete", lambda *a, **k: (_ for _ in ()).throw(AssertionError("LLM appelé")))
    best, info = rp.repair(feature, "app", _summary(2), rounds=2)
    assert info["tours"] == 0 and info["apres_pct"] == 100.0


def test_repair_fixes_wrong_step_keyword_automatically(project, monkeypatch):
    feature, _ = _setup(project)
    wrong = GOOD.replace("@given", "@when")                            # And/But hérité : mauvais décorateur
    _patch(monkeypatch, [wrong], [_summary(2)])
    best, info = rp.repair(feature, "app", _summary(1), rounds=1)
    assert info["tours"] == 1 and best["passed"] == 2


def test_body_strips_header_and_scenarios_line(project):
    feature, steps = _setup(project)
    body = rp._body(steps)
    assert "scenarios(" not in body and "from pytest_bdd import scenarios" not in body and body.startswith("@given")


def test_repair_prompt_contains_failures_and_code(monkeypatch):
    monkeypatch.setattr(rp, "build_prompt", lambda *a: "BASE")
    p = rp.repair_prompt(FEATURE, "app", "CODE", [{"scenario": "S", "cause": "Timeout", "detail": ""}])
    assert "BASE" in p and "CODE" in p and "Scénario : S" in p and "(non disponible)" in p and rp.REPAIR_HINTS in p


def test_repair_rejects_fix_that_breaks_a_passing_scenario(project, monkeypatch):
    """Plus de scénarios réussis au total, mais l'un de ceux qui réussissaient échoue maintenant : version refusée."""
    feature, steps = _setup(project)
    before = {"total": 3, "passed": 1, "pass_rate": 0.33, "scenarios": [
        {"scenario": "s0", "status": "réussi", "cause": "", "detail": ""},
        {"scenario": "s1", "status": "échoué", "cause": "x", "detail": ""},
        {"scenario": "s2", "status": "échoué", "cause": "x", "detail": ""}]}
    after = {"total": 3, "passed": 2, "pass_rate": 0.67, "scenarios": [
        {"scenario": "s0", "status": "échoué", "cause": "x", "detail": ""},
        {"scenario": "s1", "status": "réussi", "cause": "", "detail": ""},
        {"scenario": "s2", "status": "réussi", "cause": "", "detail": ""}]}
    _patch(monkeypatch, [BETTER], [after])
    best, info = rp.repair(feature, "app", before, rounds=1)
    assert best["passed"] == 1 and info["historique"][0]["regression"] == ["s0"]
    assert "amélioré" not in steps.read_text(encoding="utf-8")