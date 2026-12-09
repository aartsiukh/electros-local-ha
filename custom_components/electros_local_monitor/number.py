"""Desired charging current, bounded by the user-configured station/circuit limit."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.api.controls:
        async_add_entities([ElectroSCurrentNumber(entry.runtime_data)])


class ElectroSCurrentNumber(CoordinatorEntity, NumberEntity):
    _attr_has_entity_name = True
    _attr_name = "Цільовий струм (experimental)"
    _attr_native_min_value = 6
    _attr_native_step = 2
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.host}_charging_amps"
        self._attr_native_max_value = coordinator.api.max_amps
        self._attr_device_info = {"identifiers": {(DOMAIN, coordinator.host)}}

    @property
    def available(self):
        return super().available and self.coordinator.data.get("status_code") not in (7, 77)

    @property
    def native_value(self):
        return self.coordinator.target_amps

    async def async_set_native_value(self, value):
        if value != int(value):
            from homeassistant.exceptions import HomeAssistantError
            raise HomeAssistantError("Choose a supported whole-amp value")
        await self.coordinator.async_set_target(int(value))
