"""Combination-name splitting (decision 0010) and its check, on made-up names and a made-up vocabulary.

No cohort data and no label data are used here; the method's behaviour on the real cohort is the check's subject.
"""
import unittest

from intelligence_store import name_splitting as ns
from intelligence_store import name_splitting_check as nc

ALIASES = {'alias_index': {'lenalidomide': {'id': 'lenalidomide', 'canonical_name': 'Lenalidomide'},
                           'revlimid': {'id': 'lenalidomide', 'canonical_name': 'Lenalidomide'},
                           'dexamethasone': {'id': 'dexamethasone', 'canonical_name': 'Dexamethasone'}}}
REVIEWED = {'mapping_index': {'velcade': {'entity_id': 'bortezomib', 'canonical_name': 'Bortezomib'},
                              'transplant 1 and 2 thalidomide': {'entity_id': 'thalidomide', 'canonical_name': 'Thalidomide'}}}
TERMS = {'prednisone': ['P1'], 'hydrocodone': ['H1'], 'hydrocodone bitartrate': ['H1'], 'acetaminophen': ['A1'],
         'dexamethasone': ['D1', 'D2'], 'lenalidomide': ['L1']}
COMBOS = {'A1+H1'}


def reconciled(names, mapped=()):
    groups = []
    for i, n in enumerate(names, 1):
        status = 'source-backed' if n in mapped else 'unmapped'
        groups.append({'key': ns.name_key(n), 'label': n, 'nct_ids': [f'NCT9{i:07d}'], 'mapping_status': status})
    return {'groups': groups}


class SplittingTests(unittest.TestCase):
    def setUp(self):
        self.vocab = ns.vocabulary(ALIASES, REVIEWED, TERMS)

    def test_separators(self):
        self.assertEqual(ns.split_name('Lenalidomide and Dexamethasone'), ['Lenalidomide', 'Dexamethasone'])
        self.assertEqual(ns.split_name('A+B / C; D, E & F plus G with H'), list('ABCDEFGH'))
        self.assertEqual(ns.split_name('Brand-X'), ['Brand-X'])
        self.assertEqual(ns.split_name('Sandostatin'), ['Sandostatin'])  # "and" only as a whole word
        self.assertEqual(ns.split_name('fludarabine/ melphalan'), ['fludarabine', 'melphalan'])

    def test_precedence_catalogue_then_reviewed_then_label(self):
        self.assertEqual(self.vocab['dexamethasone']['kind'], 'catalog')
        self.assertEqual(self.vocab['velcade']['kind'], 'reviewed')
        self.assertEqual(self.vocab['prednisone'], {'kind': 'label', 'pages': ['P1']})

    def test_every_part_must_match_and_matched_names_are_untouched(self):
        names = ['Lenalidomide and Dexamethasone', 'Velcade/Prednisone', 'Lenalidomide + steroid', 'SNS01-T',
                 'anti-BCMA/CD3', 'Transplant 1 and 2 Thalidomide', 'Revlimid']
        r = ns.split_matches(reconciled(names, mapped=('Transplant 1 and 2 Thalidomide', 'Revlimid')), self.vocab, TERMS, COMBOS)
        status = {x['label']: x['status'] for x in r['names']}
        self.assertEqual(status, {'Lenalidomide and Dexamethasone': 'split-matched', 'Velcade/Prednisone': 'split-matched',
                                  'Lenalidomide + steroid': 'partly-matched'})
        self.assertEqual((r['studies_unmatched_before'], r['studies_gained'], r['studies_unmatched_after']), (5, 2, 3))
        velcade = next(x for x in r['names'] if x['label'] == 'Velcade/Prednisone')
        self.assertEqual([p['target']['kind'] for p in velcade['parts']], ['reviewed', 'label'])

    def test_fixed_combination_page(self):
        r = ns.split_matches(reconciled(['Hydrocodone/Acetaminophen', 'Prednisone and Acetaminophen']), self.vocab, TERMS, COMBOS)
        combos = {x['label']: x['combination_pages'] for x in r['names']}
        self.assertEqual(combos, {'Hydrocodone/Acetaminophen': ['A1+H1'], 'Prednisone and Acetaminophen': []})

    def test_report_is_deterministic(self):
        a = ns.split_matches(reconciled(['Lenalidomide and Dexamethasone']), self.vocab, TERMS, COMBOS)
        b = ns.split_matches(reconciled(['Lenalidomide and Dexamethasone']), self.vocab, TERMS, COMBOS)
        self.assertEqual(a['report_sha256'], b['report_sha256'])


