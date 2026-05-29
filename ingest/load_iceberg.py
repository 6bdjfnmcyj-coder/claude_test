"""
load_iceberg.py
===============
The "L" (Load) part of ELT: take our list of row dicts and write them into an
Apache Iceberg table.

Key ideas for beginners:

  * An Iceberg "table" is really a folder of Parquet data files in object
    storage (MinIO locally, S3 on AWS) PLUS metadata files that track which
    data files belong to which *snapshot* (version) of the table.
  * A "catalog" is the service that remembers where each table's current
    metadata lives. We use the lightweight REST catalog (the `iceberg-rest`
    container). On AWS you'd swap in the Glue catalog — same PyIceberg code.
  * We define the schema EXPLICITLY (types and column ids) instead of letting
    it be guessed. Explicit schemas = no surprises, and they document intent.
  * We partition by day(observed_at). Partitioning physically groups rows by
    day so queries like "give me 2026-05-29" can skip other days' files.
"""

import pyarrow as pa
from pyiceberg.catalog import load_catalog
from pyiceberg.catalog import Catalog
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.table import Table
from pyiceberg.transforms import DayTransform
from pyiceberg.types import (
    DoubleType,
    IntegerType,
    NestedField,
    StringType,
    TimestampType,
)

from .config import CatalogConfig


# ---------------------------------------------------------------------------
# The Iceberg schema. Each field has a UNIQUE id (1,2,3...). Iceberg uses these
# ids (not names) to track columns across renames — that's how it supports safe
# schema evolution. Keep ids stable forever.
# ---------------------------------------------------------------------------
RAW_SCHEMA = Schema(
    NestedField(1, "location_id", StringType(), required=False),
    NestedField(2, "latitude", DoubleType(), required=False),
    NestedField(3, "longitude", DoubleType(), required=False),
    NestedField(4, "observed_at", TimestampType(), required=False),
    NestedField(5, "temperature_2m", DoubleType(), required=False),
    NestedField(6, "relative_humidity_2m", IntegerType(), required=False),
    NestedField(7, "precipitation", DoubleType(), required=False),
    NestedField(8, "wind_speed_10m", DoubleType(), required=False),
    NestedField(9, "weather_code", IntegerType(), required=False),
    NestedField(10, "ingested_at", TimestampType(), required=False),
    NestedField(11, "source", StringType(), required=False),
)

# Partition the table by the DAY of observed_at. field_id 1000+ is the
# convention for partition fields. source_id=4 points at "observed_at" above.
RAW_PARTITION_SPEC = PartitionSpec(
    PartitionField(source_id=4, field_id=1000, transform=DayTransform(), name="observed_at_day")
)

# The matching PyArrow schema. PyIceberg matches columns by NAME, but the types
# must line up: IntegerType <-> int32, DoubleType <-> float64,
# TimestampType <-> timestamp('us') with NO timezone.
ARROW_SCHEMA = pa.schema(
    [
        ("location_id", pa.string()),
        ("latitude", pa.float64()),
        ("longitude", pa.float64()),
        ("observed_at", pa.timestamp("us")),
        ("temperature_2m", pa.float64()),
        ("relative_humidity_2m", pa.int32()),
        ("precipitation", pa.float64()),
        ("wind_speed_10m", pa.float64()),
        ("weather_code", pa.int32()),
        ("ingested_at", pa.timestamp("us")),
        ("source", pa.string()),
    ]
)


def get_catalog(cfg: CatalogConfig) -> Catalog:
    """Connect to the Iceberg REST catalog.

    The warehouse location (s3://warehouse/) is configured on the catalog
    SERVER, so the client only needs the URI plus S3 credentials to read/write
    the underlying data files.
    """
    return load_catalog(
        "rest",
        **{
            "type": "rest",
            "uri": cfg.rest_uri,
            "s3.endpoint": cfg.s3_endpoint,
            "s3.access-key-id": cfg.s3_access_key,
            "s3.secret-access-key": cfg.s3_secret_key,
            "s3.path-style-access": "true",  # required for MinIO
        },
    )


def ensure_table(catalog: Catalog, cfg: CatalogConfig) -> Table:
    """Create the namespace + table if they don't exist yet, then return it.

    This is idempotent: running ingestion repeatedly never recreates or wipes
    the table, it just appends new data.
    """
    catalog.create_namespace_if_not_exists(cfg.namespace)

    if catalog.table_exists(cfg.table_identifier):
        return catalog.load_table(cfg.table_identifier)

    return catalog.create_table(
        identifier=cfg.table_identifier,
        schema=RAW_SCHEMA,
        partition_spec=RAW_PARTITION_SPEC,
    )


def rows_to_arrow(rows: list[dict]) -> pa.Table:
    """Turn our list of dicts into a PyArrow Table with the exact schema."""
    return pa.Table.from_pylist(rows, schema=ARROW_SCHEMA)


def append_rows(table: Table, rows: list[dict]) -> int:
    """Append rows to the Iceberg table. Returns how many rows were written.

    `table.append(...)` creates a NEW Iceberg snapshot containing the new data
    files while leaving older snapshots intact. That immutable, append-only
    history is what lets us do time travel later (SELECT ... FOR VERSION AS OF).
    """
    if not rows:
        return 0
    arrow_table = rows_to_arrow(rows)
    table.append(arrow_table)
    return len(rows)
