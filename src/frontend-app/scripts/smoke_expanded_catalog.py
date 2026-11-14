"""Check real MiniLM/v0.2 economics searches through the local frontend proxy.

Run after Compose is healthy. This is a targeted regression, not a relevance benchmark.
No synthetic results or test embedder can satisfy these checks.
"""
import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[3]
CASES = [
    ('finance or econometrics', 'brown:ECON 1630', 'econometric'),
    ('financial econometrics and time series', 'brown:ECON 1650', 'econometric'),
    ('I want courses on corporate finance and valuation', 'mit:15.425', 'finance'),
]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(base, route, payload=None):
    parsed = urlparse(base)
    if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'}
            or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {'', '/'}):
        raise ValueError('Use a local HTTP origin without credentials, path or query')
    req = Request(base.rstrip('/') + route,
                  data=json.dumps(payload).encode() if payload is not None else None,
                  headers={'Content-Type': 'application/json', 'X-Request-ID': 'expanded-catalog-smoke'})
    try:
        response = build_opener(NoRedirect()).open(req, timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError('Response exceeded 2 MB')
        return response.code, json.loads(raw)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(backend, frontend):
    model_path = ROOT / 'src/model-deploy/artifacts/ranker.json'
    model = json.loads(model_path.read_text())
    artifact_sha = hashlib.sha256(model_path.read_bytes()).hexdigest()
    catalog_path = ROOT / 'data/serving-catalog/catalog.csv'
    require(hashlib.sha256(catalog_path.read_bytes()).hexdigest() == model['metadata']['course_dataset_sha256'],
            'Committed model and catalog do not match')
    with catalog_path.open(newline='') as handle:
        catalog = {row['canonical_course_id']: row for row in csv.DictReader(handle)}
    status, health = request(backend, '/api/status')
    require(status == 200 and health['status'] == 'ok', 'Backend is not ready')
    require(health['embedding_model'] == 'all-MiniLM-L6-v2 (onnx)', 'Expected real MiniLM')
    require(health['courses'] == len(catalog), 'Wrong indexed course count')
    require(health['ranker_status'] == 'ready', 'Ranker not loaded')
    require(health['ranker_artifact_sha256'] == artifact_sha, 'Unexpected model artifact')
    require(health['model_version'] == model['model_version'], 'Unexpected model version')
    require(health['dataset_version'] == model['metadata']['course_dataset_version'], 'Unexpected catalog version')
    report = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(), 'success': False,
              'backend': backend, 'frontend': frontend, 'health': health, 'cases': []}
    for query, expected_id, keyword in CASES:
        payload = {'query': query, 'top_k': 5}
        status, body = request(frontend, '/api/search', payload)
        require(status == 200, f'Frontend search failed: {query}')
        require(body['ranking_mode'] == 'reranked', 'Search did not use trained model')
        require(body['model_version'] == model['model_version'], 'Proxy returned another model')
        require(body['ranker_artifact_sha256'] == artifact_sha, 'Proxy artifact mismatch')
        require(body['dataset_version'] == health['dataset_version'], 'Proxy catalog mismatch')
        rows = body['results']
        ids = [row['course_id'] for row in rows]
        require(0 < len(rows) <= 5 and len(ids) == len(set(ids)), 'Invalid or duplicate results')
        require(expected_id in ids, f'Expected regression course missing: {expected_id}')
        require(sum(keyword in row['title'].lower() for row in rows) >= 3, f'Off-topic regression results: {query}')
        for row in rows:
            source = catalog.get(row['course_id'])
            require(source is not None, 'Course is not in committed catalog')
            require(row['canonical_course_id'] == row['course_id'], 'Canonical identity lost')
            require(row['school'] == source['school'], 'Institution lost or changed')
            require(row['subject_catalog'] == source['subject_catalog'], 'Display course code changed')
            require(bool(row['context']) and bool(row['source_urls']), 'Supporting evidence missing')
            require(bool(row['offering_ids']), 'Offering identity missing')
        report['cases'].append({'request': payload, 'status': status, 'response': body})
    status, _ = request(backend, '/api/search', {'query': ' '})
    require(status == 422, 'Blank input must return 422')
    report.update(success=True, invalid_input_status=status)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', default='http://127.0.0.1:8000')
    parser.add_argument('--frontend', default='http://127.0.0.1:8080')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = check(args.backend, args.frontend)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'success': report['success'], 'courses': report['health']['courses'],
                      'model_version': report['health']['model_version'], 'queries_checked': len(report['cases']),
                      'output': str(args.output)}))
