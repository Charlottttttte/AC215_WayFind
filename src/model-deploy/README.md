# Pinned MS3 serving model

Cloud Run and the default Compose stack use the trained JSON from
`docs/ms3/training/runs/20261114-000416-b1af1ed/model/ranker.json` with `data/serving-catalog/catalog.csv`.
The API rebuilds the index during Cloud Run image construction and checks catalog
and model compatibility before serving. The deployment smoke test searches for
corporate finance and valuation and checks the response against Cloud Logging.

- Model version: `linear-ms3-labels-v0.2-641ab3db15`
- Catalog version: `catalog-sha256-875a4d311718`
- Model file SHA-256: `61b9561be2b86b35e2888120425e3d6c21c9c0140b8749edb767cda1a05f3cb8`

See the [evaluation](../../docs/ms3/training/README.md) and
[deployment instructions](../deployment/README.md).
