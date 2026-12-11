"""Read-only access to the drug pages, on the made-up labels of test_label_pages (no DailyMed file, no drive)."""
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from intelligence_store import label_pages_view as v
import test_label_pages as tlp


def make_data_dir():
    """A Marlo data folder holding the made-up label and pages databases, and a build report naming them."""
    tlp.LabelPagesTests.setUpClass()
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / 'label-db').mkdir()
    (root / 'label-pages').mkdir()
    shutil.copy(tlp.LabelPagesTests.label_db, root / 'label-db' / 'labels.sqlite')
    shutil.copy(tlp.LabelPagesTests.pages_db, root / 'label-pages' / 'pages.sqlite')
    report = {'database': {'file': 'pages.sqlite'}, 'label_database': 'labels.sqlite', 'index_digest': tlp.LabelPagesTests.digest,
              'built_on': '2026-12-11', 'summary': {'labels_read': 11, 'pages': 5, 'labels_unassigned': 1},
              'manifest': {'sha256': '0' * 64}}
    tlp.LabelPagesTests.tearDownClass()
    return tmp, {'MARLO_DATA_DIR': str(root)}, report


class LabelPagesViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.env, cls.report = make_data_dir()
        cls.pcon, cls.lcon = v.connect(cls.env, cls.report)

    @classmethod
    def tearDownClass(cls):
        cls.pcon.close()
        cls.lcon.close()
        cls.tmp.cleanup()

    def test_missing_drive_or_changed_database_is_refused(self):
        with self.assertRaises(v.LabelDataUnavailable):
            v.connect({}, self.report)
        with self.assertRaises(v.LabelDataUnavailable):
            v.connect(self.env, self.report, expected_digest='f' * 64)
        with self.assertRaises(sqlite3.OperationalError):
            self.pcon.execute("INSERT INTO unassigned_label VALUES ('x', 1, 'y')")

    def test_index_filters(self):
        titles = [r['title'] for r in v.index(self.pcon)]
        self.assertEqual(titles, ['HYDROCHLOROTHIAZIDE and METOPROLOL', 'ISOPROPYL ALCOHOL and METOPROLOL', 'KITAMAB',
                                  'METOPROLOL', 'NOMOIETYCAINE'])
        self.assertEqual([r['title'] for r in v.index(self.pcon, letter='K')], ['KITAMAB'])
        self.assertEqual([r['title'] for r in v.index(self.pcon, q='metoprolol')],
                         ['HYDROCHLOROTHIAZIDE and METOPROLOL', 'ISOPROPYL ALCOHOL and METOPROLOL', 'METOPROLOL'])
        meto = next(r for r in v.index(self.pcon) if r['title'] == 'METOPROLOL')
        self.assertEqual((meto['labels'], meto['has_brand'], meto['combination']), (5, True, False))

    def test_drug_page(self):
        slug = next(r['slug'] for r in v.index(self.pcon) if r['title'] == 'METOPROLOL')
        p = v.drug_page(self.pcon, self.lcon, slug)
        self.assertEqual([g['group'] for g in p['groups']], ['brand', 'authorised_generic', 'generic', 'other'])
        self.assertEqual([l['application_number'] for l in p['groups'][0]['labels']], ['NDA000020', 'NDA000010'])
        self.assertEqual(p['brand_applications'], ['NDA000010', 'NDA000020'])
        self.assertEqual(sorted(s['name'] for s in p['substances']), ['METOPROLOL SUCCINATE', 'METOPROLOL TARTRATE'])
        self.assertEqual([c['title'] for c in p['combinations']], ['HYDROCHLOROTHIAZIDE and METOPROLOL', 'ISOPROPYL ALCOHOL and METOPROLOL'])
        self.assertEqual([(k['set_id'], k['placed_on_title']) for k in p['kits']], [(tlp.sid(10), 'ISOPROPYL ALCOHOL and METOPROLOL')])
        self.assertEqual(p['trial_search'], 'https://clinicaltrials.gov/search?intr=METOPROLOL')
        self.assertEqual(p['review_state'], 'Taken from the label by script, not reviewed')
        self.assertIsNone(v.drug_page(self.pcon, self.lcon, 'no-such-drug'))
        self.assertIsNone(v.drug_page(self.pcon, self.lcon, slug, page=2))
        combo = next(r['slug'] for r in v.index(self.pcon) if r['title'] == 'HYDROCHLOROTHIAZIDE and METOPROLOL')
        self.assertEqual([s['title'] for s in v.drug_page(self.pcon, self.lcon, combo)['singles']], ['METOPROLOL'])

    def test_label_view_newest_version_with_earlier_listed(self):
        lab = v.label_view(self.pcon, self.lcon, tlp.sid(3))
        self.assertEqual((lab['version'], lab['earlier_versions_in_release']), (2, [1]))
        self.assertEqual(lab['page_title'], 'METOPROLOL')
        self.assertTrue(any(s['heading'] == '1 INDICATIONS' and s['text'] == 'Text.' for s in lab['sections']))
        self.assertEqual(lab['labeller'], 'Example Pharma Inc.')
        self.assertTrue(lab['source_url'].endswith('version=2'))
        self.assertIsNone(v.label_view(self.pcon, self.lcon, 'not-a-set-id'))

    def test_display_name_uses_the_labels_own_words(self):
        self.assertEqual(v.display_name('These highlights do not include all the information needed to use REVLIMID^(®) '
                                        'safely and effectively.\nREVLIMID (lenalidomide)'), 'REVLIMID®')
        self.assertEqual(v.display_name('Junel^(®) 21 Day\n(norethindrone acetate and ethinyl estradiol tablets)'), 'Junel® 21 Day')
        self.assertEqual(v.display_name(''), '')

    def test_unassigned(self):
        rows = v.unassigned(self.pcon, self.lcon)
        self.assertEqual([r['set_id'] for r in rows], [tlp.sid(8)])
        self.assertEqual(v.label_view(self.pcon, self.lcon, tlp.sid(8))['unassigned_reason'], rows[0]['reason'])


if __name__ == '__main__':
    unittest.main()
