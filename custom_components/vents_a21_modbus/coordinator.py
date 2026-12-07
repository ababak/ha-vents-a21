"""Data update coordinator for a Vents A21 unit."""

from __future__ import annotations

from datetime import timedelta
import logging

from modbus_connection import ModbusError
from modbus_connection.model import UpdateReport

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CLOCK_DRIFT_TOLERANCE, SCAN_INTERVAL
from .device import VentsA21

_LOGGER = logging.getLogger(__name__)

type VentsConfigEntry = ConfigEntry[VentsCoordinator]


class VentsCoordinator(DataUpdateCoordinator[UpdateReport]):
    """Poll the unit's readings and settings."""

    config_entry: VentsConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: VentsConfigEntry, device: VentsA21
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(seconds=SCAN_INTERVAL),
        )
        self.device = device
        # Seconds the unit's clock is ahead of Home Assistant's local time.
        self.clock_drift: int | None = None

    async def _async_update_data(self) -> UpdateReport:
        try:
            report = await self.device.async_update()
        except ModbusError as err:
            raise UpdateFailed(f"Modbus request failed: {err}") from err
        if report.failed:
            causes = ", ".join(
                f"{name}: {cause}" for name, cause in report.failed.items()
            )
            raise UpdateFailed(f"Could not read {causes}")
        self._measure_clock_drift()
        return report

    def _measure_clock_drift(self) -> None:
        """Compare the clock just read with the time here.

        The unit counts whole seconds, so two readings of the same drift can
        differ by one. The value kept moves only once a reading has left it
        by more than the tolerance, which spares a state change every poll.
        """
        clock = self.device.settings.clock
        if clock is None:
            self.clock_drift = None
            return
        here = dt_util.now().replace(tzinfo=None)
        drift = round((clock - here).total_seconds())
        if (
            self.clock_drift is None
            or abs(drift - self.clock_drift) > CLOCK_DRIFT_TOLERANCE
        ):
            self.clock_drift = drift
