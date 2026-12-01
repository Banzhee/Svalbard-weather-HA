"""Sensors for Isfjorden Weather."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import DEGREE, PERCENTAGE, EntityCategory, UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import BEAUFORT_NAMES, COMPASS_POINTS, beaufort, cardinal, feels_like
from .const import ATTRIBUTION, CONFIGURATION_URL, DOMAIN, Station
from .coordinator import IsfjordenCoordinator, StationData

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import IsfjordenConfigEntry

# Wind direction got its own device class (with an angle state class) in newer Home Assistant releases.
WIND_DIRECTION_CLASS = getattr(SensorDeviceClass, "WIND_DIRECTION", None)
ANGLE_STATE_CLASS = getattr(SensorStateClass, "MEASUREMENT_ANGLE", SensorStateClass.MEASUREMENT)

CURRENT = "current"  # latest reading; unavailable when the station goes quiet
DAILY = "daily"  # 24 h highs and lows
DIAGNOSTIC = "diagnostic"


@dataclass(frozen=True, kw_only=True)
class IsfjordenSensorDescription(SensorEntityDescription):
    """Describes one sensor and where its value comes from."""

    value_fn: Callable[[StationData], Any]
    supported_fn: Callable[[Station], bool] = lambda station: True
    attrs_fn: Callable[[StationData], dict[str, Any] | None] | None = None
    kind: str = CURRENT


def _cur(key: str) -> Callable[[StationData], Any]:
    return lambda d: d.reading.values.get(key) if d.reading else None


def _has(*keys: str) -> Callable[[Station], bool]:
    return lambda station: all(k in station.fields for k in keys)


def _ext(attr: str) -> Callable[[StationData], Any]:
    return lambda d: getattr(d.extremes, attr) if d.extremes else None


def _force(d: StationData) -> int | None:
    return beaufort(d.reading.values.get("wind_speed_ms")) if d.reading else None


def _force_attrs(d: StationData) -> dict[str, Any] | None:
    force = _force(d)
    return {"description": BEAUFORT_NAMES[force]} if force is not None else None


def _feels_like(d: StationData) -> float | None:
    if not d.reading:
        return None
    return feels_like(d.reading.values.get("air_temp_c"), d.reading.values.get("wind_speed_ms"))


def _cardinal(d: StationData) -> str | None:
    return cardinal(d.reading.values.get("wind_dir_deg")) if d.reading else None


# Home Assistant's metric system would show wind in km/h; m/s is the norm in Norway. Users can still
# pick km/h or knots per entity.
WIND = dict(device_class=SensorDeviceClass.WIND_SPEED, native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
            suggested_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND, suggested_display_precision=1)
TEMP = dict(device_class=SensorDeviceClass.TEMPERATURE, native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            suggested_display_precision=1)

SENSORS: tuple[IsfjordenSensorDescription, ...] = (
    IsfjordenSensorDescription(key="wind_speed", name="Wind speed", state_class=SensorStateClass.MEASUREMENT,
                               value_fn=_cur("wind_speed_ms"), supported_fn=_has("wind_speed_ms"), **WIND),
    IsfjordenSensorDescription(key="wind_gust", name="Wind gust", state_class=SensorStateClass.MEASUREMENT,
                               value_fn=_cur("wind_gust_ms"), supported_fn=_has("wind_gust_ms"), **WIND),
    IsfjordenSensorDescription(key="wind_direction", name="Wind direction", device_class=WIND_DIRECTION_CLASS,
                               state_class=ANGLE_STATE_CLASS, native_unit_of_measurement=DEGREE,
                               suggested_display_precision=0, icon="mdi:compass-outline",
                               value_fn=_cur("wind_dir_deg"), supported_fn=_has("wind_dir_deg")),
    IsfjordenSensorDescription(key="wind_direction_compass", name="Wind from", device_class=SensorDeviceClass.ENUM,
                               options=list(COMPASS_POINTS), icon="mdi:weather-windy",
                               value_fn=_cardinal, supported_fn=_has("wind_dir_deg")),
    IsfjordenSensorDescription(key="beaufort", name="Beaufort force", state_class=SensorStateClass.MEASUREMENT,
                               icon="mdi:windsock", value_fn=_force, attrs_fn=_force_attrs,
                               supported_fn=_has("wind_speed_ms")),
    IsfjordenSensorDescription(key="temperature", name="Temperature", state_class=SensorStateClass.MEASUREMENT,
                               value_fn=_cur("air_temp_c"), supported_fn=_has("air_temp_c"), **TEMP),
    IsfjordenSensorDescription(key="feels_like", name="Feels like", state_class=SensorStateClass.MEASUREMENT,
                               value_fn=_feels_like, supported_fn=_has("air_temp_c", "wind_speed_ms"), **TEMP),
    IsfjordenSensorDescription(key="humidity", name="Humidity", device_class=SensorDeviceClass.HUMIDITY,
                               state_class=SensorStateClass.MEASUREMENT, native_unit_of_measurement=PERCENTAGE,
                               suggested_display_precision=0,
                               value_fn=_cur("rel_humidity_pct"), supported_fn=_has("rel_humidity_pct")),
    IsfjordenSensorDescription(key="pressure", name="Pressure", device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
                               state_class=SensorStateClass.MEASUREMENT, native_unit_of_measurement=UnitOfPressure.HPA,
                               suggested_display_precision=0,
                               value_fn=_cur("pressure_hpa"), supported_fn=_has("pressure_hpa")),
    # Highs and lows over the last 24 hours (no state class: they are already summaries).
    IsfjordenSensorDescription(key="temperature_high_24h", name="Temperature high 24 h", kind=DAILY,
                               icon="mdi:thermometer-chevron-up",
                               value_fn=_ext("temp_max"), supported_fn=_has("air_temp_c"), **TEMP),
    IsfjordenSensorDescription(key="temperature_low_24h", name="Temperature low 24 h", kind=DAILY,
                               icon="mdi:thermometer-chevron-down",
                               value_fn=_ext("temp_min"), supported_fn=_has("air_temp_c"), **TEMP),
    IsfjordenSensorDescription(key="wind_speed_high_24h", name="Wind speed high 24 h", kind=DAILY,
                               value_fn=_ext("wind_max"), supported_fn=_has("wind_speed_ms"), **WIND),
    IsfjordenSensorDescription(key="wind_speed_low_24h", name="Wind speed low 24 h", kind=DAILY,
                               value_fn=_ext("wind_min"), supported_fn=_has("wind_speed_ms"), **WIND),
    IsfjordenSensorDescription(key="wind_gust_high_24h", name="Wind gust high 24 h", kind=DAILY,
                               value_fn=_ext("gust_max"), supported_fn=_has("wind_gust_ms"), **WIND),
    IsfjordenSensorDescription(key="wind_gust_low_24h", name="Wind gust low 24 h", kind=DAILY,
                               value_fn=_ext("gust_min"), supported_fn=_has("wind_gust_ms"), **WIND),
    IsfjordenSensorDescription(key="last_reading", name="Last reading", kind=DIAGNOSTIC,
                               device_class=SensorDeviceClass.TIMESTAMP, entity_category=EntityCategory.DIAGNOSTIC,
                               value_fn=lambda d: d.reading.time if d.reading else None),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: IsfjordenConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Create sensors for every selected station."""
    coordinator = entry.runtime_data
    async_add_entities(
        IsfjordenSensor(coordinator, station, description)
        for station in coordinator.stations
        for description in SENSORS
        if description.supported_fn(station)
    )


class IsfjordenSensor(CoordinatorEntity[IsfjordenCoordinator], SensorEntity):
    """One measurement from one station."""

    entity_description: IsfjordenSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: IsfjordenCoordinator, station: Station,
                 description: IsfjordenSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._station = station
        self._attr_unique_id = f"{station.id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, station.id)},
            name=station.name,
            manufacturer="UNIS",
            model=station.model,
            configuration_url=CONFIGURATION_URL,
        )

    @property
    def _data(self) -> StationData | None:
        return (self.coordinator.data or {}).get(self._station.id)

    @property
    def available(self) -> bool:
        data = self._data
        if not super().available or data is None:
            return False
        kind = self.entity_description.kind
        if kind == DAILY:
            return data.extremes is not None
        if kind == DIAGNOSTIC:
            return data.reading is not None
        # Don't present an old reading as the current weather.
        return not data.is_stale(self._station, dt_util.utcnow())

    @property
    def native_value(self) -> Any:
        data = self._data
        return self.entity_description.value_fn(data) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self._data
        if not data or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(data)
