# Pinned serving model

The default Compose stack and the next Cloud Run build use the trained JSON from
`docs/ms4/training/runs/20261202-64b9027/model/ranker.json` with John's MS4 catalog,
`data/ms4-course-dataset/catalog.csv`.
The API rebuilds the index during Cloud Run image construction and checks catalog
and model compatibility before serving. The deployment smoke test searches for
corporate finance and valuation and checks the response against Cloud Logging.

- Model version: `linear-ms3-labels-v0.2-ddf24139ee`
- Catalog version: `ms4-sha256-fb5ee6d6b8a8bf4f`
- Model file SHA-256: `20a0a97fbdaf87dd35b84061b2515303bd6b6531f7baee1eb872d7e6d75bce30`

This is the MS3 model (`linear-ms3-labels-v0.2-641ab3db15`, catalog `catalog-sha256-875a4d311718`)
retrained on the MS4 catalog, with identical test metrics and identical served results. The Cloud
Run service deployed in MS3 keeps running the MS3 model until it is redeployed.

See the [MS4 catalog switch](../../docs/ms4/inference-architecture.md#versions-that-must-match),
the [MS3 evaluation](../../docs/ms3/training/README.md) and the
[deployment instructions](../deployment/README.md).
