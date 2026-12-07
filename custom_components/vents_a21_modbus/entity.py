"""Base entity for a Vents A21 unit."""

from __future__ import annotations

from collections.abc import Awaitable

from modbus_connection import ModbusError

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import VentsCoordinator
from .device import VentsA21


class VentsEntity(CoordinatorEntity[VentsCoordinator]):
    """Defines a base Vents A21 entity."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: VentsCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=entry.title,
            sw_version=coordinator.device.status.firmware_version,
        )

    @property
    def device(self) -> VentsA21:
        """The unit this entity belongs to."""
        return self.coordinator.device

    async def _async_send(self, *writes: Awaitable[None]) -> None:
        """Run writes in order, then read the unit back."""
        try:
            for write in writes:
                await write
        except ValueError as err:
            # Stopped by the register map's own limits; nothing was sent.
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_value",
                translation_placeholders={"error": str(err)},
            ) from err
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        finally:
            for write in writes:
                if hasattr(write, "close"):
                    write.close()
            # Read back at once: a debounced refresh would leave the state stale.
            await self.coordinator.async_refresh()
