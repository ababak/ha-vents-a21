"""Check that the translations keep up with the code."""

import json
from pathlib import Path

import pytest

from custom_components.vents_a21_modbus.device import ALARM_CODES
from custom_components.vents_a21_modbus.sensor import SENSORS

TRANSLATIONS = (
    Path(__file__).parent.parent / "custom_components/vents_a21_modbus/translations"
)


def _load(language: str) -> dict:
    return json.loads((TRANSLATIONS / f"{language}.json").read_text())


def _keys(node: object, prefix: str = "") -> set[str]:
    """Every path to a text in a translation file."""
    if not isinstance(node, dict):
        return {prefix}
    return {
        path for key, value in node.items() for path in _keys(value, f"{prefix}.{key}")
    }


def test_languages_have_the_same_texts() -> None:
    """Nothing is translated into one language only."""
    assert _keys(_load("uk")) == _keys(_load("en"))


@pytest.mark.parametrize("language", ["en", "uk"])
def test_every_alarm_message_is_translated(language: str) -> None:
    """Each state the alarm message sensor can take has its text."""
    (description,) = (sensor for sensor in SENSORS if sensor.key == "alarm_message")
    states = _load(language)["entity"]["sensor"]["alarm_message"]["state"]

    assert set(states) == set(description.options)


def test_english_messages_are_the_library_descriptions() -> None:
    """The English text is written once, in the device library."""
    states = _load("en")["entity"]["sensor"]["alarm_message"]["state"]

    for alarm in ALARM_CODES.values():
        assert states[alarm.key] == alarm.description
