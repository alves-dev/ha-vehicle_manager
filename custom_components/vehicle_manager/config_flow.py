"""Config flow for Vehicle Manager."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries

from .const import DOMAIN, INTEGRATION_NAME


class VehicleManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure the single global integration entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title=INTEGRATION_NAME, data={})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
