"""Values worked out from the unit's readings."""

from __future__ import annotations

# Below this difference between room and outdoor air the probes' own error
# (a few tenths of a degree each) outweighs what is being measured.
MIN_TEMPERATURE_SPAN = 3.0


def heat_recovery_efficiency(
    outdoor: float | None, extract: float | None, exhaust: float | None
) -> float | None:
    """Return the heat exchanger's temperature efficiency, in percent.

    Measured on the exhaust side: how much of the difference between room
    and outdoor air the extract air gave up on its way through the exchanger.
    The supply side cannot be used, because the supply probe sits after the
    reheater and reads the heater's work as well.

    ``None`` when a probe is missing or the temperatures are too close.
    """
    if outdoor is None or extract is None or exhaust is None:
        return None
    span = extract - outdoor
    if abs(span) < MIN_TEMPERATURE_SPAN:
        return None
    return round(max(0.0, min(100.0, (extract - exhaust) / span * 100)), 1)
