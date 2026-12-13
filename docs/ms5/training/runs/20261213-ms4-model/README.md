# Validation of the deployed model (MS5 gate introduced)

The model that was already deployed, `linear-ms3-labels-v0.2-ddf24139ee` (trained from clean commit
`64b9027` on 2026-12-02, see [the MS4 run](../../../../ms4/training/runs/20261202-64b9027/README.md)),
was run through the new validation gate `ms5-gate-v1` without retraining. Its `ranker.json` is
byte-identical to the MS4 run's file (SHA-256 `20a0a97f…ce30`), so the deployed artifact did not
change; only its validation record `src/model-deploy/artifacts/validation.json` was added.

- Splits regenerated with John's preprocessor from `data/ms3-labels-v0.2/labels.csv`; the test split
  SHA-256 `2131c755…9627` equals the one recorded in the model.
- Result: **passed all 16 checks** (see `validation_report.json`).
- Files: `model/ranker.json`, `training_report.json`, `evaluation_report.json`, `crossval_report.json`
  and `train-log.txt` are copies from the MS4 run; `validation_report.json` and `split_manifest.json`
  are new.
