"""Synthetic serving fixture only: not a trained model or relevance evidence."""
import json

loads = []
calls = []
fail_predictions = False
override_scores = None


def load_model(*, artifact_dir, embedder):
    weights = json.loads((artifact_dir / "scores.json").read_text())
    loads.append(str(artifact_dir))

    class FixtureModel:
        def score(self, query, candidates):
            calls.append((query, [hit.course.course_id for hit in candidates]))
            if fail_predictions:
                raise RuntimeError(f"private model failure: {query}")
            if override_scores is not None:
                return override_scores
            return [weights.get(hit.course.course_id, 0.0) for hit in candidates]

    return FixtureModel()
