"""Config and options flow for Isfjorden Weather."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import UnisClient, UnisError
from .const import CONF_STATIONS, DOMAIN, NAME, STATIONS, STATIONS_BY_ID


def _stations_schema(default: list[str]) -> vol.Schema:
    selector = SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=s.id, label=s.name) for s in STATIONS],
            multiple=True,
            mode=SelectSelectorMode.LIST,
        )
    )
    return vol.Schema({vol.Required(CONF_STATIONS, default=default): selector})


def _clean(selected: list[str]) -> list[str]:
    return [s for s in selected if s in STATIONS_BY_ID]


class IsfjordenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Isfjorden Weather from the UI."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        errors: dict[str, str] = {}
        if user_input is not None:
            stations = _clean(user_input.get(CONF_STATIONS, []))
            if not stations:
                errors["base"] = "no_stations"
            else:
                client = UnisClient(async_get_clientsession(self.hass))
                try:
                    await client.latest(STATIONS_BY_ID[stations[0]])
                except UnisError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(title=NAME, data={}, options={CONF_STATIONS: stations})

        default = (user_input or {}).get(CONF_STATIONS) or [s.id for s in STATIONS]
        return self.async_show_form(step_id="user", data_schema=_stations_schema(default), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return IsfjordenOptionsFlow()


class IsfjordenOptionsFlow(OptionsFlow):
    """Change which stations are included."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            stations = _clean(user_input.get(CONF_STATIONS, []))
            if stations:
                return self.async_create_entry(data={CONF_STATIONS: stations})
            errors["base"] = "no_stations"
        current = self.config_entry.options.get(CONF_STATIONS, [])
        return self.async_show_form(step_id="init", data_schema=_stations_schema(current), errors=errors)
