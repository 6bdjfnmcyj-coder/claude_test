# Concepts, explained slowly

This file goes one level deeper than the README. Read it when you want the
*why* behind a piece, not just the *how*. It's written to build intuition — skip
around freely.

---

## 1. Why not just save CSV files?

You could. But the moment you have many files, real questions appear:

- *Which* files make up "the current table"? (A late/failed write can leave junk.)
- How do I change a row without rewriting everything?
- How do I see what the data looked like yesterday?
- How do two tools (Python + a SQL engine) agree on the same table?

A **table format** like Apache Iceberg answers all of these. It keeps a small
set of metadata files that point to the data files, so the "table" is always a
precise, consistent set — never a half-written mess.

---

## 2. Anatomy of an Iceberg table

```
s3://warehouse/raw/weather_hourly/
├── data/                         # Parquet files (the actual rows)
│   └── observed_at_day=2026-05-29/...parquet
└── metadata/
    ├── v1.metadata.json          # table schema, partition spec, snapshot list
    ├── snap-<id>.avro            # one "manifest list" per snapshot
    └── <manifest>.avro           # lists which data files a snapshot includes
```

- **Data files**: Parquet, columnar, compressed.
- **Manifest / manifest list**: indexes that say "snapshot X consists of these
  data files, with these row counts and min/max stats."
- **Metadata json**: the table's identity — schema, partitioning, and the list
  of all snapshots.
- **Catalog** (our `iceberg-rest`): a tiny service that remembers the single
  pointer "the current metadata for `raw.weather_hourly` is *this* file." That
  pointer-swap is what makes a commit atomic.

When `table.append(...)` runs, Iceberg writes new data files + a new metadata
json, then atomically moves the catalog pointer. Readers either see the old
state or the new one — never a partial state.

---

## 3. Snapshots and time travel

Every write = a new **snapshot** (an immutable version). You saw them with:

```sql
SELECT snapshot_id, committed_at FROM iceberg.raw."weather_hourly$snapshots";
```

Because old snapshots stay around, you can query the past:

```sql
-- the table as of a specific snapshot id
SELECT * FROM iceberg.raw.weather_hourly FOR VERSION AS OF <snapshot_id>;

-- or as of a point in time
SELECT * FROM iceberg.raw.weather_hourly FOR TIMESTAMP AS OF TIMESTAMP '2026-05-29 12:00:00 UTC';
```

This is gold for debugging ("what did the data look like when that report ran?")
and is the engine behind dbt snapshots later.

---

## 4. Partitioning, intuitively

We partition by `day(observed_at)`. Physically, rows for each day land in their
own folder. When you query `WHERE observed_at >= DATE '2026-05-29'`, the engine
reads only that day's files and skips the rest — this is **partition pruning**.

Iceberg uses *hidden* partitioning: you query the normal `observed_at` column and
the engine figures out the pruning. You never manage partition folders or write
`WHERE observed_at_day = ...` by hand (a classic Hive-era footgun).

Rule of thumb: partition by something you frequently filter on, with not-too-many
and not-too-few values. Daily is sensible for hourly weather; partitioning by the
full hour would create too many tiny files.

---

## 5. The two timestamps (and why forecasts repeat)

- `observed_at` — the hour the weather is *about*.
- `ingested_at` — when we *pulled* it.

Open-Meteo returns forecasts. The forecast for "tomorrow 3pm" pulled this hour
may differ from the same forecast pulled next hour — models update. So our raw
table intentionally keeps **every version**: same `observed_at`, many
`ingested_at`. Downstream we get two different products from this:

- **Latest truth** (a dbt *incremental* model): for each `(location, observed_at)`
  keep the most recently ingested value.
- **Change history** (a dbt *snapshot* / SCD2): record how the forecast for a
  given hour evolved across pulls.

Same raw data, two lenses. Designing raw tables to keep history (append-only)
rather than overwrite is a deliberate, valuable choice.

---

## 6. Where dbt fits (preview of Phase 3+)

dbt is "SQL + software engineering." You write `SELECT` statements; dbt handles
turning them into tables/views, ordering them by dependency, testing them, and
documenting them. Planned layers:

```
raw.weather_hourly  (we built this, in Python)
        │   sources + freshness
        ▼
stg_weather_hourly   (view: clean/rename/type)
        ▼
fct_weather_hourly   (incremental: latest value per location+hour)
        │
snap_weather_forecast (snapshot: SCD2 history of forecast revisions)
```

- **incremental model**: instead of rebuilding from scratch each run, dbt only
  processes new rows and `MERGE`s them in — fast and cheap at scale.
- **snapshot**: dbt watches chosen columns and writes a new versioned row
  whenever they change, stamping `dbt_valid_from` / `dbt_valid_to`. Classic
  slowly-changing-dimension (SCD2) history.

We'll build these next, one at a time, with the same "explain every line" style.
