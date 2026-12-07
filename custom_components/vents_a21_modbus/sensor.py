"""Sensors of a Vents A21 unit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    CONCENTRATION_PARTS_PER_MILLION,
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import VentsConfigEntry
from .device import (
    ALARM_CODES,
    AlarmState,
    FilterState,
    VentilationMode,
    VentsA21,
)
from .entity import VentsEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class VentsSensorDescription(SensorEntityDescription):
    """Describe a Vents A21 sensor."""

    value_fn: Callable[[VentsA21], StateType]
    # Whether the unit has the hardware behind this sensor; checked at setup.
    exists_fn: Callable[[VentsA21], bool] = lambda device: True
    attributes_fn: Callable[[VentsA21], dict[str, Any]] | None = None


def _temperature(key: str, **kwargs) -> VentsSensorDescription:
    return VentsSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda device: getattr(device.status, key),
        **kwargs,
    )


def _percent(key: str, **kwargs) -> VentsSensorDescription:
    return VentsSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda device: getattr(device.status, key),
        **kwargs,
    )


def _fitted(key: str) -> Callable[[VentsA21], bool]:
    """A probe that reads nothing at setup is not fitted."""
    return lambda device: getattr(device.status, key) is not None


def _mode(mode: VentilationMode) -> Callable[[VentsA21], bool]:
    return lambda device: device.settings.ventilation_mode is mode


ALARM_MESSAGE_NONE = "none"
ALARM_MESSAGE_UNKNOWN = "unknown"


def _alarm_message(device: VentsA21) -> str:
    """The most serious thing raised right now, as a translatable state."""
    alarms = device.status.active_alarms
    return alarms[0].key if alarms else ALARM_MESSAGE_NONE


def _alarm_attributes(device: VentsA21) -> dict[str, Any]:
    """Everything raised right now, for automations and notifications."""
    alarms = device.status.active_alarms
    return {
        "codes": [alarm.code for alarm in alarms],
        "descriptions": [alarm.description for alarm in alarms],
    }


SENSORS: tuple[VentsSensorDescription, ...] = (
    _temperature("outdoor_temperature"),
    _temperature("supply_temperature"),
    _temperature("extract_temperature"),
    _temperature("exhaust_temperature"),
    _temperature("control_temperature", entity_registry_enabled_default=False),
    _temperature("external_temperature", exists_fn=_fitted("external_temperature")),
    _temperature("water_temperature", exists_fn=_fitted("water_temperature")),
    _temperature(
        "supply_setpoint",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    VentsSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda device: device.status.humidity,
        exists_fn=_fitted("humidity"),
    ),
    VentsSensorDescription(
        key="external_humidity",
        translation_key="external_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda device: device.status.external_humidity,
        exists_fn=_fitted("external_humidity"),
    ),
    VentsSensorDescription(
        key="co2",
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        value_fn=lambda device: device.status.co2,
        exists_fn=_fitted("co2"),
    ),
    VentsSensorDescription(
        key="external_co2",
        translation_key="external_co2",
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        value_fn=lambda device: device.status.external_co2,
        exists_fn=_fitted("external_co2"),
    ),
    VentsSensorDescription(
        key="pm25",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda device: device.status.pm25,
        exists_fn=_fitted("pm25"),
    ),
    VentsSensorDescription(
        key="external_pm25",
        translation_key="external_pm25",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda device: device.status.external_pm25,
        exists_fn=_fitted("external_pm25"),
    ),
    _percent("voc", exists_fn=_fitted("voc")),
    _percent("external_voc", exists_fn=_fitted("external_voc")),
    VentsSensorDescription(
        key="supply_air_flow",
        translation_key="supply_air_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        value_fn=lambda device: device.status.supply_air_flow,
        exists_fn=_mode(VentilationMode.CONSTANT_FLOW),
    ),
    VentsSensorDescription(
        key="extract_air_flow",
        translation_key="extract_air_flow",
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        value_fn=lambda device: device.status.extract_air_flow,
        exists_fn=_mode(VentilationMode.CONSTANT_FLOW),
    ),
    VentsSensorDescription(
        key="supply_pressure",
        translation_key="supply_pressure",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.PA,
        value_fn=lambda device: device.status.supply_pressure,
        exists_fn=_mode(VentilationMode.CONSTANT_PRESSURE),
    ),
    VentsSensorDescription(
        key="extract_pressure",
        translation_key="extract_pressure",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.PA,
        value_fn=lambda device: device.status.extract_pressure,
        exists_fn=_mode(VentilationMode.CONSTANT_PRESSURE),
    ),
    _percent("supply_fan_speed"),
    _percent("extract_fan_speed"),
    VentsSensorDescription(
        key="supply_fan_rpm",
        translation_key="supply_fan_rpm",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=lambda device: device.status.supply_fan_rpm,
    ),
    VentsSensorDescription(
        key="extract_fan_rpm",
        translation_key="extract_fan_rpm",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        value_fn=lambda device: device.status.extract_fan_rpm,
    ),
    _percent("main_heater_output"),
    _percent("preheater_output", entity_registry_enabled_default=False),
    _percent("bypass_position"),
    VentsSensorDescription(
        key="filter_state",
        translation_key="filter_state",
        device_class=SensorDeviceClass.ENUM,
        options=[state.name.lower() for state in FilterState],
        value_fn=lambda device: (
            None
            if device.status.filter_state is None
            else device.status.filter_state.name.lower()
        ),
    ),
    VentsSensorDescription(
        key="filter_timer_days",
        translation_key="filter_timer_days",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        value_fn=lambda device: device.status.filter_timer_days,
    ),
    VentsSensorDescription(
        key="alarm_state",
        translation_key="alarm_state",
        device_class=SensorDeviceClass.ENUM,
        options=[state.name.lower() for state in AlarmState],
        value_fn=lambda device: (
            None
            if device.status.alarm_state is None
            else device.status.alarm_state.name.lower()
        ),
    ),
    VentsSensorDescription(
        key="alarm_codes",
        translation_key="alarm_codes",
        value_fn=lambda device: (
            ", ".join(str(code) for code in device.status.active_alarm_codes) or "-"
        ),
    ),
    VentsSensorDescription(
        key="alarm_message",
        translation_key="alarm_message",
        device_class=SensorDeviceClass.ENUM,
        options=[
            ALARM_MESSAGE_NONE,
            *(alarm.key for alarm in ALARM_CODES.values()),
            ALARM_MESSAGE_UNKNOWN,
        ],
        value_fn=_alarm_message,
        attributes_fn=_alarm_attributes,
    ),
    VentsSensorDescription(
        key="heat_recovery_efficiency",
        translation_key="heat_recovery_efficiency",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda device: device.heat_recovery_efficiency,
    ),
    VentsSensorDescription(
        key="timer_remaining",
        translation_key="timer_remaining",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value_fn=lambda device: device.status.timer_remaining_minutes,
    ),
    VentsSensorDescription(
        key="operating_hours",
        translation_key="operating_hours",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda device: device.status.operating_hours,
    ),
    VentsSensorDescription(
        key="rtc_battery_voltage",
        translation_key="rtc_battery_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        suggested_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda device: device.status.rtc_battery_voltage,
    ),
)

CLOCK_DRIFT = SensorEntityDescription(
    key="clock_drift",
    translation_key="clock_drift",
    device_class=SensorDeviceClass.DURATION,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement=UnitOfTime.SECONDS,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VentsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors the unit has hardware for."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(
                VentsSensor(coordinator, description)
                for description in SENSORS
                if description.exists_fn(coordinator.device)
            ),
            VentsClockDriftSensor(coordinator, CLOCK_DRIFT),
        ]
    )


class VentsSensor(VentsEntity, SensorEntity):
    """A reading of the unit."""

    entity_description: VentsSensorDescription

    @property
    def native_value(self) -> StateType:
        """Return the reading."""
        return self.entity_description.value_fn(self.device)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return what the reading alone does not tell."""
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.device)


class VentsClockDriftSensor(VentsEntity, SensorEntity):
    """How far the unit's clock is ahead of Home Assistant's, in seconds.

    The week schedule runs on that clock. The unit keeps local time with no
    time zone, so the comparison is with the local time here.
    """

    @property
    def native_value(self) -> int | None:
        """Return the drift; negative for a clock that is behind."""
        return self.coordinator.clock_drift
