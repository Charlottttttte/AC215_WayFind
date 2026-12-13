# ML pipeline CI evidence

- Run: https://github.com/Charlottttttte/AC215_WayFind/actions/runs/49153739322
- Commit: `77ef7aee8247863743d24ff13b3b61b8b91e33b0`
- Job `retrain`: **success**
- Job `broken-data-is-blocked`: **success**

## ml-run

Gate `ms5-gate-v1` on `linear-ms3-labels-v0.2-641ab3db15`: **PASSED**

| check | kind | value | threshold | result |
| --- | --- | --- | --- | --- |
| model_loads | integrity | linear-ms3-labels-v0.2-641ab3db15 | loadable artifact | pass |
| reports_describe_this_model | integrity | ['linear-ms3-labels-v0.2-641ab3db15'] | one model_version | pass |
| trained_on_served_catalog | integrity | db7ee290bdcb | db7ee290bdcb | pass |
| test_split_is_models_holdout | integrity | 2131c7551916 | 2131c7551916 | pass |
| crossval_uses_selected_settings | integrity | {'feature_set': 'base', 'l2': 0.01, 'unjudged_weight': 0.25} | {'feature_set': 'base', 'l2': 0.01, 'unjudged_weight': 0.25} | pass |
| metrics_use_gate_k | integrity | 5 | 5 | pass |
| code_committed | integrity | 937e92af25fd | clean commit | pass |
| enough_test_queries | data | 22 | 20 | pass |
| enough_test_groups | data | 6 | 5 | pass |
| label_coverage | data | 0.7414 | 0.6 | pass |
| test_ndcg@5_floor | quality | 0.6081 | 0.55 | pass |
| test_hit@5_floor | quality | 0.8182 | 0.75 | pass |
| test_mrr_floor | quality | 0.7727 | 0.65 | pass |
| test_ndcg@5_vs_embedding_baseline | quality | -0.0295 | -0.05 | pass |
| crossval_ndcg@5_gain | quality | 0.0528 | 0.01 | pass |
| test_ndcg@5_vs_deployed | quality | 0.0 | -0.01 | pass |

Deployment status: `{
  "action": "none",
  "detail": "the deployed model is equivalent to this run",
  "reasons": []
}`

## ml-run-broken-data

Gate `ms5-gate-v1` on `linear-broken-demo-d31d52bdc3`: **FAILED**

| check | kind | value | threshold | result |
| --- | --- | --- | --- | --- |
| model_loads | integrity | linear-broken-demo-d31d52bdc3 | loadable artifact | pass |
| reports_describe_this_model | integrity | ['linear-broken-demo-d31d52bdc3'] | one model_version | pass |
| trained_on_served_catalog | integrity | db7ee290bdcb | db7ee290bdcb | pass |
| test_split_is_models_holdout | integrity | 69a0be524a08 | 69a0be524a08 | pass |
| crossval_uses_selected_settings | integrity | {'feature_set': 'interaction', 'l2': 1.0, 'unjudged_weight': 0.25} | {'feature_set': 'interaction', 'l2': 1.0, 'unjudged_weight': 0.25} | pass |
| metrics_use_gate_k | integrity | 5 | 5 | pass |
| code_committed | integrity | 937e92af25fd | clean commit | pass |
| enough_test_queries | data | 22 | 20 | pass |
| enough_test_groups | data | 6 | 5 | pass |
| label_coverage | data | 0.0 | 0.6 | **FAIL** |
| test_ndcg@5_floor | quality | 0.0 | 0.55 | **FAIL** |
| test_hit@5_floor | quality | 0.0 | 0.75 | **FAIL** |
| test_mrr_floor | quality | 0.0 | 0.65 | **FAIL** |
| test_ndcg@5_vs_embedding_baseline | quality | 0.0 | -0.05 | pass |
| crossval_ndcg@5_gain | quality | 0.0037 | 0.01 | **FAIL** |
| test_ndcg@5_vs_deployed | quality | 0.0 | -0.01 | pass |
