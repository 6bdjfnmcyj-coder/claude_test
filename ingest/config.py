"""
config.py
=========
All the "knobs" for the project live here in ONE place. Beginners: whenever you
wonder "where do I change X?", look here first.

We read most settings from environment variables (with sensible defaults) so the
SAME code works on your laptop and later on AWS, just by changing env vars.
That separation of *code* vs *config* is a core data-engineering habit.
"""

import os
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# 1. The locations we track.
#    Each one becomes rows in our weather table. The `id` is a short, stable
#    machine name we control (never change it once data exists, or history
#    splits). lat/lon come from the cities you picked.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Location:
    id: str          # stable machine key, e.g. "boston"
    city: str        # human label
    country: str
    latitude: float
    longitude: float


LOCATIONS = [
    Location("boston",    "Boston",    "US", 42.3601, -71.0589),
    Location("chennai",   "Chennai",   "IN", 13.0827,  80.2707),
    Location("bangalore", "Bangalore", "IN", 12.9716,  77.5946),
    Location("new_delhi", "New Delhi", "IN", 28.6139,  77.2090),
]


# ---------------------------------------------------------------------------
# 2. Which Open-Meteo hourly variables to pull.
#    Full list: https://open-meteo.com/en/docs
#    If you add one here, also add it to the table schema in load_iceberg.py.
# ---------------------------------------------------------------------------
HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
    "weather_code",
]

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# How many days of hourly forecast to request each run. 1 = today's 24 hours.
# We keep it small; each hourly run re-pulls and revises these values, which is
# exactly what our dbt snapshot will capture later.
FORECAST_DAYS = int(os.getenv("FORECAST_DAYS", "1"))


# ---------------------------------------------------------------------------
# 3. Iceberg / catalog connection settings.
#    Locally these point at the Docker stack (MinIO + iceberg-rest catalog).
#    On AWS you'd point them at S3 + Glue instead — same code.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CatalogConfig:
    rest_uri: str
    s3_endpoint: str
    s3_access_key: str
    s3_secret_key: str
    namespace: str          # like a schema/database, e.g. "raw"
    table_name: str         # e.g. "weather_hourly"

    @property
    def table_identifier(self) -> str:
        return f"{self.namespace}.{self.table_name}"


def load_catalog_config() -> CatalogConfig:
    return CatalogConfig(
        rest_uri=os.getenv("ICEBERG_REST_URI", "http://localhost:8181"),
        s3_endpoint=os.getenv("S3_ENDPOINT", "http://localhost:9000"),
        s3_access_key=os.getenv("AWS_ACCESS_KEY_ID", "admin"),
        s3_secret_key=os.getenv("AWS_SECRET_ACCESS_KEY", "password"),
        namespace=os.getenv("RAW_NAMESPACE", "raw"),
        table_name=os.getenv("RAW_TABLE", "weather_hourly"),
    )
