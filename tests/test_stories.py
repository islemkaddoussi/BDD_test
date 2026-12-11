"""Les user stories du projet doivent être exploitables : titre + critères d'acceptation numérotés (sinon la couverture
n'est pas mesurable)."""
from pathlib import Path

import pytest

from src.evaluate import parse_story_criteria

STORIES = sorted((Path(__file__).resolve().parent.parent / "stories").glob("*.md"))


@pytest.mark.skipif(not STORIES, reason="aucune story dans stories/")
@pytest.mark.parametrize("path", STORIES, ids=lambda p: p.stem)
def test_story_has_title_and_numbered_criteria(path):
    text = path.read_text(encoding="utf-8")
    assert text.lstrip().startswith("#"), "titre « # ... » manquant"
    criteria = parse_story_criteria(text)
    assert criteria, "aucun critère d'acceptation numéroté"
    assert list(criteria) == [f"AC{i}" for i in range(1, len(criteria) + 1)], "numérotation non continue"