"""
test_transform.py
==================
A tiny, dependency-free test for the pure parsing logic. Run it with:

    python -m pytest tests/         # if you have pytest
    python tests/test_transform.py  # plain python, no pytest needed

It uses a saved sample response (tests/sample_response.json) so it needs NO
network and NO database. This is the fast feedback loop you want while learning:
change transform.py, run this, see green in under a second.
"""

import json
import os
import sys
from datetime import datetime

# Make the project root importable when run as a plain script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingest.transform import parse_hourly  # noqa: E402

SAMPLE_PATH = os.path.join(os.path.dirname(__file__), "sample_response.json")
FIXED_INGEST_TIME = datetime(2026, 5, 29, 12, 0, 0)


def load_sample() -> dict:
    with open(SAMPLE_PATH) as f:
        return json.load(f)


def test_row_count_matches_hours():
    rows = parse_hourly(load_sample(), "boston", FIXED_INGEST_TIME)
    assert len(rows) == 3


def test_metadata_attached():
    rows = parse_hourly(load_sample(), "boston", FIXED_INGEST_TIME)
    assert rows[0]["location_id"] == "boston"
    assert rows[0]["source"] == "open-meteo"
    assert rows[0]["ingested_at"] == FIXED_INGEST_TIME
    assert rows[0]["latitude"] == 42.36


def test_timestamp_parsing():
    rows = parse_hourly(load_sample(), "boston", FIXED_INGEST_TIME)
    assert rows[0]["observed_at"] == datetime(2026, 5, 29, 0, 0)
    assert rows[1]["observed_at"] == datetime(2026, 5, 29, 1, 0)


def test_values_and_nulls():
    rows = parse_hourly(load_sample(), "boston", FIXED_INGEST_TIME)
    assert rows[0]["temperature_2m"] == 14.3
    assert rows[0]["relative_humidity_2m"] == 82      # coerced to int
    assert rows[0]["weather_code"] == 3
    # The third hour has a null temperature; it must survive as None.
    assert rows[2]["temperature_2m"] is None


def _run_all():
    """Minimal runner so `python tests/test_transform.py` works without pytest."""
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"PASS  {t.__name__}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL  {t.__name__}: {e}")
    print(f"\n{len(tests) - failures}/{len(tests)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_all())
