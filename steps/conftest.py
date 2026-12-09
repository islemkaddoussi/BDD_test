"""Fixtures partagées par les step definitions : navigateur Playwright et configuration de l'application.

L'application testée est choisie par la variable d'environnement STORY2BDD_APP
(positionnée par src/run.py), qui désigne config/<app>.yaml.
"""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest
import yaml
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def app_config():
    app = os.environ.get("STORY2BDD_APP")
    if not app:
        raise RuntimeError("STORY2BDD_APP non défini : lancez les tests avec 'python -m src.run'.")
    return yaml.safe_load((ROOT / "config" / f"{app}.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def base_url(app_config):
    return app_config["base_url"]


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


@pytest.fixture(scope="session")
def inventory(app_config):
    """Éléments découverts par src.discover (toutes pages), avec le chemin de leur page."""
    items = []
    for f in sorted((ROOT / "inventory" / app_config["name"]).glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        for el in data.get("elements", []):
            items.append({**el, "_path": urlparse(data["url"]).path})
    return items


def _from_inventory(page, el):
    if el.get("test_id"):
        return page.locator(f'[data-test="{el["test_id"]}"]')
    if el.get("id"):
        return page.locator(f'[id="{el["id"]}"]')
    if el.get("name"):
        return page.locator(f'[name="{el["name"]}"]')
    if el["role"] in ("button", "link", "checkbox", "radio", "tab", "combobox", "textbox"):
        return page.get_by_role(el["role"], name=el["label"])
    return page.get_by_label(el["label"])


@pytest.fixture
def locate(page, inventory):
    """locate(nom, role=None) -> Locator. Associe un nom cité dans un step à un élément :
    1) inventaire de la découverte (éléments de la page courante d'abord),
    2) à défaut, recherche Playwright (rôle, libellé, placeholder, texte).
    En cas de doublons, retourne le premier élément."""
    def _locate(name, role=None):
        n = _norm(name)
        here = urlparse(page.url).path
        cands = [e for e in inventory if _norm(e.get("label")) and (role is None or e["role"] == role)]
        cands.sort(key=lambda e: e["_path"] != here)
        for matches in (lambda lab: lab == n, lambda lab: n and n in lab):
            for e in cands:
                if matches(_norm(e["label"])):
                    return _from_inventory(page, e).first
        for r in ([role] if role else ["button", "link", "textbox", "combobox", "checkbox"]):
            loc = page.get_by_role(r, name=name)
            if loc.count():
                return loc.first
        for loc in (page.get_by_label(name), page.get_by_placeholder(name), page.get_by_text(name)):
            if loc.count():
                return loc.first
        return page.get_by_text(name).first
    return _locate


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=os.getenv("HEADED") != "1")
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    """Un contexte neuf par scénario : pas de session partagée entre scénarios.
    base_url est fixé sur le contexte : page.goto("/") est complété par l'adresse de l'application."""
    context = browser.new_context(base_url=base_url)
    pg = context.new_page()
    pg.set_default_timeout(10000)               # actions et vérifications
    pg.set_default_navigation_timeout(30000)    # chargement des pages (plus lent)
    yield pg
    context.close()