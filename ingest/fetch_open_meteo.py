"""
fetch_open_meteo.py
===================
The "E" (Extract) part of ELT: talk to the Open-Meteo HTTP API and return the
raw JSON. This is the only file that touches the network for fetching, so all
the messy "what if the request fails" logic lives here.

We import `requests` lazily (inside the function) so that the pure transform
tests can import the rest of the package without needing requests installed.
"""

from datetime import datetime, timezone

from .config import HOURLY_VARIABLES, OPEN_METEO_URL, FORECAST_DAYS, Location
from .transform import parse_hourly


def utc_now_naive() -> datetime:
    """Current UTC time as a naive datetime (no tzinfo).

    Iceberg's plain TimestampType stores no timezone, so we standardise on
    'naive but always UTC'. Picking one convention and sticking to it avoids a
    whole category of timezone bugs.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fetch_location(location: Location, ingested_at: datetime) -> list[dict]:
    """Fetch + parse hourly weather for a single location.

    Returns a list of row dicts (see transform.parse_hourly).
    """
    import requests  # lazy import (see module docstring)

    params = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "UTC",          # so observed_at is unambiguous UTC
        "forecast_days": FORECAST_DAYS,
    }

    response = requests.get(OPEN_METEO_URL, params=params, timeout=30)
    response.raise_for_status()      # turn HTTP 4xx/5xx into a clear exception
    payload = response.json()

    return parse_hourly(payload, location_id=location.id, ingested_at=ingested_at)
