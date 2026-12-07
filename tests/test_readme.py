"""Check that the two READMEs keep up with each other and with the files."""

from pathlib import Path
import re
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).parent.parent
READMES = ("README.md", "README.uk.md")


def _read(name: str) -> str:
    return (ROOT / name).read_text()


def _shape(text: str) -> dict[str, object]:
    """What a translation keeps whatever its words: the skeleton of the page."""
    lines = text.splitlines()
    return {
        "heading levels": [
            len(line.split(" ")[0]) for line in lines if line.startswith("#")
        ],
        "code fences": sum(line.startswith("```") for line in lines),
        "table rows": sum(line.startswith("|") for line in lines),
        "list items": sum(line.startswith("- ") for line in lines),
        "pictures": text.count("<img "),
    }


def test_readmes_have_the_same_shape() -> None:
    """A section, a table row or a picture added to one README is added to the other."""
    english, ukrainian = (_shape(_read(name)) for name in READMES)

    assert ukrainian == english


def test_readmes_point_at_each_other() -> None:
    """Each language can be reached from the other."""
    assert "](README.uk.md)" in _read("README.md")
    assert "](README.md)" in _read("README.uk.md")


@pytest.mark.parametrize("name", READMES)
def test_files_a_readme_points_to_exist(name: str) -> None:
    """A picture or a file linked from a README is in the repository."""
    text = _read(name)
    targets = re.findall(r'src="([^"]+)"', text) + re.findall(r"\]\(([^)]+)\)", text)
    local = [target.split("#")[0] for target in targets if "://" not in target]

    assert local
    assert [target for target in local if not (ROOT / target).exists()] == []


@pytest.mark.parametrize("name", READMES)
def test_vector_pictures_are_well_formed(name: str) -> None:
    """GitHub shows a broken picture for an SVG that is not well-formed XML."""
    pictures = re.findall(r'src="([^"]+\.svg)"', _read(name))

    assert pictures
    for picture in pictures:
        ElementTree.parse(ROOT / picture)
