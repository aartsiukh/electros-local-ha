"""Experimental charging switch, only created with explicit configuration opt-in."""
from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.api.controls:
        async_add_entities([ElectroSChargingSwitch(entry.runtime_data)])


class ElectroSChargingSwitch(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_name = "Заряджання (experimental)"
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.host}_charging_switch"
        self._attr_device_info = {"identifiers": {(DOMAIN, coordinator.host)}}

    @property
    def available(self):
        return super().available and self.coordinator.data.get("status_code") not in (7, 77)

    @property
    def is_on(self):
        return self.coordinator.data["status_code"] == 2

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_control("start", self.coordinator.target_amps)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_control("stop")
