"""Shared fixtures and helpers for the Isfjorden Weather tests."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from custom_components.isfjorden_weather.const import BASE_URL, STATIONS_BY_ID

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load integrations from custom_components/."""
    yield


def table(station_id: str, now: datetime, rows: list[tuple[int, dict[str, Any]]]) -> dict:
    """A LoggerNet DataQuery JSON body. rows: (minutes before now, {catalogue key: value})."""
    station = STATIONS_BY_ID[station_id]
    keys = sorted({k for _, values in rows for k in values if k in station.fields})
    data = []
    for minutes_ago, values in rows:
        stamp = now - timedelta(minutes=minutes_ago) + timedelta(hours=station.utc_offset_h)
        data.append({"time": stamp.strftime("%Y-%m-%dT%H:%M:%S"), "no": 1,
                     "vals": [values.get(k, "NAN") for k in keys]})
    return {"head": {"fields": [{"name": station.fields[k]} for k in keys]}, "data": data}


def mock_station(aioclient_mock, station_id: str, now: datetime, latest: dict[str, Any],
                 history: list[tuple[int, dict[str, Any]]] | None = None, minutes_ago: int = 5) -> None:
    """Register latest and 24 h responses for one station."""
    uri = STATIONS_BY_ID[station_id].uri
    aioclient_mock.get(BASE_URL, params={"uri": uri, "mode": "most-recent"},
                       json=table(station_id, now, [(minutes_ago, latest)]))
    aioclient_mock.get(BASE_URL, params={"uri": uri, "mode": "backfill"},
                       json=table(station_id, now, history or [(minutes_ago, latest)]))


def mock_station_error(aioclient_mock, station_id: str, status: int = 403) -> None:
    aioclient_mock.get(BASE_URL, params={"uri": STATIONS_BY_ID[station_id].uri}, status=status)
