import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

REQUIRED = {'query_id','student_query','course_id','relevance','split_group_id','review_status'}
LABELS = {'0','1','2'}
SCHOOL_PREFIXES = {
    'harvard university': 'harvard',
    'massachusetts institute of technology': 'mit',
    'brown university': 'brown',
}

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def stable_key(group): return hashlib.sha256(('wayfind-split-v1|' + group).encode()).hexdigest()

def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f'{path}: invalid or duplicate headers')
        return reader.fieldnames, list(reader)

def course_ids(fields, catalog):
    if 'subject_catalog' not in fields: raise ValueError('course CSV lacks subject_catalog')
    if 'canonical_course_id' in fields:
        if 'school' not in fields: raise ValueError('canonical course CSV lacks school')
        ids = set()
        for number, row in enumerate(catalog, 2):
            code = ' '.join((row.get('subject_catalog') or '').upper().split())
            school = ' '.join((row.get('school') or '').casefold().split())
            prefix = SCHOOL_PREFIXES.get(school)
            identity = (row.get('canonical_course_id') or '').strip()
            if not code or not prefix or identity != f'{prefix}:{code}':
                raise ValueError(f'row {number}: invalid canonical course identity')
            ids.add(identity)
        return ids, 'canonical_course_id (school-aware)'
    ids = {' '.join((row.get('subject_catalog') or '').upper().split()) for row in catalog} - {''}
    return ids, 'normalized subject_catalog'

def preprocess(labels, courses, out, dataset_version, approved_only=False):
    if not dataset_version.strip(): raise ValueError('dataset version must not be empty')
    fields, rows = read_csv(labels)
    if REQUIRED - set(fields): raise ValueError(f'missing label fields: {sorted(REQUIRED-set(fields))}')
    course_fields, catalog = read_csv(courses)
    ids, identity_mode = course_ids(course_fields, catalog)
    if not rows: raise ValueError('labels are empty')
    queries, pairs, groups, text_groups = {}, set(), {}, {}
    for n, row in enumerate(rows, 2):
        row.update({k:(v or '').strip() for k,v in row.items() if k is not None})
        if any(not row[k] for k in REQUIRED - {'relevance'}): raise ValueError(f'row {n}: empty required field')
        if row['course_id'] not in ids:
            raise ValueError(f'row {n}: unknown or noncanonical course_id {row["course_id"]}')
        if row['review_status'] not in {'unjudged','provisional','reviewed'}: raise ValueError(f'row {n}: invalid status')
        if row['review_status'] == 'unjudged' and row['relevance'] != '': raise ValueError(f'row {n}: unjudged must have empty relevance')
        if row['review_status'] != 'unjudged' and row['relevance'] not in LABELS: raise ValueError(f'row {n}: invalid relevance')
        key = (row['query_id'], row['course_id'])
        if key in pairs: raise ValueError(f'row {n}: duplicate query/course pair {key}')
        pairs.add(key)
        match = re.fullmatch(r'(.+)-([1-9][0-9]*)', row['query_id'])
        if not match: raise ValueError(f'row {n}: query_id must end in -<positive wording number>')
        scenario = match.group(1)
        query = (row['student_query'], scenario, row['split_group_id'])
        if row['query_id'] in queries and queries[row['query_id']] != query: raise ValueError(f'row {n}: inconsistent query')
        queries[row['query_id']] = query
        normalized_text = ' '.join(row['student_query'].casefold().split())
        if normalized_text in text_groups and text_groups[normalized_text] != row['split_group_id']:
            raise ValueError(f'row {n}: identical query text in different split groups')
        text_groups[normalized_text] = row['split_group_id']
        if scenario in groups and groups[scenario] != row['split_group_id']:
            raise ValueError(f'row {n}: scenario in multiple groups')
        groups[scenario] = row['split_group_id']
    ordered = sorted(set(groups.values()), key=stable_key)
    if len(ordered) < 3: raise ValueError('need at least three split groups')
    ntest = max(1, round(len(ordered)*0.15)); nval = max(1, round(len(ordered)*0.15))
    assignment = {g: ('test' if i < ntest else 'validation' if i < ntest+nval else 'train') for i,g in enumerate(ordered)}
    selected = [r for r in rows if r['review_status'] == 'reviewed' or (not approved_only and r['review_status'] == 'provisional')]
    out.mkdir(parents=True, exist_ok=False)
    counts = Counter(); query_counts = defaultdict(set)
    for split in ('train','validation','test'):
        subset = sorted((r for r in selected if assignment[r['split_group_id']] == split), key=lambda r:(r['query_id'],r['course_id']))
        with (out / f'{split}.jsonl').open('w',encoding='utf-8',newline='\n') as f:
            for row in subset:
                f.write(json.dumps({k:row[k] if k != 'relevance' else int(row[k]) for k in fields},ensure_ascii=False,sort_keys=True)+'\n')
                query_counts[split].add(row['query_id'])
        counts[split] = len(subset)
    manifest = {'dataset_version': dataset_version.strip(), 'course_identity':identity_mode,
        'input_sha256': {'labels.csv':sha(labels),'courses.csv':sha(courses)},
        'split_algorithm':'sha256(wayfind-split-v1|split_group_id), sorted; first 15% test, next 15% validation; rest train',
        'split_groups':dict(sorted(assignment.items())), 'scenario_groups':dict(sorted(groups.items())),
        'counts':{'candidates':len(rows),'queries':len(queries),'scenarios':len(groups),
                  'groups':len(ordered),'review_status':dict(Counter(r['review_status'] for r in rows)),
                  'exported_rows':dict(counts),'exported_queries':{s:len(query_counts[s]) for s in ('train','validation','test')}},
        'output_sha256': {s:sha(out / f'{s}.jsonl') for s in ('train','validation','test')},
        'approved_only':approved_only}
    (out/'split_manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    return manifest

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels',type=Path,required=True); parser.add_argument('--courses',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True); parser.add_argument('--dataset-version',required=True)
    parser.add_argument('--approved-only',action='store_true')
    args=parser.parse_args(); manifest=preprocess(args.labels,args.courses,args.out,args.dataset_version,args.approved_only)
    print(json.dumps(manifest['counts'],sort_keys=True))
