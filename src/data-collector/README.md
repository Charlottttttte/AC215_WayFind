# Course collection and snapshot preparation

## Default reproducible pipeline

From the repository root: `docker compose up -d --build`.

`collector` runs `scripts/prepare_snapshot.py` in a Python/uv container. It validates required columns, nonempty records, dates and source URL syntax, then stages `data/scraped_sheet1.csv` into `course_data`. It preserves exact bytes and original observation dates, and writes `collection-manifest.json` with SHA-256, row/course counts and source dates. `indexer` waits for success; backend and frontend follow. Invalid input fails before replacing an existing output. URL syntax checks do not fetch or certify sources.

This replays a **processed snapshot**, not raw web collection. Course merging, text cleaning, chunking and vectorization remain in the API/indexer package. Cross-listed course codes are not canonicalized.

Local equivalent, from the root:

```sh
uv run --project src/data-collector python src/data-collector/scripts/prepare_snapshot.py --source data/scraped_sheet1.csv --out-dir data/generated/prepared
python -m unittest discover -s src/data-collector/tests -v
```

## Optional live update in the same container

```sh
docker compose build collector
docker compose run --rm --no-deps collector /app/.venv/bin/python scripts/ingest_harvard_msds_courses.py --snapshot /input/scraped_sheet1.csv --out-dir /data/live --version v0.5
```

This fetches/caches SEAS pages, parses records, merges a CSV or JSON snapshot, deduplicates course/term keys, and writes versioned CSV/JSON plus fetch metadata under `/data/live`. Network access is required; fetch/parse failure is an error, not a successful fresh-data run. Inspect outputs with `docker compose run --rm --no-deps collector cat /data/live/<output-file>`.

Live outputs do not automatically replace app input. Review and deliberately version a selected CSV as `data/scraped_sheet1.csv`, then rerun the root pipeline and acceptance checks. Hashes and rankings may change.

## Missing historical snapshot and provenance limits

`harvard_msds_courses/v0.2_processed_2026-10-08.json` is absent. No historical JSON was invented. The script now defaults to the committed CSV on the host; the container command supplies its path explicitly. `--snapshot-json` remains an alias for `--snapshot`. Snapshot rows retain original `retrieved_at` dates; live records use the collection date.

The original scraper assigns some fields heuristically, including credits and requirement categories. Review fresh output before promotion. The original raw pages and full derivation of the committed CSV have not been recovered. This workflow does not certify degree rules, access permissions or future offerings.
