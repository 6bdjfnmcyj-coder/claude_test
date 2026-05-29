"""
main.py
=======
The orchestrator that wires Extract -> Load together. Run it with:

    python -m ingest.main

What it does, step by step:
  1. Read config (locations, catalog connection).
  2. Connect to the Iceberg catalog and make sure the raw table exists.
  3. For each location: fetch hourly weather and parse it into rows.
  4. Append all rows in ONE Iceberg snapshot (one fetch run = one snapshot).
  5. Print a small summary so you can see what happened.
"""

import sys

from .config import LOCATIONS, load_catalog_config
from .fetch_open_meteo import fetch_location, utc_now_naive
from .load_iceberg import append_rows, ensure_table, get_catalog


def run() -> int:
    cfg = load_catalog_config()
    ingested_at = utc_now_naive()

    print(f"[ingest] run starting at {ingested_at} UTC")
    print(f"[ingest] target table: {cfg.table_identifier} via {cfg.rest_uri}")

    catalog = get_catalog(cfg)
    table = ensure_table(catalog, cfg)

    all_rows: list[dict] = []
    for location in LOCATIONS:
        try:
            rows = fetch_location(location, ingested_at)
            all_rows.extend(rows)
            print(f"[ingest]   {location.city:<12} -> {len(rows):>3} hourly rows")
        except Exception as exc:  # noqa: BLE001 - we want to keep going
            # If one city fails (e.g. transient API error) we still load the
            # others. Failing the whole run for one bad city would be brittle.
            print(f"[ingest]   {location.city:<12} -> FAILED: {exc}", file=sys.stderr)

    written = append_rows(table, all_rows)
    print(f"[ingest] appended {written} rows in one snapshot. Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
