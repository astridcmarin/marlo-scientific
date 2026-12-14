"""Drug label pages in the app, on made-up labels in a temporary Marlo data folder (no DailyMed file, no drive)."""
import os
import unittest
from unittest import mock

from intelligence_store import label_pages as lp
import test_label_pages as tlp
import test_label_pages_view as tlv


class LabelPageRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.env, cls.report = tlv.make_data_dir()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        from app.app import app
        self.client = app.test_client()
        patches = [mock.patch.dict(os.environ, self.env), mock.patch.object(lp, 'load_build_report', return_value=self.report)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def get(self, url, status=200):
        r = self.client.get(url)
        self.assertEqual(r.status_code, status, url)
        return r.get_data(as_text=True)

    def test_index_letter_and_search(self):
        page = self.get('/landscape/labels/')
        self.assertIn('Choose a letter', page)
        self.assertIn('Taken from the label by script', page)
        page = self.get('/landscape/labels/?letter=M')
        self.assertIn('METOPROLOL', page)
        self.assertNotIn('KITAMAB', page)
        self.assertIn('KITAMAB', self.get('/landscape/labels/?q=kita'))
        self.get('/landscape/labels/?letter=ZZ', 400)

    def test_drug_page_label_and_unassigned(self):
        from intelligence_store import label_pages_view as v
        pcon, lcon = v.connect(self.env, self.report)
        slug = next(r['slug'] for r in v.index(pcon) if r['title'] == 'METOPROLOL TARTRATE')
        pcon.close(), lcon.close()
        page = self.get(f'/landscape/labels/{slug}')
        for text in ('NDA and BLA labels', 'NDA000010', 'Authorised generics', 'ANDA labels', 'METOPROLOL SUCCINATE',
                     'state the same moiety', 'Kits containing METOPROLOL TARTRATE', 'clinicaltrials.gov/search?intr=METOPROLOL+TARTRATE',
                     'unfrozen'):
            self.assertIn(text, page)
        self.get(f'/landscape/labels/{slug}?page=2', 404)
        self.get('/landscape/labels/no-such-drug', 404)
        page = self.get(f'/landscape/labels/label/{tlp.sid(3)}')
        for text in ('Taken from the label by script, not reviewed', '1 INDICATIONS', 'Text.', 'version 2',
                     'Earlier versions in the same release'):
            self.assertIn(text, page)
        self.get('/landscape/labels/label/not-a-set-id', 404)
        self.assertIn(tlp.sid(8), self.get('/landscape/labels/unassigned'))

    def test_without_the_drive_the_pages_say_so(self):
        with mock.patch.dict(os.environ, {'MARLO_DATA_DIR': ''}):
            self.assertIn('not available', self.get('/landscape/labels/', 503))


if __name__ == '__main__':
    unittest.main()
