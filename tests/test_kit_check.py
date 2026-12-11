"""Kit ingredient check: the locked plan, the draw, the review sheet and the rule, on made-up labels."""
import sqlite3
import unittest

from intelligence_store import kit_check as kc
import test_label_pages as tlp


class KitCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tlp.LabelPagesTests.setUpClass()
        cls.pages = tlp.LabelPagesTests.con
        cls.labels = sqlite3.connect(tlp.LabelPagesTests.label_db)

    @classmethod
    def tearDownClass(cls):
        cls.labels.close()
        tlp.LabelPagesTests.tearDownClass()

    def test_plan_is_locked_with_the_module_constants(self):
        plan = kc.load_plan()
        self.assertEqual(plan['status'], 'locked_before_computation')
        self.assertIn('seed 20261211: 30 kits', plan['draw'])
        self.assertIn('Pass if all 20 counted kits match', plan['rule'])
        self.assertEqual((kc.SEED, kc.N_REVIEW, kc.N_SPARE), (20261211, 20, 10))

    def test_frame_and_sheet(self):
        frame = kc.kit_frame(self.pages)
        self.assertEqual(len(frame), 2)
        with self.assertRaises(ValueError):
            kc.draw_kits(self.pages)
        draws = kc.draw_kits(self.pages, n=2)
        self.assertEqual(draws, kc.draw_kits(self.pages, n=2))
        sheet = kc.review_sheet(self.pages, self.labels, draws)
        acc = next(it for it in sheet if it['placed_on_page'] == 'ISOPROPYL ALCOHOL and METOPROLOL')
        self.assertEqual(acc['also_listed_on'], ['METOPROLOL'])
        self.assertEqual(sorted(i['name'] for i in acc['active_ingredients']), ['ISOPROPYL ALCOHOL', 'METOPROLOL TARTRATE'])
        self.assertTrue(acc['compare_with'].endswith(f'version={acc["version"]}'))

    def test_pinned_draw(self):
        sheet = kc.load_review_sheet()
        self.assertEqual([it['draw'] for it in sheet['items']], list(range(1, 31)))
        self.assertEqual(sheet['frame_size'], 1168)
        self.assertEqual(len({it['set_id'] for it in sheet['items']}), 30)
        for it in sheet['items']:
            self.assertIsNone(it['verdict'])
            self.assertTrue(it['active_ingredients'])
        # in_kit_part records where the reader first met an ingredient: a kit whose parts repeat a product's ingredient
        # (a starter pack, draws 10, 22 and 27) shows it as found in the product.
        self.assertEqual(sum(1 for it in sheet['items'] if not any(i['in_kit_part'] for i in it['active_ingredients'])), 3)

    def test_result_reproduces(self):
        r = kc.evaluate(kc.load_review_record()['items'])
        self.assertEqual((r['result'], r['counted'], r['errors'], r['not_reviewable_used']), ('pass', 20, 0, 0))

    def test_rule(self):
        items = [{'draw': i, 'verdict': 'match', 'error_kind': None} for i in range(1, 31)]
        self.assertEqual(kc.evaluate(items)['result'], 'pass')
        self.assertAlmostEqual(kc.evaluate(items)['lower_bound_95'], 0.8316, places=3)
        items[4] = {'draw': 5, 'verdict': 'not_reviewable', 'error_kind': None}
        self.assertEqual(kc.evaluate(items)['not_reviewable_used'], 1)
        items[6] = {'draw': 7, 'verdict': 'error', 'error_kind': 'moiety_wrong'}
        r = kc.evaluate(items)
        self.assertEqual((r['result'], r['errors'], r['error_kinds']), ('fail', 1, ['moiety_wrong']))
        items[29] = {'draw': 30, 'verdict': 'error', 'error_kind': 'other'}  # a spare beyond the 20 counted
        self.assertEqual(kc.evaluate(items)['errors'], 1)
        short = [{'draw': i, 'verdict': 'not_reviewable', 'error_kind': None} for i in range(1, 12)] + items[11:]
        self.assertEqual(kc.evaluate(short)['result'], 'incomplete')
        with self.assertRaises(ValueError):
            kc.evaluate([{'draw': 1, 'verdict': 'error', 'error_kind': None}])


if __name__ == '__main__':
    unittest.main()
