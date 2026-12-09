"""Telemetry sensors. Existing 0.1 entity unique IDs remain unchanged."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    UnitOfPower, UnitOfEnergy, UnitOfElectricCurrent, UnitOfElectricPotential,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

DESCRIPTIONS = [
    ("power", "Мощность зарядки", SensorDeviceClass.POWER, UnitOfPower.WATT, SensorStateClass.MEASUREMENT),
    ("energy", "Счётчик энергии станции", SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR, SensorStateClass.TOTAL_INCREASING),
    ("current", "Ток зарядки", SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE, SensorStateClass.MEASUREMENT),
    ("voltage", "Напряжение", SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT, SensorStateClass.MEASUREMENT),
    ("status", "Статус", None, None, None),
]


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ElectroSSensor(entry.runtime_data, description) for description in DESCRIPTIONS])


class ElectroSSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, description):
        super().__init__(coordinator)
        (self.key, self._attr_name, self._attr_device_class,
         self._attr_native_unit_of_measurement, self._attr_state_class) = description
        self._attr_unique_id = f"{coordinator.host}_{self.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.host)},
            "name": "ElectroS · Автомобиль", "manufacturer": "ElectroS",
            "model": "Local WiFi", "configuration_url": f"http://{coordinator.host}",
        }

    @property
    def available(self):
        return super().available and self.coordinator.data.get("status_code") not in (7, 77)

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)

    @property
    def extra_state_attributes(self):
        attributes = {"connection": "local WebSocket", "poll_interval_s": int(self.coordinator.update_interval.total_seconds())}
        if self.key == "current":
            attributes["configured_current_a"] = self.coordinator.data.get("configured_current")
        return attributes
