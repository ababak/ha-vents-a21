"""Data update coordinator for a Vents A21 unit."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

from modbus_connection import ModbusError
from modbus_connection.model import UpdateReport

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CLOCK_DRIFT_TOLERANCE,
    CLOCK_SYNC_RETRY,
    CLOCK_SYNC_THRESHOLD,
    CONF_SYNC_CLOCK,
    SCAN_INTERVAL,
)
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
        # When setting the clock last did not help; None once it has.
        self._clock_failed_at: datetime | None = None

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
        if self._clock_needs_setting():
            await self._async_set_clock()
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

    def _clock_is_off(self) -> bool:
        """Whether the clock holds no real date or is too far from the time here."""
        return self.clock_drift is None or abs(self.clock_drift) > CLOCK_SYNC_THRESHOLD

    def _clock_needs_setting(self) -> bool:
        """Whether to set the clock now.

        The option is read on every poll, so changing it needs no reload.
        Only a write that did not help is followed by a pause: one that
        worked leaves nothing to repeat, and the time here may still jump
        soon after a start, before the host has synchronised its own clock.
        """
        if not self.config_entry.options.get(CONF_SYNC_CLOCK, False):
            return False
        if not self._clock_is_off():
            return False
        if self._clock_failed_at is None:
            return True
        waited = (dt_util.utcnow() - self._clock_failed_at).total_seconds()
        return waited >= CLOCK_SYNC_RETRY

    async def _async_set_clock(self) -> None:
        """Set the unit's clock to the time here and see whether it took it.

        The readings of this poll are good whatever happens here, so a
        failure is logged and the update still succeeds.
        """
        was = self.clock_drift
        try:
            await self.device.async_set_clock(dt_util.now())
            await self.device.settings.async_update()
        except ModbusError as err:
            self._clock_failed_at = dt_util.utcnow()
            _LOGGER.warning(
                "Could not set the clock of %s, trying again in an hour: %s",
                self.name,
                err,
            )
            return
        # Take the fresh reading as it is, however close to the old value.
        self.clock_drift = None
        self._measure_clock_drift()
        if self._clock_is_off():
            self._clock_failed_at = dt_util.utcnow()
            _LOGGER.warning(
                "%s accepted a new clock time but did not take it, "
                "trying again in an hour",
                self.name,
            )
            return
        self._clock_failed_at = None
        _LOGGER.info(
            "Set the clock of %s, which was %s",
            self.name,
            "not set" if was is None else f"{was} s off",
        )
