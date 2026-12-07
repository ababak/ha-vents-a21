"""Tests for the values worked out from readings."""

import pytest

from custom_components.vents_a21_modbus.device.derived import heat_recovery_efficiency


@pytest.mark.parametrize(
    ("outdoor", "extract", "exhaust", "expected"),
    [
        # The real unit on 2026-12-07 and on 2026-12-01.
        (1.5, 16.0, 2.6, 92.4),
        (-3.0, 15.2, 0.1, 83.0),
        # Summer: the exchanger keeps the heat out instead.
        (32.0, 24.0, 30.0, 75.0),
        # Probe error must not show as more than everything or less than nothing.
        (0.0, 20.0, -0.5, 100.0),
        (0.0, 20.0, 21.0, 0.0),
    ],
)
def test_efficiency(
    outdoor: float, extract: float, exhaust: float, expected: float
) -> None:
    """The efficiency is the share of the temperature difference given up."""
    assert heat_recovery_efficiency(outdoor, extract, exhaust) == expected


@pytest.mark.parametrize(
    ("outdoor", "extract", "exhaust"),
    [
        (None, 20.0, 5.0),
        (0.0, None, 5.0),
        (0.0, 20.0, None),
        # Too close to tell anything from probes a few tenths off each.
        (19.0, 20.0, 19.5),
        (20.0, 20.0, 20.0),
    ],
)
def test_no_efficiency(
    outdoor: float | None, extract: float | None, exhaust: float | None
) -> None:
    """Nothing is reported when there is nothing to measure."""
    assert heat_recovery_efficiency(outdoor, extract, exhaust) is None
