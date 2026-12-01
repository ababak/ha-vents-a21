"""Buttons of a Vents A21 unit."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import VentsConfigEntry
from .device import VentsA21
from .entity import VentsEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class VentsButtonDescription(ButtonEntityDescription):
    """Describe a Vents A21 button."""

    press_fn: Callable[[VentsA21], Awaitable[None]]


# The unit's factory reset coil is left out on purpose.
BUTTONS: tuple[VentsButtonDescription, ...] = (
    VentsButtonDescription(
        key="reset_filter_timer",
        translation_key="reset_filter_timer",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda device: device.async_reset_filter_timer(),
    ),
    VentsButtonDescription(
        key="reset_alarms",
        translation_key="reset_alarms",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda device: device.async_reset_alarms(),
    ),
    VentsButtonDescription(
        key="sync_clock",
        translation_key="sync_clock",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        press_fn=lambda device: device.async_set_clock(dt_util.now()),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities(
        VentsButton(entry.runtime_data, description) for description in BUTTONS
    )


class VentsButton(VentsEntity, ButtonEntity):
    """A one-shot command to the unit."""

    entity_description: VentsButtonDescription

    async def async_press(self) -> None:
        """Send the command."""
        await self._async_send(self.entity_description.press_fn(self.device))
