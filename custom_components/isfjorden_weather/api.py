"""Async client for the UNIS LoggerNet web API.

Kept free of Home Assistant imports so it can be used and tested on its own.
"""
from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from .const import BASE_URL, HISTORY_PARALLEL, HISTORY_TIMEOUT_S, LATEST_TIMEOUT_S, USER_AGENT, Station

BEAUFORT_MIN = (0.3, 1.6, 3.4, 5.5, 8.0, 10.8, 13.9, 17.2, 20.8, 24.5, 28.5, 32.7)
BEAUFORT_NAMES = (
    "Calm", "Light air", "Light breeze", "Gentle breeze", "Moderate breeze", "Fresh breeze",
    "Strong breeze", "Near gale", "Gale", "Strong gale", "Storm", "Violent storm", "Hurricane force",
)
COMPASS_POINTS = (
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
)


class UnisError(Exception):
    """The UNIS server answered with something we can't use."""


class UnisConnectionError(UnisError):
    """The UNIS server could not be reached or refused the request."""


@dataclass(frozen=True)
class Reading:
    """The latest record of a station, normalised to UTC and the catalogue's keys."""

    time: datetime
    values: dict[str, float | None]


@dataclass(frozen=True)
class Extremes:
    """Highs and lows over a period, from the raw records."""

    hours: int
    temp_max: float | None = None
    temp_min: float | None = None
    wind_max: float | None = None
    wind_min: float | None = None
    gust_max: float | None = None
    gust_min: float | None = None


def to_number(value: Any) -> float | None:
    """Logger value to float; NAN strings and the -100 "no sensor" sentinel become None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if math.isnan(value) or value <= -99:
        return None
    return round(float(value), 2)


def beaufort(wind_ms: float | None) -> int | None:
    """Beaufort force for a wind speed in m/s."""
    if wind_ms is None:
        return None
    force = 0
    while force < len(BEAUFORT_MIN) and wind_ms >= BEAUFORT_MIN[force]:
        force += 1
    return force


def cardinal(degrees: float | None) -> str | None:
    """16-point compass direction for a bearing in degrees."""
    if degrees is None:
        return None
    return COMPASS_POINTS[round((degrees % 360) / 22.5) % 16]


def wind_chill(temp_c: float | None, wind_ms: float | None) -> float | None:
    """Wind chill (Environment Canada / JAG-TI). Defined for T <= 10 °C and wind >= 4.8 km/h."""
    if temp_c is None or wind_ms is None:
        return None
    kmh = wind_ms * 3.6
    if temp_c > 10 or kmh < 4.8:
        return None
    p = kmh ** 0.16
    return round(13.12 + 0.6215 * temp_c - 11.37 * p + 0.3965 * temp_c * p, 1)


def feels_like(temp_c: float | None, wind_ms: float | None) -> float | None:
    """Wind chill where it applies, otherwise the air temperature."""
    chill = wind_chill(temp_c, wind_ms)
    return chill if chill is not None else temp_c


def _to_utc(station: Station, stamp: str) -> datetime:
    local = datetime.fromisoformat(stamp[:19])
    return (local - timedelta(hours=station.utc_offset_h)).replace(tzinfo=timezone.utc)


class UnisClient:
    """Reads station tables through the LoggerNet ``DataQuery`` command."""

    def __init__(self, session: aiohttp.ClientSession, base_url: str = BASE_URL,
                 history_parallel: int = HISTORY_PARALLEL) -> None:
        self._session = session
        self._base_url = base_url
        # Latest readings are light and run for all stations at once, so a hung server costs one
        # timeout per refresh; 24 h history queries are heavier and limited.
        self._history_limit = asyncio.Semaphore(history_parallel)

    async def _query(self, uri: str, mode: str, p1: int, timeout: float) -> tuple[list[str], list[dict]]:
        if mode == "backfill":
            async with self._history_limit:
                return await self._request(uri, mode, p1, timeout)
        return await self._request(uri, mode, p1, timeout)

    async def _request(self, uri: str, mode: str, p1: int, timeout: float) -> tuple[list[str], list[dict]]:
        params = {"command": "DataQuery", "uri": uri, "format": "json", "mode": mode, "p1": str(p1)}
        try:
            async with self._session.get(
                self._base_url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status != 200:
                    raise UnisConnectionError(f"{uri}: HTTP {resp.status}")
                body = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise UnisConnectionError(f"{uri}: {err or type(err).__name__}") from err
        except ValueError as err:  # LoggerNet answers errors as plain text
            raise UnisError(f"{uri}: response was not JSON") from err
        try:
            names = [f["name"] for f in body["head"]["fields"]]
            rows = body.get("data") or []
        except (KeyError, TypeError) as err:
            raise UnisError(f"{uri}: unexpected response shape") from err
        return names, rows

    async def latest(self, station: Station) -> Reading:
        """Most recent record of a station."""
        names, rows = await self._query(station.uri, "most-recent", 1, timeout=LATEST_TIMEOUT_S)
        if not rows:
            raise UnisError(f"{station.uri}: no records")
        row = rows[-1]
        try:
            values = dict(zip(names, row["vals"]))
            time = _to_utc(station, row["time"])
        except (KeyError, TypeError, ValueError) as err:
            raise UnisError(f"{station.uri}: unexpected record") from err
        return Reading(time=time, values={key: to_number(values.get(name)) for key, name in station.fields.items()})

    async def extremes(self, station: Station, hours: int = 24, now: datetime | None = None) -> Extremes:
        """Highs and lows over the last ``hours``, using the logger's own Max/Min fields where present."""
        now = now or datetime.now(timezone.utc)
        names, rows = await self._query(station.uri, "backfill", hours * 3600, timeout=HISTORY_TIMEOUT_S)
        index = {name: i for i, name in enumerate(names)}
        start = now - timedelta(hours=hours)
        found: dict[str, float] = {}

        def keep(key: str, value: float | None, pick) -> None:
            if value is not None:
                found[key] = value if key not in found else pick(found[key], value)

        for row in rows:
            try:
                if _to_utc(station, row["time"]) < start:
                    continue
                vals = row["vals"]
            except (KeyError, TypeError, ValueError):
                continue

            def get(key: str) -> float | None:
                i = index.get(station.fields.get(key, ""))
                return to_number(vals[i]) if i is not None and i < len(vals) else None

            temp, wind, gust = get("air_temp_c"), get("wind_speed_ms"), get("wind_gust_ms")
            t_hi, t_lo = get("air_temp_max_c"), get("air_temp_min_c")
            keep("temp_max", t_hi if t_hi is not None else temp, max)
            keep("temp_min", t_lo if t_lo is not None else temp, min)
            keep("wind_max", wind, max)
            keep("wind_min", wind, min)
            keep("gust_max", gust, max)
            keep("gust_min", gust, min)
        return Extremes(hours=hours, **found)
