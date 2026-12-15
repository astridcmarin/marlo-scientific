"""Read-only access to the drug pages, on the made-up labels of test_label_pages (no DailyMed file, no drive)."""
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from intelligence_store import label_pages as lp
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
    con = lp.copy_ingredients(tlp.LabelPagesTests.pages_db, root / 'label-pages' / 'pages.sqlite')
    digest = lp.build_index(con, tlp.LabelPagesTests.label_db, unit='substance')
    con.close()
    report = {'database': {'file': 'pages.sqlite'}, 'label_database': 'labels.sqlite', 'index_digest': digest,
              'built_on': '2026-12-11', 'summary': {'labels_read': 11, 'pages': 6, 'labels_unassigned': 1},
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
        self.assertEqual(titles, ['HYDROCHLOROTHIAZIDE and METOPROLOL TARTRATE', 'ISOPROPYL ALCOHOL and METOPROLOL TARTRATE',
                                  'KITAMAB', 'METOPROLOL SUCCINATE', 'METOPROLOL TARTRATE', 'NOMOIETYCAINE'])
        self.assertEqual([r['title'] for r in v.index(self.pcon, letter='K')], ['KITAMAB'])
        self.assertEqual(len(v.index(self.pcon, q='metoprolol')), 4)
        tart = next(r for r in v.index(self.pcon) if r['title'] == 'METOPROLOL TARTRATE')
        self.assertEqual((tart['labels'], tart['has_brand'], tart['combination']), (4, True, False))

    def slug(self, title):
        return next(r['slug'] for r in v.index(self.pcon) if r['title'] == title)

    def test_drug_page(self):
        p = v.drug_page(self.pcon, self.lcon, self.slug('METOPROLOL TARTRATE'))
        self.assertEqual([g['group'] for g in p['groups']], ['brand', 'authorised_generic', 'generic', 'other'])
        self.assertEqual([l['application_number'] for l in p['groups'][0]['labels']], ['NDA000010'])
        self.assertEqual([(m['moiety'], m['labels']) for m in p['stated_moieties']], [('METOPROLOL', 4)])
        self.assertEqual([(r['title'], r['via']) for r in p['related']], [('METOPROLOL SUCCINATE', 'METOPROLOL')])
        self.assertEqual([c['title'] for c in p['combinations']],
                         ['HYDROCHLOROTHIAZIDE and METOPROLOL TARTRATE', 'ISOPROPYL ALCOHOL and METOPROLOL TARTRATE'])
        self.assertEqual([(k['set_id'], k['placed_on_title']) for k in p['kits']],
                         [(tlp.sid(10), 'ISOPROPYL ALCOHOL and METOPROLOL TARTRATE')])
        self.assertEqual(p['trial_search'], 'https://clinicaltrials.gov/search?intr=METOPROLOL+TARTRATE')
        self.assertEqual(p['review_state'], 'Taken from the label by script, not reviewed')
        self.assertIsNone(v.drug_page(self.pcon, self.lcon, 'no-such-drug'))
        self.assertIsNone(v.drug_page(self.pcon, self.lcon, self.slug('METOPROLOL TARTRATE'), page=2))
        combo = v.drug_page(self.pcon, self.lcon, self.slug('HYDROCHLOROTHIAZIDE and METOPROLOL TARTRATE'))
        self.assertEqual([s['title'] for s in combo['singles']], ['METOPROLOL TARTRATE'])
        self.assertEqual(combo['related'], [])

    def test_label_view_newest_version_with_earlier_listed(self):
        lab = v.label_view(self.pcon, self.lcon, tlp.sid(3))
        self.assertEqual((lab['version'], lab['earlier_versions_in_release']), (2, [1]))
        self.assertEqual(lab['page_title'], 'METOPROLOL TARTRATE')
        self.assertTrue(any(s['heading'] == '1 INDICATIONS' and s['text'] == 'Text.' for s in lab['sections']))
        self.assertEqual(lab['labeller'], 'Example Pharma Inc.')
        self.assertTrue(lab['source_url'].endswith('version=2'))
        self.assertIsNone(v.label_view(self.pcon, self.lcon, 'not-a-set-id'))

    def test_display_name_uses_the_labels_own_words(self):
        self.assertEqual(v.display_name('These highlights do not include all the information needed to use REVLIMID^(®) '
                                        'safely and effectively.\nREVLIMID (lenalidomide)'), 'REVLIMID®')
        self.assertEqual(v.display_name('Junel^(®) 21 Day\n(norethindrone acetate and ethinyl estradiol tablets)'), 'Junel® 21 Day')
        self.assertEqual(v.display_name(''), '')

    def test_catalogue_label_sections_verbatim(self):
        links = {'meto': [{'unii': 'TTTTTTTTTT', 'ingredient': 'METOPROLOL TARTRATE'}], 'none': [{'unii': 'XXXXXXXXXX', 'ingredient': 'X'}]}
        ref = v.catalogue_label(self.pcon, self.lcon, 'meto', links)
        self.assertEqual([p['title'] for p in ref['pages']], ['METOPROLOL TARTRATE'])
        self.assertEqual((ref['label']['set_id'], ref['label']['brand'], ref['reference_in_release']), (tlp.sid(1), True, False))
        chosen = v.catalogue_label(self.pcon, self.lcon, 'meto', links, reference_set_id=tlp.sid(3).upper())
        self.assertEqual((chosen['label']['set_id'], chosen['label']['version'], chosen['reference_in_release']), (tlp.sid(3), 2, True))
        elsewhere = v.catalogue_label(self.pcon, self.lcon, 'meto', links, reference_set_id=tlp.sid(2))  # on another page
        self.assertEqual((elsewhere['label']['set_id'], elsewhere['reference_in_release']), (tlp.sid(1), False))
        self.assertEqual([b['title'] for b in ref['sections']], ['Boxed warning', 'Drug interactions'])
        self.assertEqual([[s['heading'] for s in b['sections']] for b in ref['sections']],
                         [['WARNING: EXAMPLE'], ['7 DRUG INTERACTIONS', '7.1 Example']])
        self.assertEqual(ref['sections'][1]['sections'][1]['text'], 'Subsection text.')
        self.assertEqual(ref['missing'], ['Warnings and precautions'])
        self.assertIsNone(v.catalogue_label(self.pcon, self.lcon, 'not-in-catalogue', links))
        self.assertEqual(v.catalogue_label(self.pcon, self.lcon, 'none', links)['pages'], [])

    def test_pinned_catalogue_links(self):
        links = v.catalogue_links()
        self.assertEqual(sorted(links), ['bortezomib', 'carfilzomib', 'cyclophosphamide', 'daratumumab', 'dexamethasone',
                                         'fludarabine', 'ixazomib', 'lenalidomide', 'melphalan', 'pomalidomide'])
        self.assertEqual(sum(len(p) for p in links.values()), 12)
        self.assertEqual(v.catalogue_reference_overrides(), {'dexamethasone': '6b9cf32c-6d60-4853-bbfd-2304ffc2c129'})

    def test_unassigned(self):
        rows = v.unassigned(self.pcon, self.lcon)
        self.assertEqual([r['set_id'] for r in rows], [tlp.sid(8)])
        self.assertEqual(v.label_view(self.pcon, self.lcon, tlp.sid(8))['unassigned_reason'], rows[0]['reason'])


if __name__ == '__main__':
    unittest.main()
