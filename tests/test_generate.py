import pytest

from src import generate as g


def test_extract_gherkin_variants():
    assert g.extract_gherkin("intro\n```gherkin\nFeature: X\n```\nfin") == "Feature: X\n"
    assert g.extract_gherkin("```feature\nFeature: Y\n```") == "Feature: Y\n"
    assert g.extract_gherkin("Feature: Z") == "Feature: Z\n"


def test_validate_gherkin_ok_and_errors():
    assert g.validate_gherkin("Feature: X\n  Scenario: a\n    Given b\n") is None
    assert g.validate_gherkin("n'importe quoi") is not None
    assert g.validate_gherkin("Feature: vide\n") is not None


def test_format_test_data():
    assert "aucune" in g.format_test_data({})
    out = g.format_test_data({"test_data": {"valid_user": {"username": "u", "password": "p"}, "wrong": "x"}})
    assert "- valid_user : username = u, password = p" in out and "- wrong : x" in out


def test_load_config(project):
    assert g.load_config(None) == {}
    (project / "config" / "app.yaml").write_text("base_url: https://x.com\nlanguage: français\n", encoding="utf-8")
    assert g.load_config("app")["base_url"] == "https://x.com"
    (project / "config" / "vide.yaml").write_text("", encoding="utf-8")
    assert g.load_config("vide") == {}
    with pytest.raises(SystemExit):
        g.load_config("absente")


def _e(role, label):
    return (role, label, f"  - {role} « {label} »")


def test_compress_merges_identical_lines():
    out = g.compress_lines([_e("button", "OK"), _e("button", "OK"), _e("link", "Home")])
    assert out == ["  - button « OK » (× 2)", "  - link « Home »"]


def test_compress_limits_similar_elements():
    entries = [(("button", "Add to cart", f"  - button « Add to cart » #{i}")) for i in range(g.MAX_SIMILAR + 5)]
    out = g.compress_lines(entries)
    assert len(out) == g.MAX_SIMILAR + 1
    assert "5 autres button « Add to cart »" in out[-1]
    assert g.compress_lines([]) == []


def test_inventory_summary_roundtrip(project, write_json):
    assert "aucun" in g.load_inventory_summary(None)
    with pytest.raises(SystemExit):
        g.load_inventory_summary("absente")
    write_json(project / "inventory" / "app" / "login.json", {
        "title": "Login", "url": "https://x/login",
        "elements": [{"role": "textbox", "label": "Email"}, {"role": "button", "label": "", "options": []},
                     {"role": "combobox", "label": "Tri", "options": ["A", "B"]}],
        "messages": ["Erreur"],
        "probes": [{"case": "mauvais mdp", "messages": [], "stayed_on_login_page": True, "url_after": ""}]})
    s = g.load_inventory_summary("app")
    assert "Page « Login »" in s and "textbox « Email »" in s and "« A » | « B »" in s
    assert "message observé : « Erreur »" in s and "aucun message affiché" in s and "reste sur la page de connexion" in s