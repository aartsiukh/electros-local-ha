"""Coordinator policies under a minimal HA test double, not full HA runtime tests."""
import asyncio
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


def load_integration():
    modules = {name: ModuleType(name) for name in [
        "homeassistant", "homeassistant.const", "homeassistant.exceptions",
        "homeassistant.helpers", "homeassistant.helpers.update_coordinator",
    ]}
    modules["homeassistant.const"].Platform = SimpleNamespace(SENSOR="sensor", SWITCH="switch", NUMBER="number")
    modules["homeassistant.exceptions"].HomeAssistantError = RuntimeError

    class CoordinatorDouble:
        def __init__(self, hass, logger, **kwargs):
            self.hass = hass
            self.update_interval = kwargs["update_interval"]
        async def async_config_entry_first_refresh(self):
            self.data = await self._async_update_data()
        def async_set_updated_data(self, data):
            self.data = data

    modules["homeassistant.helpers.update_coordinator"].DataUpdateCoordinator = CoordinatorDouble
    modules["homeassistant.helpers.update_coordinator"].UpdateFailed = RuntimeError
    path = Path(__file__).parents[1]/"custom_components/electros_local_monitor"
    spec = importlib.util.spec_from_file_location("electros_test_integration", path/"__init__.py", submodule_search_locations=[str(path)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


integration = load_integration()


class CoordinatorPolicies(unittest.IsolatedAsyncioTestCase):
    def coordinator(self, controls=False):
        entry = SimpleNamespace(data={"host": "192.168.1.50", "interval": 30, "enable_control": controls, "max_amps": 16}, options={})
        co = integration.ElectroSCoordinator(SimpleNamespace(), entry)
        co.api.read = AsyncMock(return_value={"status_code": 1})
        co.api.command = AsyncMock(return_value={"status_code": 2})
        return co

    async def test_idle_slider_does_not_start(self):
        co = self.coordinator(True)
        await co.async_set_target(12)
        co.api.command.assert_not_awaited()
        self.assertEqual(co.target_amps, 12)

    async def test_charging_slider_uses_one_start(self):
        co = self.coordinator(True)
        co.api.read.return_value = {"status_code": 2}
        await co.async_set_target(12)
        co.api.command.assert_awaited_once_with("start", 12)

    async def test_read_only_cannot_set_current(self):
        co = self.coordinator()
        with self.assertRaises(RuntimeError):
            await co.async_set_target(12)
        co.api.read.assert_not_awaited()
        co.api.command.assert_not_awaited()

    async def test_above_limit_rejected_before_io(self):
        co = self.coordinator(True)
        with self.assertRaises(ValueError):
            await co.async_set_target(32)
        co.api.read.assert_not_awaited()
        co.api.command.assert_not_awaited()

    async def test_command_error_is_not_retried(self):
        co = self.coordinator(True)
        co.api.command.side_effect = integration.local.CommandUnconfirmed("Check actual state")
        with self.assertRaises(RuntimeError):
            await co.async_control("start", 12)
        self.assertEqual(co.api.command.await_count, 1)

    async def test_polling_never_commands(self):
        co = self.coordinator(True)
        await co._async_update_data()
        co.api.command.assert_not_awaited()

    async def test_old_read_only_entry_stays_sensor_only(self):
        entry = MagicMock()
        entry.data = {"host": "192.168.1.50", "interval": 30}
        entry.options = {}
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_forward_entry_setups=AsyncMock()))
        with patch.object(integration.ElectroSClient, "read", new=AsyncMock(return_value={"status_code": 1})):
            await integration.async_setup_entry(hass, entry)
        hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(entry, ["sensor"])


if __name__ == "__main__":
    unittest.main()
