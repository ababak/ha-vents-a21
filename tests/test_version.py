"""Check that the version reads the same wherever it is written."""

import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).parent.parent
MANIFEST = ROOT / "custom_components/vents_a21_modbus/manifest.json"


def test_version_is_the_same_everywhere() -> None:
    """A release changes one number in three files; none may be left behind.

    The manifest's is the one Home Assistant shows and compares with a
    release tag, so the others are held against it.
    """
    manifest = json.loads(MANIFEST.read_text())["version"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    readme = re.search(
        r"^Version (\S+)\.\s", (ROOT / "README.md").read_text(), re.MULTILINE
    )
    assert readme, "README.md no longer states the version under Status"

    written = {"pyproject.toml": project["version"], "README.md": readme[1]}
    assert written == dict.fromkeys(written, manifest)
