"""Local ElectroS sensors, with explicitly enabled experimental controls."""
import asyncio
from datetime import timedelta
import logging

from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .local import ElectroSClient


class ElectroSCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        self.settings = {**entry.data, **entry.options}
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=timedelta(seconds=self.settings["interval"]))
        self.host = self.settings["host"]
        self.api = ElectroSClient(self.host, controls=self.settings.get("enable_control", False),
                                 max_amps=self.settings.get("max_amps", 6))
        self.target_amps = 6
        self._io_lock = asyncio.Lock()

    async def _async_update_data(self):
        try:
            async with self._io_lock:
                return await self.api.read()
        except (OSError, TimeoutError, EOFError, ValueError, UnicodeError) as error:
            raise UpdateFailed("Local station telemetry unavailable") from error

    async def async_control(self, action, amps=None):
        try:
            async with self._io_lock:
                data = await self.api.command(action, amps)
            self.async_set_updated_data(data)
        except Exception as error:
            # No automatic retry: an interrupted command might already be applied.
            raise HomeAssistantError(str(error)) from error

    async def async_set_target(self, amps):
        if not self.api.controls:
            raise HomeAssistantError("Controls are disabled")
        from .local import command_payload
        command_payload("start", amps, self.api.max_amps)
        try:
            async with self._io_lock:
                current = await self.api.read()
                self.target_amps = amps
                if current["status_code"] == 2:
                    current = await self.api.command("start", amps)
            self.async_set_updated_data(current)
        except Exception as error:
            raise HomeAssistantError(str(error)) from error


async def async_setup_entry(hass, entry):
    coordinator = ElectroSCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    platforms = [Platform.SENSOR]
    if coordinator.api.controls:
        platforms += [Platform.SWITCH, Platform.NUMBER]
    await hass.config_entries.async_forward_entry_setups(entry, platforms)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    platforms = [Platform.SENSOR]
    if entry.runtime_data.api.controls:
        platforms += [Platform.SWITCH, Platform.NUMBER]
    return await hass.config_entries.async_unload_platforms(entry, platforms)
