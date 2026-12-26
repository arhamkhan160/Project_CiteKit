import pytest
from pydantic import ValidationError

from app.agent.Librarian_agent import plain_text
from app.schemas.project import ProjectCreate


def test_titles_lose_markup_only():
    assert plain_text("<i>E. coli</i> in H<sub>2</sub>O &amp; soil") == "E. coli in H2O & soil"
    assert plain_text("Risk when p<0.05 and a <b") == "Risk when p<0.05 and a <b"
    assert plain_text(None) == ""


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
def test_project_needs_a_real_title(title):
    with pytest.raises(ValidationError):
        ProjectCreate(title=title)


def test_project_title_is_trimmed():
    assert ProjectCreate(title="  Soil ").title == "Soil"
