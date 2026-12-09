"""Local setup; controls require a separate confirmation form."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import DOMAIN, SUPPORTED_AMPS
from .local import ElectroSClient


def control_schema():
    return vol.Schema({vol.Required("max_amps", default=6): vol.In(SUPPORTED_AMPS),
                       vol.Required("confirm_control", default=False): bool})


class ElectroSLocalFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            host = user_input["host"].strip()
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()
            try:
                await ElectroSClient(host).read()
            except (OSError, TimeoutError, EOFError, ValueError, UnicodeError):
                errors["base"] = "cannot_connect"
            else:
                self._pending = {**user_input, "host": host, "max_amps": 6}
                if user_input["enable_control"]:
                    return await self.async_step_control()
                return self.async_create_entry(title="ElectroS · Автомобиль", data=self._pending)
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema({
            vol.Required("host"): str,
            vol.Required("interval", default=30): vol.All(vol.Coerce(int), vol.Range(min=15, max=300)),
            vol.Required("enable_control", default=False): bool,
        }))

    async def async_step_control(self, user_input=None):
        errors = {}
        if user_input is not None:
            if not user_input["confirm_control"]:
                errors["base"] = "confirmation_required"
            else:
                self._pending["max_amps"] = user_input["max_amps"]
                return self.async_create_entry(title="ElectroS · Автомобиль", data=self._pending)
        return self.async_show_form(step_id="control", data_schema=control_schema(), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ElectroSOptionsFlow()


class ElectroSOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            host = user_input["host"].strip()
            # Host identifies the device: do not silently create a new device/duplicate IDs.
            if host != self.config_entry.data["host"]:
                errors["base"] = "host_change"
            elif not user_input["enable_control"]:
                # Allow opting out even when the station is unreachable.
                return self.async_create_entry(title="", data={**user_input, "host": host, "max_amps": 6})
            else:
                try:
                    await ElectroSClient(host).read()
                except (OSError, TimeoutError, EOFError, ValueError, UnicodeError):
                    errors["base"] = "cannot_connect"
                else:
                    self._pending = {**user_input, "host": host, "max_amps": 6}
                    if user_input["enable_control"]:
                        return await self.async_step_control()
                    return self.async_create_entry(title="", data=self._pending)
        return self.async_show_form(step_id="init", errors=errors, data_schema=vol.Schema({
            vol.Required("host", default=current["host"]): str,
            vol.Required("interval", default=current["interval"]): vol.All(vol.Coerce(int), vol.Range(min=15, max=300)),
            vol.Required("enable_control", default=current.get("enable_control", False)): bool,
        }))

    async def async_step_control(self, user_input=None):
        errors = {}
        if user_input is not None:
            if not user_input["confirm_control"]:
                errors["base"] = "confirmation_required"
            else:
                self._pending["max_amps"] = user_input["max_amps"]
                return self.async_create_entry(title="", data=self._pending)
        return self.async_show_form(step_id="control", data_schema=control_schema(), errors=errors)
