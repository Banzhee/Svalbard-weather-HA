"""Isfjorden Weather: live UNIS and IWIN weather stations around Longyearbyen, Svalbard."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import UnisClient
from .const import CONF_STATIONS, DOMAIN, STATIONS_BY_ID
from .coordinator import IsfjordenCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

type IsfjordenConfigEntry = ConfigEntry[IsfjordenCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: IsfjordenConfigEntry) -> bool:
    """Start polling the selected stations."""
    stations = [STATIONS_BY_ID[s] for s in entry.options.get(CONF_STATIONS, []) if s in STATIONS_BY_ID]
    client = UnisClient(async_get_clientsession(hass))
    coordinator = IsfjordenCoordinator(hass, entry, client, stations)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IsfjordenConfigEntry) -> bool:
    """Stop polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: IsfjordenConfigEntry) -> None:
    """Apply a changed station list."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: IsfjordenConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow deleting the device of a station that is no longer selected."""
    selected = set(entry.options.get(CONF_STATIONS, []))
    return not any(domain == DOMAIN and station_id in selected for domain, station_id in device.identifiers)
