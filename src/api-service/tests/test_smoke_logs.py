import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("smoke_logs", Path(__file__).parents[1] / "scripts/verify_smoke_logs.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.mark.parametrize("structured", [True, False])
def test_match_requires_same_request_model_data_artifact_and_courses(structured):
    payload = {"event": "search", "request_id": "request-a", "dataset_version": "data-a",
               "model_version": "model-a", "ranker_artifact_sha256": "a" * 64,
               "results": ["COURSE 1"], "latency_ms": 12}
    smoke = {"success": True, "verification": "ranked_api", "request_id": "request-a",
             "response": {**payload, "results": [{"course_id": "COURSE 1"}]}}
    log = {"jsonPayload": payload} if structured else {"textPayload": "INFO wayfind.api: " + json.dumps(payload)}
    assert module.verify(smoke, [log])["success"]
    smoke["response"]["model_version"] = "wrong-model"
    with pytest.raises(ValueError, match="No search log"):
        module.verify(smoke, [log])
    smoke["verification"] = "embedding_only"
    with pytest.raises(ValueError, match="trained-model"):
        module.verify(smoke, [log])
