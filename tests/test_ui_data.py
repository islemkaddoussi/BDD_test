import json
import sys

import pytest
import yaml

from src import ui_data as ui

SECRET_PW = "S3cretPass!"
SECRET_MAIL = "etudiant@enis.tn"


# ---------- noms / configuration ----------

@pytest.mark.parametrize("text,slug", [("Panier d'achat", "panier_d_achat"), ("Écran à côté", "ecran_a_cote"), ("!!!", "story")])
def test_slugify(text, slug):
    assert ui.slugify(text) == slug


@pytest.mark.parametrize("url,name", [("https://www.saucedemo.com/", "saucedemo"), ("automationexercise.com/login", "automationexercise"),
                                      ("", "app")])
def test_app_name_from_url(url, name):
    assert ui.app_name_from_url(url) == name


LOGIN = {"url": " /login ", "username_field": "Email Address ", "password_field": "Password", "submit_button": "Login ",
         "username": f" {SECRET_MAIL} ", "password": " pw "}


def test_build_config_without_login():
    cfg = ui.build_config("shop.example.com/products?x=1")
    assert cfg["base_url"] == "https://shop.example.com" and cfg["name"] == "shop"
    assert cfg["pages_to_discover"] == ["/products"] and "login" not in cfg


def test_build_config_login_strips_spaces_but_not_password():
    cfg = ui.build_config("https://x.com", login=LOGIN, locked_user={"username": "bloque"}, wrong_password="nope",
                          pages=[" /cart ", ""], extra_test_data={"search_term": "dress"})
    assert cfg["login"]["username_field"] == "Email Address" and cfg["login"]["submit_button"] == "Login"
    assert cfg["login"]["url"] == "/login" and cfg["login"]["username"] == SECRET_MAIL
    assert cfg["login"]["password"] == " pw "
    td = cfg["test_data"]
    assert td["locked_user"] == {"username": "bloque", "password": " pw "}      # mot de passe repris du compte valide
    assert td["wrong_password"] == "nope" and td["search_term"] == "dress"
    assert cfg["pages_to_discover"] == ["/cart"]


def test_build_config_default_wrong_password_and_login_url():
    cfg = ui.build_config("https://x.com/signin", login={**LOGIN, "url": ""})
    assert cfg["login"]["url"] == "/signin" and cfg["test_data"]["wrong_password"] == "wrong_password_123"


def test_write_config_roundtrip(project):
    cfg = ui.build_config("https://x.com", login=LOGIN)
    path = ui.write_config(cfg)
    assert path == project / "config" / "x.yaml"
    assert yaml.safe_load(path.read_text(encoding="utf-8")) == cfg


# ---------- stories ----------

def test_parse_stories_split_names_and_warnings():
    text = ("# Connexion\n## Critères d'acceptation\n1. a\n2. b\n---\n# Connexion\nsans critères\n---\n"
            "# Panier\n## Critères d'acceptation\n- non numéroté\n---\nsans titre\n")
    stories, warnings = ui.parse_stories(text)
    assert [s for s, _ in stories] == ["connexion", "connexion_2", "panier", "story_4"]
    assert len(warnings) == 3
    assert any("connexion_2" in w and "Critères" in w for w in warnings)
    assert any("panier" in w and "numérotés" in w for w in warnings)


def test_parse_stories_empty_and_template_is_clean():
    assert ui.parse_stories("  \n---\n ") == ([], [])
    stories, warnings = ui.parse_stories(ui.STORY_TEMPLATE)
    assert stories and warnings == []


def test_write_stories(project):
    assert ui.write_stories([("a", "# A\n")]) == ["a"]
    assert (project / "stories" / "a.md").read_text(encoding="utf-8") == "# A\n"


# ---------- commandes ----------

def test_commands():
    p = ui.pipeline_cmd("app", ["a", "b"], repair=0)
    assert p[:3] == [sys.executable, "-u", "-m"] and p[3] == "src.pipeline" and "a,b" in p and "--repair" not in p
    p = ui.pipeline_cmd("app", ["a"], repair=2, judge=True, pause=5)
    assert p[p.index("--repair") + 1] == "2" and "--judge" in p and p[p.index("--pause") + 1] == "5"
    assert ui.discover_cmd("app")[-1] == "config/app.yaml"
    assert "src.negative_control" in ui.negctl_cmd("app", ["a"]) and "a" in ui.negctl_cmd("app", ["a"])


def test_is_noise():
    assert ui.is_noise("PytestUnknownMarkWarning: Unknown pytest.mark.AC1")
    assert not ui.is_noise("[ok] 3/3 scénarios réussis")


# ---------- lecture des résultats ----------

