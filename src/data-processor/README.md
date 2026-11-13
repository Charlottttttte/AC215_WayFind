# Data processing and indexing

The MS3 indexing job follows the course template's runnable `data-processor`
component. `cli.py` calls the existing shared retrieval indexer; it does not
prepare training labels or train a model. John’s relevance-label preprocessing
can be integrated here separately without duplicating course indexing.

The Docker build context is `src/`. The image consumes the API service's
`pyproject.toml`, `uv.lock`, and `wayfind_retrieval/` package so schema, embeddings
and dependency versions remain synchronized. There is deliberately no second
copy of those files.

From the repository root:

```sh
cd src
docker compose up -d --build
```

`data-collector` stages the validated CSV in `course_data`. This job mounts it
read-only at `/data`, merges offerings, chunks descriptions, embeds with MiniLM,
and writes the persistent index and manifest to `course_index` at `/index`.
It reuses a current index and exits 0 before `api-service` starts. For source
changes stop the API before rebuilding the index.

```sh
# From src/; --help does not require data or an index.
bash data-processor/docker-shell.sh python cli.py --help
# Run the collector before invoking indexing alone.
docker compose run --rm data-collector
docker compose run --rm data-processor
```

The [shared indexing modules](../api-service/README.md#pipeline) remain the
implementation source. See [MS3 structure notes](../../docs/ms3/repository-structure.md).
