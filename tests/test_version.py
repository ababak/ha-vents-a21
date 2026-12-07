"""Check that the version reads the same wherever it is written."""

import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).parent.parent
MANIFEST = ROOT / "custom_components/vents_a21_modbus/manifest.json"
# Each README states the version at the start of its Status section.
READMES = {
    "README.md": r"^Version (\S+)\.\s",
    "README.uk.md": r"^Версія (\S+)\.\s",
}


def test_version_is_the_same_everywhere() -> None:
    """A release changes one number in four files; none may be left behind.

    The manifest's is the one Home Assistant shows and compares with a
    release tag, so the others are held against it.
    """
    manifest = json.loads(MANIFEST.read_text())["version"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    written = {"pyproject.toml": project["version"]}
    for name, pattern in READMES.items():
        stated = re.search(pattern, (ROOT / name).read_text(), re.MULTILINE)
        assert stated, f"{name} no longer states the version under Status"
        written[name] = stated[1]

    assert written == dict.fromkeys(written, manifest)