def _write_run(project, write_json, stem="cart", rate=100.0, neg=None, rep=None):
    r = project / "results"
    write_json(r / f"eval_{stem}.json", {
        "scenarios": 3,
        "clarte": {"score_regles_pct": 90.0, "scenarios": [{"scenario": "s", "echecs": []}],
                   "llm_juge": {"moyenne_sur_5": 4.5, "fournisseur": "groq", "modele": "m",
                                "modele_distinct_du_generateur": True, "scenarios": []}},
        "executabilite": {"taux_reussite_pct": rate, "steps_definis_pct": 100.0, "causes_echecs": {},
                          "essais_generation_scenarios": 1, "essais_generation_steps": 2},
        "couverture": {"couverture_pct": 100.0, "couverture_verifiee_pct": 66.7, "criteres_non_couverts": []}})
    write_json(r / f"run_{stem}.json", {"scenarios": [{"scenario": "s", "status": "réussi"}]})
    if rep:
        write_json(r / f"repair_{stem}.json", rep)
    if neg:
        write_json(r / f"negctl_{stem}.json", neg)
    (project / "features" / f"{stem}.feature").write_text("Feature: F\n", encoding="utf-8")


def test_load_run_collects_everything(project, write_json):
    _write_run(project, write_json, rep={"avant_pct": 50.0, "tours": 2, "apres_pct": 100.0},
               neg={"score_pct": 80.0})
    _write_run(project, write_json, stem="other")
    rows = ui.load_run(project, only=["cart"])
    assert len(rows) == 1
    r = rows[0]
    assert (r["reussite_finale"], r["reussite_avant"], r["tours_reparation"], r["negctl_pct"]) == (100.0, 50.0, 2, 80.0)
    assert r["clarte_juge"] == 4.5 and r["juge_info"]["modele_distinct_du_generateur"] is True
    assert r["feature"] == "Feature: F\n" and r["steps_code"] is None and r["rapport_html"] is None
    assert len(ui.load_run(project)) == 2


def test_summarize_means_ignore_missing():
    rows = [{"reussite_finale": 100.0, "negctl_pct": None, "scenarios": 3},
            {"reussite_finale": 50.0, "negctl_pct": 80.0, "scenarios": 2}]
    s = ui.summarize(rows)
    assert s["reussite_finale"] == 75.0 and s["negctl_pct"] == 80.0 and s["clarte_juge"] is None
    assert (s["stories"], s["scenarios"]) == (2, 5)
    assert ui.summarize([])["reussite_finale"] is None


# ---------- secrets et démos ----------

def _config_with_secrets(project):
    (project / "config" / "app.yaml").write_text(yaml.safe_dump({
        "login": {"username": SECRET_MAIL, "password": SECRET_PW},
        "test_data": {"valid_user": {"username": SECRET_MAIL, "password": SECRET_PW}}}), encoding="utf-8")


def test_secrets_listing(project):
    _config_with_secrets(project)
    assert dict(ui._secrets("app")) == {SECRET_PW: "********", SECRET_MAIL: "user@example.com"}
    assert ui._secrets("absente") == []


def test_secrets_ignores_short_passwords_and_non_mail(project):
    (project / "config" / "app.yaml").write_text(yaml.safe_dump({"login": {"username": "standard_user", "password": "abc"}}),
                                                 encoding="utf-8")
    assert ui._secrets("app") == []


def test_redact_secrets_only_text_files(project):
    _config_with_secrets(project)
    d = project / "demo"
    d.mkdir()
    (d / "a.feature").write_text(f"login {SECRET_MAIL} / {SECRET_PW}", encoding="utf-8")
    (d / "b.png").write_bytes(SECRET_PW.encode())
    (d / "c.txt").write_text("rien", encoding="utf-8")
    assert ui.redact_secrets(d, "app") == 1
    assert (d / "a.feature").read_text(encoding="utf-8") == "login user@example.com / ********"
    assert (d / "b.png").read_bytes() == SECRET_PW.encode()


def test_snapshot_roundtrip_masks_credentials(project, write_json, monkeypatch):
    _config_with_secrets(project)
    _write_run(project, write_json)
    (project / "steps" / "test_cart.py").write_text(f'login("{SECRET_MAIL}", "{SECRET_PW}")', encoding="utf-8")
    write_json(project / "inventory" / "app" / "home.json", {"elements": [], "note": SECRET_PW})
    monkeypatch.setattr(ui, "_provider_info", lambda: {"provider": "groq", "model": "m"})

    dest = ui.save_snapshot("Ma Démo", "app", "https://x.com", ["cart"], note="n")
    assert dest.name == "ma_demo"
    everything = "".join(f.read_text(encoding="utf-8", errors="ignore") for f in dest.rglob("*") if f.is_file())
    assert SECRET_PW not in everything and SECRET_MAIL not in everything
    assert (dest / "inventory" / "app" / "home.json").exists()

    metas = ui.list_snapshots()
    assert [m["name"] for m in metas] == ["ma_demo"] and metas[0]["provider"] == "groq"
    meta, rows = ui.load_snapshot("ma_demo")
    assert meta["stories"] == ["cart"] and rows[0]["story"] == "cart" and "********" in rows[0]["steps_code"]


def test_snapshot_overwrites_and_list_without_folder(project, write_json, monkeypatch):
    assert ui.list_snapshots() == []
    _write_run(project, write_json)
    monkeypatch.setattr(ui, "_provider_info", lambda: {"provider": None, "model": None})
    ui.save_snapshot("d", "app", "", ["cart"])
    (project / "demos" / "d" / "stale.txt").write_text("x", encoding="utf-8")
    ui.save_snapshot("d", "app", "", ["cart"])
    assert not (project / "demos" / "d" / "stale.txt").exists()