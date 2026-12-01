"""Config and options flows."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.isfjorden_weather.const import BASE_URL, CONF_STATIONS, DOMAIN, STATIONS, STATIONS_BY_ID

from .conftest import mock_station

LATEST = {"wind_speed_ms": 9.4, "wind_gust_ms": 11.8, "wind_dir_deg": 95, "air_temp_c": 2.3}


async def test_user_flow_creates_entry(hass: HomeAssistant, aioclient_mock) -> None:
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    mock_station(aioclient_mock, "gasoyane", now, LATEST)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch("custom_components.isfjorden_weather.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_STATIONS: ["gasoyane", "daumannsodden"]})
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Isfjorden Weather"
    assert result["options"] == {CONF_STATIONS: ["gasoyane", "daumannsodden"]}


async def test_user_flow_needs_a_station(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATIONS: []})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_stations"}


async def test_user_flow_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    # LoggerNet answers some errors as plain text with status 200
    aioclient_mock.get(BASE_URL, params={"uri": STATIONS_BY_ID["gasoyane"].uri},
                       text="source query failed: invalid station name")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATIONS: ["gasoyane"]})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_only_one_instance(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, options={CONF_STATIONS: ["gasoyane"]}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow_changes_stations(hass: HomeAssistant, aioclient_mock) -> None:
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    for station in STATIONS:
        mock_station(aioclient_mock, station.id, now, LATEST)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, options={CONF_STATIONS: ["gasoyane"]})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.kapp_thordsen_wind_speed") is None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_STATIONS: ["gasoyane", "kapp_thordsen"]})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_STATIONS: ["gasoyane", "kapp_thordsen"]}
    assert hass.states.get("sensor.kapp_thordsen_wind_speed").state == "9.4"
