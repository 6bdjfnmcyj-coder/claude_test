# 🌦️ Weather → Iceberg → dbt (a learning project)

A small, **beginner-friendly** data pipeline you can run on your laptop for free.
It teaches the real building blocks of modern data engineering by doing one
honest thing end to end:

> Every hour, pull weather data for **Boston, Chennai, Bangalore, and New Delhi**,
> store it in an **Apache Iceberg** table, and transform it with **dbt**.

You learn by building intuition one layer at a time. This README covers
**Phase 0 (setup)** and **Phase 1 (ingestion)** — the parts that are built and
runnable right now. Later phases (dbt models, snapshots, scheduling) are listed
at the bottom.

---

## 1. The big picture (read this first)

This is an **ELT** pipeline. The letters tell you the order of operations:

| Letter | Meaning | In this project |
|--------|---------|-----------------|
| **E** — Extract | Get raw data out of a source | Python calls the Open-Meteo API |
| **L** — Load | Put it in your storage, unchanged | Python writes a "raw" Iceberg table |
| **T** — Transform | Clean & reshape it *inside* storage | **dbt** (a later phase) |

The single most important idea: **Python does Extract + Load. dbt does
Transform.** dbt never calls the weather API — it only reshapes data that's
already landed. Keeping ingestion and transformation separate is what makes the
system understandable and debuggable.

```
                 ┌─────────────┐   E + L (Python)        T (dbt, later)
 Open-Meteo  ───▶│  ingest/    │ ─────────────▶  raw.weather_hourly ─────▶  staging ─▶ marts
   (HTTP API)    │  *.py       │                 (Iceberg table)            snapshot
                 └─────────────┘
```

### What each tool is (and its AWS equivalent)

To learn for free, we run local stand-ins for AWS services. The skills transfer
directly:

| Local (this repo) | What it is | AWS equivalent later |
|-------------------|-----------|----------------------|
| **MinIO** | S3-compatible file storage = the "lake" | Amazon **S3** |
| **iceberg-rest** | The Iceberg **catalog** (remembers tables) | AWS **Glue** Data Catalog |
| **Trino** | The SQL **engine** dbt talks to | Amazon **Athena** (Athena *is* managed Trino) |
| **Apache Iceberg** | The open **table format** on top of files | same (Iceberg on AWS) |

Because Athena is essentially managed Trino, the SQL and dbt models you write
locally port to AWS with almost no changes.

---

## 2. What is Apache Iceberg, in one minute?

A plain folder of Parquet files isn't a "table" — nothing tracks which files are
current, you can't safely update rows, and there's no history. **Iceberg** adds
a metadata layer on top of the files that gives you:

- **ACID transactions** — appends/updates are all-or-nothing.
- **Snapshots** — every write creates a new immutable version of the table, so
  you can **time travel** (`... FOR VERSION AS OF <snapshot>`).
- **Schema & partition evolution** — rename/add columns or change partitioning
  without rewriting all the data.
- **Hidden partitioning** — we partition by `day(observed_at)` and the engine
  uses it automatically to skip irrelevant files. Queries get faster, you don't
  manage partition folders by hand.

Our ingestion appends one snapshot per run. That growing, immutable history is
the foundation everything else builds on.

---

## 3. Prerequisites

- **uv** (Python package/venv manager) — install from
  https://docs.astral.sh/uv/getting-started/installation/ then `uv --version`
- **Docker Desktop** (for the MinIO + Trino + catalog stack) — `docker --version`
- **make** (optional; on Windows use Git Bash/WSL, or run the raw commands)

> You do **not** need to install Python yourself — `uv` downloads and manages the
> right Python (3.11+) for you, based on `pyproject.toml`.

---

## 4. Run it, step by step

### Step 1 — Install dependencies

```bash
uv sync                # creates .venv and installs everything from pyproject.toml
cp .env.example .env   # defaults already match the local stack
```

`uv sync` is reproducible: it writes a `uv.lock` so everyone gets identical
versions. You never activate the venv by hand — prefix commands with `uv run`
(the Makefile already does this for you).

### Step 2 — Sanity-check the parsing logic (no Docker needed)

```bash
make test          # or: uv run pytest tests/
```

This runs against a saved sample API response (`tests/sample_response.json`),
so it's instant and offline. It proves the "turn API JSON into table rows" logic
works before you touch any infrastructure.

### Step 3 — Start the local lake

```bash
make up            # or: docker compose up -d
```

This launches four things (watch them with `make ps`):
1. **minio** — object storage
2. **create-bucket** — a one-shot job that makes the `warehouse` bucket
3. **iceberg-rest** — the catalog
4. **trino** — the SQL engine

Handy UIs once it's up:
- MinIO console → http://localhost:9001 (login `admin` / `password`)
- Trino UI → http://localhost:8080

> First run pulls Docker images and can take a few minutes. Give Trino ~30s to
> become healthy before querying.

### Step 4 — Ingest weather data

```bash
make ingest        # or: uv run python -m ingest.main
```

You'll see something like:

```
[ingest] run starting at 2026-05-29 18:00:00 UTC
[ingest] target table: raw.weather_hourly via http://localhost:8181
[ingest]   Boston       ->  24 hourly rows
[ingest]   Chennai      ->  24 hourly rows
[ingest]   Bangalore    ->  24 hourly rows
[ingest]   New Delhi    ->  24 hourly rows
[ingest] appended 96 rows in one snapshot. Done.
```

Run it again and it **appends** another snapshot — it never wipes existing data.

### Step 5 — Query your table with SQL

```bash
make trino-cli     # opens an interactive Trino shell
```

```sql
-- How many rows, per location?
SELECT location_id, count(*) AS rows
FROM iceberg.raw.weather_hourly
GROUP BY location_id;

-- Latest temperature reading we've pulled for each city
SELECT location_id, observed_at, temperature_2m
FROM iceberg.raw.weather_hourly
ORDER BY ingested_at DESC, location_id
LIMIT 10;

-- Iceberg superpower: list every snapshot (version) of the table
SELECT snapshot_id, committed_at, summary
FROM iceberg.raw."weather_hourly$snapshots";
```

That last query shows Iceberg's history: one row per ingestion run. 🎉

### Step 6 — Stop when done

```bash
make down          # stop, keep data
make clean         # stop AND delete all data (start fresh)
```

---

## 5. How the code is organised

```
.
├── docker-compose.yml          # the local lake: MinIO + iceberg-rest + Trino
├── trino/catalog/iceberg.properties   # tells Trino about the "iceberg" catalog
├── Makefile                    # short commands (make up / ingest / test ...)
├── pyproject.toml              # Python deps, managed by uv
├── .env.example                # config defaults (copy to .env)
│
├── ingest/                     # the Extract + Load code
│   ├── config.py               #   locations, variables, connection settings
│   ├── transform.py            #   PURE logic: API JSON -> row dicts (tested)
│   ├── fetch_open_meteo.py     #   Extract: HTTP call to Open-Meteo
│   ├── load_iceberg.py         #   Load: schema + write into Iceberg
│   └── main.py                 #   orchestrator: wires E + L together
│
├── tests/
│   ├── test_transform.py       # fast offline test of the parsing logic
│   └── sample_response.json    # saved API response used by the test
│
└── .github/workflows/hourly.yml  # Phase 2: hourly cron (reference for now)
```

**Why `transform.py` is separate from `fetch_open_meteo.py`:** the parsing is a
*pure function* (no network, no database). Pure functions are trivial to test —
which is exactly why Step 2 can run offline in milliseconds. Get comfortable
with this split; it's a habit that pays off forever.

---

## 6. The table structure

`raw.weather_hourly` — append-only, partitioned by `day(observed_at)`:

| Column | Type | Meaning |
|--------|------|---------|
| `location_id` | string | our stable key (`boston`, `chennai`, …) |
| `latitude`, `longitude` | double | coordinates Open-Meteo used |
| `observed_at` | timestamp (UTC) | the hour this weather is **for** — the business grain |
| `temperature_2m` | double | °C at 2m |
| `relative_humidity_2m` | int | % |
| `precipitation` | double | mm |
| `wind_speed_10m` | double | km/h |
| `weather_code` | int | WMO weather code |
| `ingested_at` | timestamp (UTC) | when **we** fetched it — the load grain |
| `source` | string | always `open-meteo` |

Two timestamps, two different questions:
`observed_at` = "*which hour is this weather about?*"
`ingested_at` = "*when did we pull it?*"
Because forecasts get **revised** between runs, the same `observed_at` can appear
multiple times with different `ingested_at`. That's not a bug — it's the raw
material for the **dbt snapshot** in a later phase (tracking how a forecast
changed over time).

---

## 7. Troubleshooting

| Symptom | Likely cause / fix |
|---------|--------------------|
| `Connection refused` on ingest | Stack not up yet. `make up`, wait ~30s, retry. |
| Trino query errors right after `make up` | Trino still starting; `make logs` until healthy. |
| `NoSuchBucket` / S3 errors | The `create-bucket` job didn't finish. `make ps`; re-run `make up`. |
| Port already in use (9000/8080/8181) | Another process owns it. Stop it or edit the ports in `docker-compose.yml`. |
| Want a clean slate | `make clean` deletes all stored data. |

See `docs/CONCEPTS.md` for deeper explanations of each idea.

---

## 8. Roadmap — where we're going next

- [x] **Phase 0** — Local lake (MinIO + Trino + catalog), Makefile, env
- [x] **Phase 1** — Python ingestion into a raw Iceberg table + offline tests
- [ ] **Phase 2** — Hourly scheduling (GitHub Actions cron; real once on AWS)
- [ ] **Phase 3** — dbt project: sources, staging models, a `dim_location` seed
- [ ] **Phase 4** — **Incremental** fact model (`merge`) + **snapshot** (SCD2 of
      forecast revisions) + source **freshness**
- [ ] **Phase 5** — Tests, macros, docs/lineage, exposures
- [ ] **Phase 6** — Port to AWS: S3 + Glue + Athena (`dbt-athena`), secrets in CI

Each phase is designed to run on its own, so you always have something working.
```