class CheckTests(unittest.TestCase):
    def test_plan_is_locked_with_the_module_constants(self):
        plan = nc.load_plan()
        self.assertEqual(plan['status'], 'locked_before_computation')
        self.assertIn('seed 20261215: 90 parts', plan['draw'])
        self.assertIn('at most 2 of the 80 counted parts', plan['rule'])
        self.assertEqual(plan['method']['separators'], list(ns.SEPARATORS))
        self.assertEqual((nc.SEED, nc.N_REVIEW, nc.N_SPARE, nc.MAX_ERRORS), (20261215, 80, 10, 2))

    def test_frame_draw_and_sheet(self):
        vocab = ns.vocabulary(ALIASES, REVIEWED, TERMS)
        r = ns.split_matches(reconciled(['Lenalidomide and Dexamethasone', 'Velcade/Prednisone/Dexamethasone']), vocab, TERMS, COMBOS)
        self.assertEqual(len(ns.part_frame(r)), 5)
        with self.assertRaises(ValueError):
            nc.review_sheet(r, {})
        sheet = nc.review_sheet(r, {'P1': 'PREDNISONE'}, n=5)
        self.assertEqual(sheet, nc.review_sheet(r, {'P1': 'PREDNISONE'}, n=5))
        pred = next(it for it in sheet if it['part'] == 'Prednisone')
        self.assertEqual(pred['linked_to'], {'kind': 'label', 'pages': ['PREDNISONE']})
        self.assertEqual(pred['all_parts'], ['Velcade', 'Prednisone', 'Dexamethasone'])

    def test_rule(self):
        items = [{'draw': i, 'verdict': 'match', 'error_kind': None} for i in range(1, 91)]
        self.assertEqual(nc.evaluate(items)['result'], 'pass')
        for d in (3, 9):
            items[d - 1] = {'draw': d, 'verdict': 'error', 'error_kind': 'wrong_drug'}
        r = nc.evaluate(items)
        self.assertEqual((r['result'], r['errors']), ('pass', 2))
        self.assertAlmostEqual(r['lower_bound_95'], 0.9126, places=3)
        items[20] = {'draw': 21, 'verdict': 'error', 'error_kind': 'split_broke_a_name'}
        self.assertEqual(nc.evaluate(items)['result'], 'fail')
        items[85] = {'draw': 86, 'verdict': 'error', 'error_kind': 'other'}  # a spare beyond the 80 counted
        self.assertEqual(nc.evaluate(items)['errors'], 3)
        short = [{'draw': i, 'verdict': 'not_reviewable', 'error_kind': None} for i in range(1, 12)] + items[11:]
        self.assertEqual(nc.evaluate(short)['result'], 'incomplete')
        with self.assertRaises(ValueError):
            nc.evaluate([{'draw': 1, 'verdict': 'error', 'error_kind': None}])





class RunScriptOnMadeUpData(unittest.TestCase):
    """The run script end to end, on a made-up cohort and the made-up label pages of test_label_pages_view."""

    def test_script(self):
        import importlib.util
        import json
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock
        import intelligence_store.summaries as summaries
        from intelligence_store import label_pages as lp
        import test_label_pages_view as tlv
        tmp, env, report = tlv.make_data_dir()
        self.addCleanup(tmp.cleanup)
        names = ['Lenalidomide and Dexamethasone', 'Metoprolol Tartrate with Revlimid',
                 'Metoprolol Tartrate / Hydrochlorothiazide', 'Revlimid', 'SNS01-T']
        rows = [{'label': n, 'count': 1, 'nct_ids': [f'NCT9{i:07d}']} for i, n in enumerate(names, 1)]
        fake = {'cohort': {'id': 1, 'condition': 'Synthetic', 'scope': 'drug-biologic'}, 'groups': {'drug_intervention': rows}}
        spec = importlib.util.spec_from_file_location(
            'name_splitting_check_run', Path(__file__).resolve().parent.parent / 'scripts' / 'name_splitting_check_run.py')
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        out = Path(tempfile.mkdtemp()) / 'out'
        with mock.patch.dict(os.environ, env), mock.patch.object(lp, 'load_build_report', return_value=report), \
                mock.patch.object(summaries, 'summarize_cohort', return_value=fake), \
                mock.patch.object(nc, 'N_REVIEW', 3), mock.patch.object(nc, 'N_SPARE', 1):
            run.main(out)
            with self.assertRaises(SystemExit):
                run.main(out)  # nothing is overwritten
        r = json.loads((out / 'trial_name_splitting_report_v1.json').read_text())
        sheet = json.loads((out / 'trial_name_splitting_review_sheet_v1.json').read_text())
        status = {x['label']: x['status'] for x in r['names']}
        # The made-up label data have no single hydrochlorothiazide page, so that part has no label term.
        self.assertEqual(status, {'Lenalidomide and Dexamethasone': 'split-matched',
                                  'Metoprolol Tartrate with Revlimid': 'split-matched',
                                  'Metoprolol Tartrate / Hydrochlorothiazide': 'partly-matched'})
        mixed = next(x for x in r['names'] if x['label'] == 'Metoprolol Tartrate with Revlimid')
        self.assertEqual([p['target']['kind'] for p in mixed['parts']], ['label', 'catalog'])
        self.assertEqual(r['page_titles'], {'TTTTTTTTTT': 'METOPROLOL TARTRATE'})
        self.assertEqual((sheet['plan_sha256'], sheet['frame_size'], len(sheet['items'])), (nc.PLAN_SHA256, 4, 4))
        self.assertEqual((r['studies_unmatched_before'], r['studies_gained']), (4, 2))


if __name__ == '__main__':
    unittest.main()
