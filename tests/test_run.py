import sys
import types

from src import run as rn

XML = '''<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite>
 <testcase name="test_ok"/>
 <testcase name="test_fail"><failure message="assert 1 == 2">steps/test_x.py:10: in step
    assert 1 == 2
E   AssertionError: assert 1 == 2
E   +  where 1 = f()</failure></testcase>
 <testcase name="test_err"><error message="fixture 'locate' not found">no E line here
second line</error></testcase>
 <testcase name="test_skip"><skipped message="raison"/></testcase>
</testsuite></testsuites>'''


def test_parse_junit_statuses_and_causes(tmp_path):
    f = tmp_path / "j.xml"
    f.write_text(XML, encoding="utf-8")
    res = {r["scenario"]: r for r in rn.parse_junit(f)}
    assert res["test_ok"]["status"] == "réussi" and res["test_ok"]["cause"] == ""
    assert res["test_fail"]["status"] == "échoué" and res["test_fail"]["cause"] == "AssertionError: assert 1 == 2"
    assert "steps/test_x.py:10" in res["test_fail"]["detail"] and "E   AssertionError" in res["test_fail"]["detail"]
    assert res["test_err"]["status"] == "erreur" and res["test_err"]["cause"] == "fixture 'locate' not found"
    assert res["test_skip"]["status"] == "ignoré" and res["test_skip"]["cause"] == "raison"


def test_parse_junit_truncates_long_cause(tmp_path):
    f = tmp_path / "j.xml"
    f.write_text(f'<testsuite><testcase name="t"><failure message="{"x" * 500}"/></testcase></testsuite>', encoding="utf-8")
    assert len(rn.parse_junit(f)[0]["cause"]) == 300


def test_safe_print_never_raises_on_cp1252(monkeypatch, capsys):
    fake = types.SimpleNamespace(encoding="cp1252", write=lambda s: len(s), flush=lambda: None)
    monkeypatch.setattr(sys, "stdout", fake)
    rn._safe_print("flèche → œuvre ✓")            # ne doit pas lever UnicodeEncodeError


def _fake_proc(junit_text=None, stdout="ok"):
    def fake_run(cmd, cwd, env, capture_output, text, encoding, errors):
        assert env["PYTHONUTF8"] == "1" and env["PYTHONIOENCODING"] == "utf-8"      # correctif Windows cp1252
        assert encoding == "utf-8" and errors == "replace"
        if junit_text is not None:
            next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)
            path = next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)[1]
            open(path, "w", encoding="utf-8").write(junit_text)
        return types.SimpleNamespace(stdout=stdout, stderr="")
    return fake_run


def test_run_writes_summary(project, monkeypatch):
    (project / "steps" / "test_x.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(rn.subprocess, "run", _fake_proc(XML))
    s = rn.run(project / "features" / "x.feature", "app", quiet=True)
    assert (s["total"], s["passed"], s["pass_rate"]) == (4, 1, 0.25)
    assert (project / "results" / "run_x.json").exists()


def test_run_without_steps_file(project):
    import pytest
    with pytest.raises(SystemExit):
        rn.run(project / "features" / "x.feature", "app")


def test_run_without_junit_output_fails(project, monkeypatch):
    import pytest
    (project / "steps" / "test_x.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(rn.subprocess, "run", _fake_proc(None, stdout="collection error"))
    with pytest.raises(SystemExit):
        rn.run(project / "features" / "x.feature", "app", quiet=True)


import pytest


def test_run_does_not_reuse_stale_junit(project, monkeypatch):
    (project / "steps" / "test_x.py").write_text("", encoding="utf-8")
    (project / "results" / "junit_x.xml").write_text(XML, encoding="utf-8")        # rapport d'une exécution précédente
    monkeypatch.setattr(rn.subprocess, "run", _fake_proc(None, stdout="collection error"))
    with pytest.raises(SystemExit):
        rn.run(project / "features" / "x.feature", "app", quiet=True)