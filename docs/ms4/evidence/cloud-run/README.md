# MS4 CI and Cloud Run verification

All six [GitHub Actions checks](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/47033415890) passed on `main` at commit `2452c22`, including a real browser search after a clean Docker Compose startup.

The [Cloud Run backend](https://wayfind-api-ploiejf4oq-uc.a.run.app) requires authenticated access. Revision `wayfind-api-00007-xmk` served model `linear-ms3-labels-v0.2-ddf24139ee` with catalog `ms4-sha256-fb5ee6d6b8a8bf4f`.

- [Smoke test](smoke.json) records the live API response.
- [Log verification](log-verification.json) confirms that the Cloud Run log matched the request ID, model, catalog, model checksum, and returned course IDs.

The later main commit `2238fa7` also passed all six checks in [run 47037790344](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/47037790344). These are recorded runs, not a new cloud probe.
