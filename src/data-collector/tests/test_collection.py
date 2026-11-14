import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SCRIPTS))
from prepare_snapshot import prepare
import ingest_harvard_msds_courses as ingest


class CollectionTests(unittest.TestCase):
    def test_expanded_snapshot_preserves_canonical_identity_and_exact_model_input(self):
        source = ROOT / 'data/serving-catalog/catalog.csv'
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            manifest = prepare(source, out, 'catalog.csv')
            self.assertEqual((out / 'catalog.csv').read_bytes(), source.read_bytes())
            self.assertEqual(manifest['unique_courses'], 505)
            self.assertEqual(manifest['rows'], 527)
            self.assertEqual(manifest['dataset_version'], 'catalog-sha256-875a4d311718')

    def test_real_snapshot_preserves_bytes_dates_and_counts(self):
        source = ROOT / 'data/scraped_sheet1.csv'
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            manifest = prepare(source, out)
            self.assertEqual((out / 'scraped_sheet1.csv').read_bytes(), source.read_bytes())
            self.assertEqual(manifest['rows'], 37)
            self.assertEqual(manifest['unique_courses'], 36)
            self.assertEqual(manifest['source_dates'], ['2026-10-08'])
            self.assertEqual(manifest, prepare(source, out))

    def test_invalid_input_does_not_replace_previous_output(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / 'bad.csv'
            out = base / 'out'
            out.mkdir()
            previous = out / 'scraped_sheet1.csv'
            previous.write_bytes(b'previous')
            for contents in ('title\nOnly a title\n',
                             'subject_catalog,title,description,source_urls,retrieved_at\n',
                             'subject_catalog,title,description,source_urls,retrieved_at\nTEST,Title,Text,javascript:bad,2026-10-08\n'):
                source.write_text(contents, encoding='utf-8')
                with self.assertRaises(ValueError):
                    prepare(source, out)
                self.assertEqual(previous.read_bytes(), b'previous')

    def test_csv_snapshot_keeps_original_observation_dates(self):
        rows = ingest.load_snapshot(ROOT / 'data/scraped_sheet1.csv', 'new-version', '2026-10-19')
        self.assertEqual(len(rows), 37)
        self.assertTrue(all(row.retrieved_at == '2026-10-08' for row in rows))
        self.assertTrue(all(row.dataset_version == 'new-version' for row in rows))

    def test_missing_snapshot_fails_before_network(self):
        with patch.object(sys, 'argv', ['collector', '--snapshot', 'nonexistent-snapshot.json']), patch.object(ingest, 'fetch_url') as fetch:
            with self.assertRaises(SystemExit) as error:
                ingest.main()
            self.assertEqual(error.exception.code, 2)
            fetch.assert_not_called()

    def test_live_failure_cannot_claim_success(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(sys, 'argv', ['collector', '--out-dir', directory]), patch.object(ingest, 'fetch_url', return_value=ingest.SourcePage('https://example.com', str(Path(directory) / 'missing.html'), 503, 'Unavailable')):
                with self.assertRaisesRegex(RuntimeError, 'Live SEAS collection failed'):
                    ingest.main()
                self.assertFalse(list(Path(directory).glob('*processed*')))

    def test_live_parser_and_snapshot_merge_write_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            html = base / 'page.html'
            html.write_text('<article class="course-teaser"><span class="course__title">Test course</span><strong>COMPSCI 999</strong><a href="https://locator.tlt.harvard.edu/course/colgsas-999/2026/fall/1">Link</a><div class="course-teaser__body">Example course description.</div></article>', encoding='utf-8')
            with patch.object(sys, 'argv', ['collector', '--out-dir', directory, '--retrieved-at', '2026-10-19']), patch.object(ingest, 'fetch_url', return_value=ingest.SourcePage('https://example.com', str(html), 200, None)):
                ingest.main()
            records = json.loads((base / 'v0.4_processed_2026-10-19.json').read_text(encoding='utf-8'))
            fresh = next(row for row in records if row['subject_catalog'] == 'COMPSCI 999')
            old = next(row for row in records if row['subject_catalog'] == 'STAT 120')
            self.assertEqual(fresh['retrieved_at'], '2026-10-19')
            self.assertEqual(old['retrieved_at'], '2026-10-08')


if __name__ == '__main__':
    unittest.main()
