"""Validate and stage the committed processed snapshot without rewriting its provenance."""
import argparse
import csv
import hashlib
import io
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse


def prepare(source: Path, output: Path, output_name: str = "scraped_sheet1.csv") -> dict:
    raw = source.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    required = {'subject_catalog', 'title', 'description', 'source_urls', 'retrieved_at'}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError(f'Missing columns: {sorted(required - set(reader.fieldnames or []))}')
    rows = list(reader)
    if not rows:
        raise ValueError('Snapshot is empty')
    for number, row in enumerate(rows, 2):
        marked_missing = {field.strip() for field in (row.get('missing_or_uncertain_fields') or '').split(';')}
        required_values = required - {'description'} if 'description' in marked_missing else required
        if None in row or any(not (row.get(key) or '').strip() for key in required_values):
            raise ValueError(f'Invalid or incomplete row {number}')
        date.fromisoformat(row['retrieved_at'])
        for url in row['source_urls'].split(';'):
            parsed = urlparse(url.strip())
            if parsed.scheme not in ('http', 'https') or not parsed.netloc:
                raise ValueError(f'Invalid source URL in row {number}')
    digest = hashlib.sha256(raw).hexdigest()
    versions = {row.get("dataset_version", "").strip() for row in rows} - {""}
    version = next(iter(versions)) if len(versions) == 1 else f"sha256-{digest[:12]}"
    manifest = {
        'mode': 'offline_processed_snapshot',
        'source_file': source.name,
        'dataset_sha256': digest,
        'dataset_version': version,
        'rows': len(rows),
        'unique_courses': len({(row.get('canonical_course_id') or row['subject_catalog']).strip() for row in rows}),
        'source_dates': sorted({row['retrieved_at'] for row in rows}),
        'output_file': output_name,
        'note': 'Validated byte-preserving replay of a processed snapshot; no live collection performed.',
    }
    output.mkdir(parents=True, exist_ok=True)
    # Validate everything before replacing a previously usable snapshot.
    temporary = output / (output_name + '.tmp')
    temporary.write_bytes(raw)
    temporary.replace(output / output_name)
    (output / 'collection-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--output-name', choices=['scraped_sheet1.csv', 'catalog.csv'], default='scraped_sheet1.csv')
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.out_dir, args.output_name), indent=2))
