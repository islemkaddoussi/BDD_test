import json

import pytest

from src import build_steps as bs

STEPS = [("given", "je suis connecté"), ("when", "je clique sur \"Panier\""), ("then", "je vois 3 articles")]

GOOD_CODE = '''
import re
from pytest_bdd import given, when, then, parsers

@given("je suis connecté")
def a(page):
    page.goto("/")

@when(parsers.parse('je clique sur "{nom}"'))
def b(page, nom):
    page.get_by_role("link", name=nom).click()

@then(parsers.parse("je vois {n:d} articles"))
def c(page, n):
    pass
'''


def test_feature_steps_inherit_type():
    text = "Given a\nAnd b\nWhen c\nAnd d\nThen e\nBut f\n"
    assert bs.feature_steps(text) == [("given", "a"), ("given", "b"), ("when", "c"), ("when", "d"),
                                      ("then", "e"), ("then", "f")]


def test_extract_python_with_and_without_fence():
    assert bs.extract_python("blabla\n```python\nx = 1\n```\nfin") == "x = 1"
    assert bs.extract_python("```\ny = 2\n```") == "y = 2"
    assert bs.extract_python("z = 3") == "z = 3"


def test_step_patterns_kinds():
    code = '''
@given("exact")
def a(): pass
@when(parsers.parse("n {x}"))
def b(): pass
@then(parsers.re(r"re (\\d+)"))
def c(): pass
@then(some_variable)
def d(): pass
'''
    assert bs.step_patterns(code) == [("given", "str", "exact"), ("when", "parse", "n {x}"), ("then", "re", "re (\\d+)")]


@pytest.mark.parametrize("kind,pattern,text,ok", [
    ("str", "abc", "abc", True), ("str", "abc", "abcd", False),
    ("parse", 'clic "{nom}"', 'clic "Panier"', True),
    ("parse", "vois {n:d} articles", "vois 12 articles", True),
    ("parse", "vois {n} articles", "je vois 1 articles", False),
    ("re", r"vois (\d+)", "vois 4", True), ("re", r"vois (\d+)", "vois x", False),
    ("re", "([", "x", False),                                  # regex invalide -> pas de plantage
])
def test_matches(kind, pattern, text, ok):
    assert bs._matches(kind, pattern, text) is ok


def test_undefined_steps_checks_type_and_dedups():
    patterns = [("given", "str", "a"), ("when", "str", "b")]
    steps = [("given", "a"), ("then", "b"), ("then", "b"), ("when", "b")]
    assert bs.undefined_steps(steps, patterns) == [("then", "b")]


def test_check_code_ok():
    assert bs.check_code(GOOD_CODE, STEPS) is None


def test_check_code_syntax_error():
    assert "syntaxe" in bs.check_code("def (:", STEPS)


def test_check_code_missing_step():
    msg = bs.check_code(GOOD_CODE, STEPS + [("then", "autre chose")])
    assert "autre chose" in msg and "aucun step definition" in msg


def test_check_code_undeclared_fixture():
    code = GOOD_CODE.replace("def a(page):", "def a():")
    msg = bs.check_code(code, STEPS)
    assert "fixture" in msg and "a()" in msg and "page" in msg


def test_undeclared_fixtures_ignores_declared_and_local_assignment():
    code = "def f(page):\n    page.x()\ndef g():\n    page = 1\n    page.y()\n"
    assert bs.undeclared_fixtures(code) == []


def test_check_code_expect_first_misuse():
    code = GOOD_CODE.replace("    pass\n", "    expect(page.locator('a')).first.to_be_visible()\n", 1)
    assert ".first" in bs.check_code(code, STEPS)


def test_check_code_anchored_absolute_url_regex():
    code = GOOD_CODE + '\n\ndef x(page):\n    expect(page).to_have_url(re.compile(r"^/cart"))\n'
    assert "^/" in bs.check_code(code, STEPS)
    ok = GOOD_CODE + '\n\ndef x(page):\n    expect(page).to_have_url(re.compile(r"/cart$"))\n'
    assert bs.check_code(ok, STEPS) is None


def test_add_missing_step_types_adds_decorator():
    code = '@when("je suis connecté")\ndef a(page):\n    pass\n'
    new, n = bs.add_missing_step_types(code, [("given", "je suis connecté")])
    assert n == 1 and '@given("je suis connecté")' in new and '@when("je suis connecté")' in new
    assert bs.undefined_steps([("given", "je suis connecté")], bs.step_patterns(new)) == []


def test_add_missing_step_types_indentation_and_noop():
    code = 'class T:\n    @when("x")\n    def a(self): pass\n'
    new, n = bs.add_missing_step_types(code, [("given", "x")])
    assert n == 1 and '    @given("x")' in new
    compile(new, "t", "exec")                     # le code reste valide
    same, n0 = bs.add_missing_step_types(GOOD_CODE, STEPS)
    assert (same, n0) == (GOOD_CODE, 0)


def test_add_missing_step_types_cannot_invent_unknown_step():
    new, n = bs.add_missing_step_types('@given("a")\ndef f(): pass\n', [("given", "inconnu")])
    assert n == 0


# ---------- sélecteurs ----------

def _inventory(project, elements):
    folder = project / "inventory" / "app"
    folder.mkdir(parents=True)
    (folder / "home.json").write_text(json.dumps({"elements": elements}), encoding="utf-8")


def test_allowed_and_unknown_selectors(project):
    _inventory(project, [
        {"locator": "#user-name", "id": "user-name", "name": "user"},
        {"locator": "get_by_role('button')", "test_id": "login-button"},
    ])
    allowed = bs.allowed_selectors("app")
    assert {"body", "html", "#user-name", '[name="user"]', "[data-test='login-button']"} <= allowed
    assert "get_by_role('button')" not in allowed
    code = 'def f(page):\n    page.locator("#user-name")\n    page.locator(".inventé")\n    page.locator(".inventé")\n'
    assert bs.unknown_selectors(code, allowed) == [".inventé"]


def test_steps_max_tokens(monkeypatch):
    monkeypatch.delenv("STEPS_MAX_TOKENS", raising=False)
    assert bs.steps_max_tokens() == 5000
    monkeypatch.setenv("STEPS_MAX_TOKENS", "3000")
    assert bs.steps_max_tokens() == 3000


# ---------- garde-fou : code généré non fiable ----------

@pytest.mark.parametrize("snippet,fragment", [
    ("import os\n", "import interdit : os"),
    ("import subprocess\n", "subprocess"),
    ("from requests import get\n", "requests"),
    ("from os.path import join\n", "os.path"),
    ("def f():\n    eval('1')\n", "eval"),
    ("def f():\n    open('x').read()\n", "open"),
])
def test_check_code_rejects_unsafe_code(snippet, fragment):
    msg = bs.check_code(GOOD_CODE + "\n" + snippet, STEPS)
    assert msg and "non autorisés" in msg and fragment in msg


def test_check_code_accepts_allowed_imports():
    code = "import re\nimport time\nfrom playwright.sync_api import expect\nfrom pytest_bdd import given\n" + GOOD_CODE
    assert bs.unsafe_code(code) == [] and bs.check_code(code, STEPS) is None