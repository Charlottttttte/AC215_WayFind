# Course data collection

Owner: John. The existing collection script is now located at
[`scripts/ingest_harvard_msds_courses.py`](scripts/ingest_harvard_msds_courses.py).
It uses Python's standard library to collect public Harvard SEAS pages, combine
them with a supplied historical JSON snapshot, and write versioned CSV/JSON outputs.

The current runnable MS2 app uses the committed
[`data/scraped_sheet1.csv`](../../data/scraped_sheet1.csv). Root Compose indexes
that snapshot; it does not run this collector or fetch fresh catalog data.

## Collector usage

From the repository root:

```sh
python3 src/data-collector/scripts/ingest_harvard_msds_courses.py --help
# Requires an existing snapshot JSON and network access:
python3 src/data-collector/scripts/ingest_harvard_msds_courses.py \
  --snapshot-json /absolute/path/to/prior_processed_snapshot.json \
  --out-dir data/generated --version v0.4
```

The historical default snapshot `harvard_msds_courses/v0.2_processed_2026-10-08.json`
is not included in this checkout. Supply the actual snapshot explicitly; fresh
collection is not currently reproducible from this repository alone. The existing
script's data logic and historical defaults have been preserved during the folder
move. Generated output is ignored until reviewed and deliberately versioned.

There is no collector container or independent collector test suite yet. These
remain the data component owner's work, rather than completed template placeholders.
