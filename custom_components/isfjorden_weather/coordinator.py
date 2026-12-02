"""Polling coordinator for Isfjorden Weather."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import Extremes, Reading, UnisClient, UnisError
from .const import DOMAIN, EXTREMES_HOURS, EXTREMES_INTERVAL, STALE_INTERVALS, STALE_MIN_MINUTES, UPDATE_INTERVAL, Station

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class StationData:
    """What we know about one station after a refresh."""

    reading: Reading | None
    extremes: Extremes | None
    error: str | None = None

    def is_stale(self, station: Station, now: datetime) -> bool:
        if self.reading is None:
            return True
        limit = max(STALE_INTERVALS * station.interval_min, STALE_MIN_MINUTES) * 60
        return (now - self.reading.time).total_seconds() > limit


class IsfjordenCoordinator(DataUpdateCoordinator[dict[str, StationData]]):
    """Fetches the latest record of every selected station; highs and lows less often."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: UnisClient, stations: list[Station]) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.stations = stations
        self._extremes: dict[str, Extremes] = {}
        self._extremes_at: dict[str, datetime] = {}

    async def _latest(self, station: Station) -> tuple[str, Reading | None, str | None]:
        try:
            return station.id, await self.client.latest(station), None
        except UnisError as err:
            _LOGGER.debug("Latest reading for %s failed: %s", station.name, err)
            return station.id, None, str(err)

    async def _extremes_for(self, station: Station, now: datetime) -> tuple[str, Extremes | None]:
        try:
            return station.id, await self.client.extremes(station, EXTREMES_HOURS, now)
        except UnisError as err:
            _LOGGER.debug("24 h history for %s failed: %s", station.name, err)
            return station.id, None

    async def _async_update_data(self) -> dict[str, StationData]:
        now = dt_util.utcnow()
        latest = await asyncio.gather(*(self._latest(s) for s in self.stations))
        if all(reading is None for _, reading, _ in latest):
            raise UpdateFailed(f"No station answered: {latest[0][2] if latest else 'no stations selected'}")

        # 24 h history only for stations that just answered, and only when theirs is due, so a
        # silent station never costs a second wait. A failed fetch keeps the last good set and is
        # retried on the next refresh.
        answered = {station_id for station_id, reading, _ in latest if reading is not None}
        due = [s for s in self.stations if s.id in answered
               and (s.id not in self._extremes_at or now - self._extremes_at[s.id] >= EXTREMES_INTERVAL)]
        for station_id, extremes in await asyncio.gather(*(self._extremes_for(s, now) for s in due)):
            if extremes is not None:
                self._extremes[station_id] = extremes
                self._extremes_at[station_id] = now

        return {
            station_id: StationData(reading=reading, extremes=self._extremes.get(station_id), error=error)
            for station_id, reading, error in latest
        }
