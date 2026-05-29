"""
transform.py
============
PURE data-shaping logic. No network, no database, no heavy libraries — only the
Python standard library. That is deliberate:

  * "Pure" functions (same input -> same output, no side effects) are the
    easiest code in the world to TEST and to REASON about.
  * Because there's no network here, you can run the unit test for this file
    (tests/test_transform.py) instantly, offline, with no setup.

The Open-Meteo hourly response is "columnar": instead of a list of rows, it
gives you parallel arrays under "hourly":

    {
      "latitude": 42.36, "longitude": -71.06,
      "hourly": {
        "time":           ["2026-05-29T00:00", "2026-05-29T01:00", ...],
        "temperature_2m": [14.3, 13.9, ...],
        ...
      }
    }

Our job: turn those parallel arrays into a list of flat "row" dicts, one per
hour, and attach our own metadata (which location, when we fetched it).
"""

from datetime import datetime
from typing import Any


def _value_at(hourly: dict, key: str, i: int):
    """Safely read element i of the array `key`, returning None if missing."""
    arr = hourly.get(key)
    if arr is None or i >= len(arr):
        return None
    return arr[i]


def _to_int(value: Any):
    """relative_humidity and weather_code are whole numbers; coerce safely."""
    if value is None:
        return None
    return int(value)


def parse_hourly(payload: dict, location_id: str, ingested_at: datetime) -> list[dict]:
    """Convert one Open-Meteo response into a list of row dicts.

    Args:
        payload:     the parsed JSON from Open-Meteo for ONE location.
        location_id: our stable id for the location (e.g. "boston").
        ingested_at: a naive UTC timestamp marking when we pulled the data.
                     Passing it in (instead of calling now() inside) keeps this
                     function pure and testable.

    Returns:
        list of dicts, each shaped like the columns of our raw table.
    """
    hourly = payload["hourly"]
    times = hourly["time"]
    latitude = payload.get("latitude")
    longitude = payload.get("longitude")

    rows: list[dict] = []
    for i in range(len(times)):
        rows.append(
            {
                "location_id": location_id,
                "latitude": latitude,
                "longitude": longitude,
                # Open-Meteo times look like "2026-05-29T00:00". With
                # timezone=UTC requested, these are UTC. fromisoformat gives a
                # naive datetime, which is what Iceberg's TimestampType wants.
                "observed_at": datetime.fromisoformat(times[i]),
                "temperature_2m": _value_at(hourly, "temperature_2m", i),
                "relative_humidity_2m": _to_int(_value_at(hourly, "relative_humidity_2m", i)),
                "precipitation": _value_at(hourly, "precipitation", i),
                "wind_speed_10m": _value_at(hourly, "wind_speed_10m", i),
                "weather_code": _to_int(_value_at(hourly, "weather_code", i)),
                "ingested_at": ingested_at,
                "source": "open-meteo",
            }
        )
    return rows
