"""Sensors for the TRENDnet PDU integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import OUTLET_COUNT, Outlet, PduStatus
from .coordinator import TrendnetPduConfigEntry, TrendnetPduCoordinator
from .energy import EnergyAccumulator
from .entity import TrendnetPduEntity

PARALLEL_UPDATES = 0

# A gap between readings longer than this many poll intervals (HA stopped,
# PDU unreachable) is not counted as energy; the minimum covers short polls.
ENERGY_MAX_GAP_POLLS = 4
ENERGY_MIN_MAX_GAP_S = 120.0


@dataclass(frozen=True, kw_only=True)
class PduSensorDescription(SensorEntityDescription):
    """A sensor for the whole PDU."""

    value_fn: Callable[[PduStatus], float | str | None]


@dataclass(frozen=True, kw_only=True)
class OutletSensorDescription(SensorEntityDescription):
    """A sensor repeated for each outlet."""

    value_fn: Callable[[Outlet], float | str | None]


PDU_SENSORS: tuple[PduSensorDescription, ...] = (
    PduSensorDescription(
        key="total_power",
        translation_key="total_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value_fn=lambda s: s.total_power,
    ),
    PduSensorDescription(
        key="total_current",
        translation_key="total_current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        value_fn=lambda s: s.total_current,
    ),
    PduSensorDescription(
        key="voltage",
        translation_key="input_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value_fn=lambda s: s.voltage,
    ),
    PduSensorDescription(
        key="frequency",
        translation_key="frequency",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        suggested_display_precision=1,
        value_fn=lambda s: s.frequency,
    ),
    PduSensorDescription(
        key="available_power",
        translation_key="available_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.available_power,
    ),
    PduSensorDescription(
        key="max_power",
        translation_key="max_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.max_power,
    ),
    PduSensorDescription(
        key="uptime",
        translation_key="uptime",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda s: s.uptime,
    ),
)

TEMPERATURE_SENSOR = PduSensorDescription(
    key="temperature",
    translation_key="temperature",
    device_class=SensorDeviceClass.TEMPERATURE,
    state_class=SensorStateClass.MEASUREMENT,
    suggested_display_precision=1,
    entity_category=EntityCategory.DIAGNOSTIC,
    value_fn=lambda s: s.temperature,
)

OUTLET_SENSORS: tuple[OutletSensorDescription, ...] = (
    OutletSensorDescription(
        key="power",
        translation_key="outlet_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value_fn=lambda o: o.power,
    ),
    OutletSensorDescription(
        key="voltage",
        translation_key="outlet_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value_fn=lambda o: o.voltage,
    ),
    OutletSensorDescription(
        key="current",
        translation_key="outlet_current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        value_fn=lambda o: o.current,
    ),
    OutletSensorDescription(
        key="name",
        translation_key="outlet_name",
        value_fn=lambda o: o.name,
    ),
)

TOTAL_ENERGY_SENSOR = SensorEntityDescription(
    key="total_energy",
    translation_key="total_energy",
    device_class=SensorDeviceClass.ENERGY,
    state_class=SensorStateClass.TOTAL_INCREASING,
    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    suggested_display_precision=3,
)

OUTLET_ENERGY_SENSOR = SensorEntityDescription(
    key="energy",
    translation_key="outlet_energy",
    device_class=SensorDeviceClass.ENERGY,
    state_class=SensorStateClass.TOTAL_INCREASING,
    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    suggested_display_precision=3,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrendnetPduConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the PDU and per-outlet sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        TrendnetPduSensor(coordinator, description) for description in PDU_SENSORS
    ]
    entities.append(TrendnetPduTemperatureSensor(coordinator, TEMPERATURE_SENSOR))
    entities.extend(
        TrendnetPduOutletSensor(coordinator, description, number)
        for number in range(1, OUTLET_COUNT + 1)
        for description in OUTLET_SENSORS
    )
    entities.append(TrendnetPduEnergySensor(coordinator, TOTAL_ENERGY_SENSOR, lambda s: s.total_power))
    entities.extend(
        TrendnetPduEnergySensor(coordinator, OUTLET_ENERGY_SENSOR, _outlet_power_fn(number), number)
        for number in range(1, OUTLET_COUNT + 1)
    )
    async_add_entities(entities)


def _outlet_power_fn(number: int) -> Callable[[PduStatus], float | None]:
    """Power reading for one outlet, or None if the PDU did not report it."""

    def power(status: PduStatus) -> float | None:
        outlet = status.outlets.get(number)
        return outlet.power if outlet else None

    return power


class TrendnetPduSensor(TrendnetPduEntity, SensorEntity):
    """A sensor for the whole PDU."""

    entity_description: PduSensorDescription

    def __init__(self, coordinator: TrendnetPduCoordinator, description: PduSensorDescription) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        """Current value."""
        return self.entity_description.value_fn(self.coordinator.data)


class TrendnetPduTemperatureSensor(TrendnetPduSensor):
    """Internal temperature, in whatever unit the PDU is set to show."""

    @property
    def native_unit_of_measurement(self) -> str:
        """The PDU reports °F or °C depending on its System Setting."""
        if self.coordinator.data.temperature_unit == "C":
            return UnitOfTemperature.CELSIUS
        return UnitOfTemperature.FAHRENHEIT


class TrendnetPduOutletSensor(TrendnetPduEntity, SensorEntity):
    """A sensor for one outlet."""

    entity_description: OutletSensorDescription

    def __init__(
        self,
        coordinator: TrendnetPduCoordinator,
        description: OutletSensorDescription,
        outlet: int,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, description.key, outlet)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Unavailable if the PDU did not report this outlet."""
        return super().available and self.outlet is not None

    @property
    def native_value(self) -> float | str | None:
        """Current value."""
        outlet = self.outlet
        return self.entity_description.value_fn(outlet) if outlet else None


class TrendnetPduEnergySensor(TrendnetPduEntity, RestoreSensor):
    """Energy (kWh) accumulated from the PDU's power readings.

    The PDU reports only instantaneous power, so energy is summed in Home
    Assistant on each poll and the running total is restored after a restart.
    Time while Home Assistant was stopped or the PDU was unreachable is not
    counted.
    """

    def __init__(
        self,
        coordinator: TrendnetPduCoordinator,
        description: SensorEntityDescription,
        power_fn: Callable[[PduStatus], float | None],
        outlet: int | None = None,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, description.key, outlet)
        self.entity_description = description
        self._power_fn = power_fn
        self._energy = EnergyAccumulator()

    @property
    def native_value(self) -> float:
        """Energy used since the sensor was created."""
        return round(self._energy.energy_kwh, 6)

    @property
    def _max_gap_s(self) -> float:
        interval = self.coordinator.update_interval
        polls = interval.total_seconds() * ENERGY_MAX_GAP_POLLS if interval else 0.0
        return max(polls, ENERGY_MIN_MAX_GAP_S)

    def _current_power(self) -> float | None:
        if not self.coordinator.last_update_success or self.coordinator.data is None:
            return None
        return self._power_fn(self.coordinator.data)

    async def async_added_to_hass(self) -> None:
        """Restore the running total, then start counting from now."""
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last is not None and last.native_value is not None:
            try:
                restored = float(last.native_value)
            except (TypeError, ValueError):
                restored = 0.0
            if restored > 0:
                self._energy.energy_kwh = restored
        self._energy.add_sample(self._current_power(), monotonic(), self._max_gap_s)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Add the energy used since the previous reading."""
        self._energy.add_sample(self._current_power(), monotonic(), self._max_gap_s)
        super()._handle_coordinator_update()
