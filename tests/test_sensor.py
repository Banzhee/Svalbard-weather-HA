"""Setting up the integration and the sensors it creates."""
from __future__ import annotations

import asyncio
from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.isfjorden_weather.api import wind_chill
from custom_components.isfjorden_weather.const import BASE_URL, CONF_STATIONS, DOMAIN, STATIONS_BY_ID

from .conftest import mock_station, mock_station_error

DAUMANN = {"wind_speed_ms": 17.4, "wind_gust_ms": 19.8, "wind_dir_deg": 92.75, "air_temp_c": 2.47,
           "rel_humidity_pct": 78.2, "pressure_hpa": 1007.7}


def _entry(*stations: str) -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, title="Isfjorden Weather", unique_id=DOMAIN,
                           options={CONF_STATIONS: list(stations)})


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def state(hass: HomeAssistant, entity_id: str) -> str:
    st = hass.states.get(entity_id)
    assert st is not None, f"{entity_id} was not created"
    return st.state


async def test_sensors_from_live_shaped_data(hass: HomeAssistant, aioclient_mock) -> None:
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    mock_station(aioclient_mock, "daumannsodden", now, DAUMANN, history=[
        (5, {"wind_speed_ms": 17.4, "wind_gust_ms": 19.8, "air_temp_c": 2.47}),
        (300, {"wind_speed_ms": 20.1, "wind_gust_ms": 22.3, "air_temp_c": 2.9}),
        (600, {"wind_speed_ms": 3.4, "wind_gust_ms": 3.9, "air_temp_c": -0.7}),
        (26 * 60, {"wind_speed_ms": 30.0, "wind_gust_ms": 35.0, "air_temp_c": -10.0}),  # outside 24 h
    ])
    mock_station(aioclient_mock, "isfjord_radio", now, {"wind_speed_ms": 11.9, "wind_dir_deg": 104,
                                                        "air_temp_c": 2.1, "rel_humidity_pct": 69,
                                                        "pressure_hpa": 1011.3}, minutes_ago=10)
    # Breinosa's temperature sensor reports NAN; its logger has Max/Min fields for the 24 h values.
    mock_station(aioclient_mock, "breinosa", now, {"wind_speed_ms": 5.8, "wind_gust_ms": 7.6, "wind_dir_deg": 104.3,
                                                   "air_temp_c": "NAN", "pressure_hpa": 951.2})
    entry = _entry("daumannsodden", "isfjord_radio", "breinosa")
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    # Current conditions
    assert state(hass, "sensor.daumannsodden_wind_speed") == "17.4"
    assert state(hass, "sensor.daumannsodden_wind_gust") == "19.8"
    assert state(hass, "sensor.daumannsodden_wind_direction") == "92.75"
    assert state(hass, "sensor.daumannsodden_wind_from") == "E"
    assert state(hass, "sensor.daumannsodden_beaufort_force") == "8"
    assert hass.states.get("sensor.daumannsodden_beaufort_force").attributes["description"] == "Gale"
    assert state(hass, "sensor.daumannsodden_temperature") == "2.47"
    assert float(state(hass, "sensor.daumannsodden_feels_like")) == wind_chill(2.47, 17.4) < 0
    assert state(hass, "sensor.daumannsodden_humidity") == "78.2"
    assert state(hass, "sensor.daumannsodden_pressure") == "1007.7"

    # 24 h highs and lows ignore the 26 h old record
    assert state(hass, "sensor.daumannsodden_temperature_high_24_h") == "2.9"
    assert state(hass, "sensor.daumannsodden_temperature_low_24_h") == "-0.7"
    assert state(hass, "sensor.daumannsodden_wind_speed_high_24_h") == "20.1"
    assert state(hass, "sensor.daumannsodden_wind_speed_low_24_h") == "3.4"
    assert state(hass, "sensor.daumannsodden_wind_gust_high_24_h") == "22.3"
    assert state(hass, "sensor.daumannsodden_wind_gust_low_24_h") == "3.9"

    # Isfjord Radio: no gust sensor, and its UTC+1 logger clock is corrected
    assert hass.states.get("sensor.isfjord_radio_wind_gust") is None
    assert hass.states.get("sensor.isfjord_radio_wind_gust_high_24_h") is None
    assert state(hass, "sensor.isfjord_radio_wind_speed") == "11.9"
    assert state(hass, "sensor.isfjord_radio_last_reading") == (now - timedelta(minutes=10)).isoformat()

    # Breinosa: dead temperature sensor shows as unknown, not as a number
    assert state(hass, "sensor.breinosa_temperature") == STATE_UNKNOWN
    assert state(hass, "sensor.breinosa_feels_like") == STATE_UNKNOWN
    assert state(hass, "sensor.breinosa_wind_speed") == "5.8"

    # One device per station
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert sorted(d.name for d in devices) == ["Breinosa", "Daumannsodden", "Isfjord Radio"]


async def test_stale_station_is_unavailable(hass: HomeAssistant, aioclient_mock) -> None:
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    mock_station(aioclient_mock, "daumannsodden", now, DAUMANN, minutes_ago=5 * 60)
    await _setup(hass, _entry("daumannsodden"))

    assert state(hass, "sensor.daumannsodden_wind_speed") == STATE_UNAVAILABLE
    assert state(hass, "sensor.daumannsodden_temperature") == STATE_UNAVAILABLE
    # The time of the last reading stays visible so you can see how old it is
    assert state(hass, "sensor.daumannsodden_last_reading") == (now - timedelta(hours=5)).isoformat()


async def test_one_station_failing(hass: HomeAssistant, aioclient_mock) -> None:
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    mock_station(aioclient_mock, "daumannsodden", now, DAUMANN)
    mock_station_error(aioclient_mock, "gasoyane", 403)
    entry = _entry("daumannsodden", "gasoyane")
    await _setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, "sensor.daumannsodden_wind_speed") == "17.4"
    assert state(hass, "sensor.gasoyane_wind_speed") == STATE_UNAVAILABLE


async def test_timed_out_station_gets_no_history_request(hass: HomeAssistant, aioclient_mock) -> None:
    """A hung server costs one wait: no 24 h history is asked for a station that just timed out."""
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    mock_station(aioclient_mock, "daumannsodden", now, DAUMANN)
    aioclient_mock.get(BASE_URL, params={"uri": STATIONS_BY_ID["gasoyane"].uri}, exc=asyncio.TimeoutError())
    entry = _entry("daumannsodden", "gasoyane")
    await _setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, "sensor.daumannsodden_wind_speed") == "17.4"
    assert state(hass, "sensor.daumannsodden_temperature_high_24_h") == "2.47"
    assert state(hass, "sensor.gasoyane_wind_speed") == STATE_UNAVAILABLE
    assert state(hass, "sensor.gasoyane_temperature_high_24_h") == STATE_UNAVAILABLE
    gaseoy_calls = [str(call[1]) for call in aioclient_mock.mock_calls if "Gaseoy" in str(call[1])]
    assert len(gaseoy_calls) == 1 and "most-recent" in gaseoy_calls[0]


async def test_all_stations_failing_retries_setup(hass: HomeAssistant, aioclient_mock) -> None:
    mock_station_error(aioclient_mock, "daumannsodden", 502)
    entry = _entry("daumannsodden")
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass: HomeAssistant, aioclient_mock) -> None:
    now = dt_util.utcnow().replace(second=0, microsecond=0)
    mock_station(aioclient_mock, "daumannsodden", now, DAUMANN)
    entry = _entry("daumannsodden")
    await _setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
