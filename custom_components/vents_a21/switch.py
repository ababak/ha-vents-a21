"""Switches of a Vents A21 unit."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VentsConfigEntry
from .entity import VentsEntity

PARALLEL_UPDATES = 1

# The key is the coil's name on the settings component.
SWITCHES: tuple[SwitchEntityDescription, ...] = (
    SwitchEntityDescription(key="timer", translation_key="timer"),
    SwitchEntityDescription(key="week_schedule", translation_key="week_schedule"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    async_add_entities(
        VentsSwitch(entry.runtime_data, description) for description in SWITCHES
    )


class VentsSwitch(VentsEntity, SwitchEntity):
    """A function of the unit that is either on or off."""

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return getattr(self.device.settings, self.entity_description.key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the function on."""
        await self._async_send(
            self.device.settings.write(self.entity_description.key, True)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the function off."""
        await self._async_send(
            self.device.settings.write(self.entity_description.key, False)
        )
