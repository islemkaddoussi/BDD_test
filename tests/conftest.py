"""Fixtures communes des tests unitaires : aucun réseau, aucun LLM, aucun navigateur.

Chaque test travaille dans un dossier temporaire (`project`) : les modules du projet (qui lisent/écrivent
results/, features/, steps/... par rapport à leur constante ROOT) y sont redirigés, donc vos vrais fichiers
ne sont jamais touchés.
"""
import json
import sys
import types
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))


def _stub_if_missing(name: str, build) -> None:
    """Remplace un module absent de l'environnement par un faux minimal (jamais si le vrai est installé)."""
    try:
        __import__(name)
    except ImportError:
        build()


def _stub_gherkin() -> None:
    pkg, mod = types.ModuleType("gherkin"), types.ModuleType("gherkin.parser")

    class Parser:                      # accepte tout texte contenant « Feature: »
        def parse(self, text):
            if "Feature:" not in text:
                raise ValueError("Parse error: pas de Feature")
            kids = [{"scenario": {}} for line in text.splitlines() if line.strip().startswith(("Scenario:", "Scenario Outline:"))]
            return {"feature": {"children": kids}}

    mod.Parser, pkg.parser = Parser, mod
    sys.modules.update({"gherkin": pkg, "gherkin.parser": mod})


def _stub_llm() -> None:
    mod = types.ModuleType("src.llm")

    class LLMError(RuntimeError):
        pass

    mod.LLMError = LLMError
    mod.resolve_provider = lambda: "groq"
    mod.complete = lambda system, user, max_tokens=1000: ("", "groq")
    sys.modules["src.llm"] = mod


_stub_if_missing("gherkin", _stub_gherkin)
_stub_if_missing("src.llm", _stub_llm)


MODULES = ("src.evaluate", "src.build_steps", "src.generate", "src.run", "src.negative_control",
           "src.repair", "src.ui_data")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Dossier de projet temporaire ; tous les modules du projet y sont redirigés (ROOT, DEMOS)."""
    for sub in ("results", "features", "steps", "stories", "config", "inventory", "reports", "prompts"):
        (tmp_path / sub).mkdir()
    for name in MODULES:
        mod = __import__(name, fromlist=["x"])
        monkeypatch.setattr(mod, "ROOT", tmp_path, raising=False)
    import src.ui_data as ui
    monkeypatch.setattr(ui, "DEMOS", tmp_path / "demos")
    return tmp_path


@pytest.fixture
def write_json():
    def _w(path: Path, data) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path
    return _w


FEATURE = """\
Feature: Panier

  @AC1
  Scenario: Ajouter un produit
    Given je suis sur la page des produits
    When j'ajoute un produit au panier
    Then le panier contient 1 article

  @AC2 @AC3
  Scenario: Voir le panier
    Given je suis sur la page des produits
    When j'ouvre le panier
    And je clique sur "Continuer"
    Then je vois le titre "Votre panier"
    But je ne vois pas "Erreur"
"""

STORY = """# Panier

En tant que client...

## Critères d'acceptation
1. Ajouter un produit
2) Voir le panier
3. Supprimer un produit

## Autre section
4. ignoré
"""


@pytest.fixture
def feature_text():
    return FEATURE


@pytest.fixture
def story_text():
    return STORY