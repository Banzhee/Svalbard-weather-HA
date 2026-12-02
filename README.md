# Isfjorden Weather for Home Assistant

A Home Assistant integration for the live weather stations around Isfjorden and Longyearbyen
on Svalbard, run by [UNIS](https://www.unis.no/facilities/weather-stations/) and the IWIN
lighthouse network (Isfjorden Weather Information Network). It reads the stations' public
LoggerNet feed directly; no account or API key is needed.

Stations: Adventdalen, Janssonhaugen, Breinosa, Bohemanneset, Daumannsodden, Gåsøyane,
Kapp Thordsen and Isfjord Radio.

Tested with Home Assistant 2026.10; needs 2025.1 or newer.

## Install

**HACS**: in HACS choose *Custom repositories*, add
`https://github.com/Banzhee/Svalbard-weather-HA` with type *Integration*, then install
*Isfjorden Weather*.

**By hand**: copy `custom_components/isfjorden_weather` into your Home Assistant
`config/custom_components/` folder.

Restart Home Assistant, then go to **Settings → Devices & services → Add integration →
Isfjorden Weather** and pick the stations. Change them later with **Configure** on the
integration.

## What you get

One device per station, with these sensors (only those the station measures):

| Sensor | Notes |
|---|---|
| Wind speed, Wind gust | m/s by default; change to km/h or knots per entity |
| Wind direction, Wind from | degrees, and 16-point compass (N, NNE, …) |
| Beaufort force | 0–12, with the name (e.g. "Gale") as an attribute |
| Temperature, Feels like | feels like = wind chill below 10 °C, otherwise air temperature |
| Humidity, Pressure | % and hPa |
| Temperature / Wind speed / Wind gust high 24 h and low 24 h | from the raw readings |
| Last reading | diagnostic timestamp of the station's newest record |

Latest readings are fetched every 5 minutes for all stations at once (each request gives up
after 10 seconds), and 24-hour highs and lows every 30 minutes, at most four at a time and only
for stations that just answered. So if the UNIS server hangs, a refresh costs about 10 seconds
and the stations simply show as unavailable. When a station stops reporting (no new record for
an hour, or three hours for the hourly stations), its current-condition sensors become
unavailable instead of showing old values; *Last reading* stays visible.

Example dashboard card:

```yaml
type: entities
title: Daumannsodden
entities:
  - sensor.daumannsodden_wind_speed
  - sensor.daumannsodden_wind_gust
  - sensor.daumannsodden_wind_from
  - sensor.daumannsodden_beaufort_force
  - sensor.daumannsodden_temperature
  - sensor.daumannsodden_feels_like
  - sensor.daumannsodden_wind_gust_high_24_h
```

## Known station quirks (December 2026)

- Breinosa's temperature and humidity sensors report nothing; wind and pressure work.
- Isfjord Radio's logger clock is treated as UTC+1; not verified across daylight saving time.
- Adventdalen has several temperature and wind sensors at unconfirmed heights; the choice is
  noted in `const.py`.
- Some station positions are approximate (marked in `const.py`).

## Development

```bash
uv venv --python 3.14 .venv && VIRTUAL_ENV=.venv uv pip install pytest-homeassistant-custom-component
.venv/bin/python -m pytest
```

## Data terms

UNIS: data may only be used for non-commercial purposes, UNIS must be credited, and the data
are not quality controlled. Ask support@unis.no before any other use.

## License

The code is released under the [MIT License](LICENSE). The license covers the code only; the
weather data belongs to UNIS and IWIN and follows their terms above.
