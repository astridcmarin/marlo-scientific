"""Full-release ingest on made-up release parts (zips of per-label zips). No DailyMed file is used."""
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from intelligence_store import label_release as lr
from test_label_pilot import make_spl, make_zip


def write_part(path, labels, extra=()):
    with zipfile.ZipFile(path, 'w') as z:
        for name, raw in labels:
            z.writestr(f'prescription/{name}', raw)
        for name, raw in extra:
            z.writestr(name, raw)


def sid(i):
    return f'{i:08d}-0000-0000-0000-000000000000'


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        write_part(self.d / 'dm_spl_release_human_rx_part2.zip',
                   [(f'2026_{sid(i)}.zip', make_zip(make_spl(set_id=sid(i), n_extra=i % 3))) for i in range(10, 16)]
                   + [('2026_dup.zip', make_zip(make_spl(set_id=sid(1))))],
                   extra=[('readme.txt', b'x')])
        write_part(self.d / 'dm_spl_release_human_rx_part1.zip',
                   [(f'2026_{sid(i)}.zip', make_zip(make_spl(set_id=sid(i), category='ANDA'))) for i in range(1, 6)]
                   + [('2026_otc.zip', make_zip(make_spl(set_id=sid(99), doc_code='34390-5'))), ('2026_bad.zip', b'not a zip')])
        self.parts = sorted(self.d.glob('*.zip'))

    def tearDown(self):
        self.tmp.cleanup()

    def test_check_release(self):
        rep = lr.check_release(self.parts, sample=3)
        self.assertEqual([r['part'] for r in rep], ['dm_spl_release_human_rx_part1.zip', 'dm_spl_release_human_rx_part2.zip'])
        self.assertEqual([r['label_zips'] for r in rep], [7, 7])
        self.assertIn('34391-3', rep[0]['sampled_document_types'])

    def test_manifest_refuses_with_reasons_and_build_matches(self):
        man = lr.release_manifest(self.parts, '2026-12-10', 'test', 'synthetic')
        self.assertEqual(len(man['labels']), 11)
        reasons = sorted(r['reason'].split(',')[0].split(':')[0] for r in man['refused'])
        self.assertEqual(len(reasons), 3)
        self.assertTrue(any(r.startswith('document type 34390-5') for r in reasons))
        self.assertTrue(any(r.startswith('repeats set') for r in reasons))
        self.assertTrue(any(r.startswith('Not a readable zip') for r in reasons))
        raw = json.dumps(man, sort_keys=True).encode()
        full = lr.build_from_release(self.d / 'full.sqlite', raw, self.d)
        s = lr.summary(full, man)
        self.assertEqual((s['labels'], s['refused'], s['brand'], s['generic']), (11, 3, 6, 5))
        keys = lr.sample_keys(man, fraction=0.0, minimum=4)
        self.assertEqual(len(keys), 4)
        part = lr.build_from_release(self.d / 'sample.sqlite', raw, self.d, only=keys)
        self.assertEqual(lr.label_digest(full, keys), lr.label_digest(part, keys))
        self.assertEqual(part.execute('SELECT COUNT(*) FROM label_document').fetchone()[0], 4)
        with self.assertRaises(sqlite3.DatabaseError):
            full.execute('DELETE FROM label_section')

    def test_changed_part_is_refused(self):
        raw = json.dumps(lr.release_manifest(self.parts, '2026-12-10', 'test', 'synthetic')).encode()
        write_part(self.d / 'dm_spl_release_human_rx_part1.zip', [(f'2026_{sid(1)}.zip', make_zip(make_spl(set_id=sid(1))))])
        with self.assertRaises(ValueError):
            lr.build_from_release(self.d / 'x.sqlite', raw, self.d)


if __name__ == '__main__':
    unittest.main()
