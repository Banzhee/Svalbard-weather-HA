"""Constants and the station catalogue for Isfjorden Weather."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

DOMAIN = "isfjorden_weather"
NAME = "Isfjorden Weather"
ATTRIBUTION = "Data from UNIS weather stations and IWIN (not quality controlled)"
CONFIGURATION_URL = "https://www.unis.no/facilities/weather-stations/"

# The "Wind overview" web publisher resolves both LoggerNet stations (Server:...) and IWIN loggers.
BASE_URL = "https://observations.unis.no/live/vindoversikt/"
USER_AGENT = "HomeAssistant-isfjorden_weather/0.1"

CONF_STATIONS = "stations"

UPDATE_INTERVAL = timedelta(minutes=5)

# A healthy UNIS server answers in well under a second; when its web service hangs it accepts the
# connection and never replies, so keep the waits short.
LATEST_TIMEOUT_S = 10
HISTORY_TIMEOUT_S = 25
HISTORY_PARALLEL = 4  # 24 h history queries are heavier; keep them gentle on the server
EXTREMES_INTERVAL = timedelta(minutes=30)
EXTREMES_HOURS = 24

# Readings older than this many record intervals (and at least STALE_MIN_MINUTES) are treated as stale.
STALE_INTERVALS = 3
STALE_MIN_MINUTES = 60


@dataclass(frozen=True)
class Station:
    """One station: where its data lives and what its fields mean."""

    id: str
    name: str
    uri: str
    interval_min: int
    model: str
    lat: float
    lon: float
    elev_m: int | None = None
    utc_offset_h: int = 0  # logger clock offset from UTC
    fields: dict[str, str] = field(default_factory=dict, hash=False, compare=False)


IWIN_FIELDS = {
    "air_temp_c": "temperature_Avg",
    "rel_humidity_pct": "relative_humidity_Avg",
    "wind_speed_ms": "wind_speed_Avg",
    "wind_gust_ms": "wind_speed_Max",
    "wind_dir_deg": "wind_direction_Avg",
    "pressure_hpa": "air_pressure_Avg",
}

# Positions: IWIN lighthouses from Frank et al. (2023), ESSD 15:4219, Table 1 (elevation = sensor
# height); Adventdalen and Janssonhaugen from their UNIS station pages; the rest approximate.
STATIONS: tuple[Station, ...] = (
    Station(
        id="adventdalen", name="Adventdalen", uri="Server:Adventdalen_New.Time", interval_min=60,
        model="UNIS weather station", lat=78.20278, lon=15.82806, elev_m=15,
        # Wind uses sensor 2: vane 1 read a constant 0.001 deg in December 2026.
        fields={"air_temp_c": "LT1_gr_C_Avg", "air_temp_max_c": "LT1_gr_C_Max", "air_temp_min_c": "LT1_gr_C_Min",
                "rel_humidity_pct": "LF1_prst_Avg", "wind_speed_ms": "VH2_mps_mid", "wind_gust_ms": "VH2_sek_Max",
                "wind_dir_deg": "VR2_gr_framh", "pressure_hpa": "AT_mbar"},
    ),
    Station(
        id="janssonhaugen", name="Janssonhaugen", uri="Server:Jansonhaugen.Res_data", interval_min=60,
        model="UNIS weather station", lat=78.17913, lon=16.46747, elev_m=251,
        # 1 m air temperature; the 3 m sensor is stuck at -5.99.
        fields={"air_temp_c": "LT1m_minutt_Avg", "air_temp_max_c": "LT1m_minutt_Max",
                "air_temp_min_c": "LT1m_minutt_Min", "rel_humidity_pct": "LF_minutt_Avg",
                "wind_speed_ms": "VH_mps_mid", "wind_gust_ms": "VH_mps_Max", "wind_dir_deg": "VR_gr_framh",
                "pressure_hpa": "AT_mbar"},
    ),
    Station(
        id="breinosa", name="Breinosa", uri="Breinosa_KHO:Table1", interval_min=5,
        model="UNIS weather station (KHO)", lat=78.1483, lon=16.0388, elev_m=520,
        fields={"air_temp_c": "AirTC_Avg", "air_temp_max_c": "AirTC_Max", "air_temp_min_c": "AirTC_Min",
                "rel_humidity_pct": "RH_Avg", "wind_speed_ms": "WS_ms_Avg", "wind_gust_ms": "WS_ms_Max",
                "wind_dir_deg": "WindDir", "pressure_hpa": "BP_mBar"},
    ),
    Station(
        id="bohemanneset", name="Bohemanneset", uri="Bohemannes:Table_minute", interval_min=1,
        model="IWIN lighthouse station", lat=78.38166, lon=14.753, elev_m=12, fields=IWIN_FIELDS,
    ),
    Station(
        id="daumannsodden", name="Daumannsodden", uri="Daumannsodden:Table_minute", interval_min=1,
        model="IWIN lighthouse station", lat=78.21056, lon=12.98685, elev_m=39, fields=IWIN_FIELDS,
    ),
    Station(
        id="gasoyane", name="Gåsøyane", uri="Gaseoy:Table_minute", interval_min=1,
        model="IWIN lighthouse station", lat=78.45792, lon=16.20082, elev_m=19, fields=IWIN_FIELDS,
    ),
    Station(
        id="kapp_thordsen", name="Kapp Thordsen", uri="KappThorsen:Table_minute", interval_min=1,
        model="IWIN lighthouse station", lat=78.45632, lon=15.46768, fields=IWIN_FIELDS,
    ),
    Station(
        id="isfjord_radio", name="Isfjord Radio", uri="Isfjord:Measurements_3", interval_min=1,
        model="Weather station", lat=78.0625, lon=13.6192,
        utc_offset_h=1,  # logger clock runs about 1 h ahead of UTC (unverified across DST)
        fields={"air_temp_c": "AirT_C", "rel_humidity_pct": "RH", "wind_speed_ms": "WS_ms",
                "wind_dir_deg": "WindDir", "pressure_hpa": "BP_mbar"},
    ),
)

STATIONS_BY_ID: dict[str, Station] = {s.id: s for s in STATIONS}
