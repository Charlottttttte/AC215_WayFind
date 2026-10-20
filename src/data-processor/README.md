# Data processing and indexing

**MS2 status: implemented through the shared retrieval package.** The root Compose
`indexer` service loads the CSV staged by the collector after snapshot validation, merges offerings, chunks course
descriptions, embeds them with MiniLM, and builds the Chroma index.

The implementation currently lives in
[`src/api-service/wayfind_retrieval`](../api-service/wayfind_retrieval), sharing the
API service's Docker image and locked dependencies. This avoids duplicating the
course schema and embedding code. This folder records that boundary; it is not
a separate runnable service yet.

From the repository root, run the full pipeline:

```sh
docker compose up -d --build
```

The `indexer` runs before the API and exits successfully when the index is ready.
See the [pipeline modules and local indexing commands](../api-service/README.md#pipeline).
The collector publishes the CSV to `course_data`, mounted read-only at `/data`; the shared `course_index` volume stores
the index and manifest. Fresh scraping is separate from this workflow.
