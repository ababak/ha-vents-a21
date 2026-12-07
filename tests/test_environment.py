"""Check that the tests run on the libraries Home Assistant installs."""

from importlib.metadata import version
import json
from pathlib import Path

from packaging.requirements import Requirement

import homeassistant

MODBUS_MANIFEST = (
    Path(homeassistant.__file__).parent / "components/modbus/manifest.json"
)


def test_modbus_libraries_match_home_assistant() -> None:
    """The integration gets its Modbus libraries from the modbus integration.

    A newer one in the test environment could hide a call that fails on the
    version Home Assistant really installs. When this fails after a Home
    Assistant update, copy the manifest's versions into pyproject.toml.
    """
    requirements = json.loads(MODBUS_MANIFEST.read_text())["requirements"]
    assert requirements
    mismatched = {
        line: version(requirement.name)
        for line in requirements
        if not (requirement := Requirement(line)).specifier.contains(
            version(requirement.name)
        )
    }
    assert not mismatched, f"required: installed {mismatched}"
