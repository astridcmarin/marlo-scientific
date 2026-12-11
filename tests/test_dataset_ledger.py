"""The dataset ledger: what each model was built from, tuned on or checked against, and which checks were blind."""
import json
import unittest
from datetime import date
from pathlib import Path

from intelligence_store import dataset_ledger as dl

ROOT = Path(__file__).resolve().parents[1]
NOT_CHECKS = ('repository_checkpoint_', 'eligibility_validation_v1_posthoc', 'synthetic_numerical_crosscheck')


class Ledger(unittest.TestCase):
    def setUp(self):
        self.ledger = dl.load_ledger()

    def test_files_plans_and_reports_exist(self):
        for d in self.ledger['datasets'].values():
            for f in d['files']:
                self.assertTrue((ROOT / f).exists(), f)
        for u in self.ledger['uses']:
            for key in ('plan', 'report'):
                if u[key]:
                    self.assertTrue((ROOT / u[key]).exists(), u[key])

    def test_every_check_report_is_listed(self):
        listed = {u['report'] for u in self.ledger['uses'] if u['report']}
        for f in sorted((ROOT / 'docs' / 'verification').glob('*.json')):
            if f.name.startswith(NOT_CHECKS):
                continue
            self.assertIn(f'docs/verification/{f.name}', listed, f'{f.name} has no entry in the dataset ledger')

    def test_blind_checks_were_locked_before_the_values_were_seen(self):
        for u in self.ledger['uses']:
            if u['role'] in dl.BLIND_ROLES:
                plan = json.loads((ROOT / u['plan']).read_text())
                seen = self.ledger['datasets'][u['dataset']]['values_first_seen']
                self.assertLessEqual(date.fromisoformat(plan['recorded_on']), date.fromisoformat(seen), u)

    def test_the_three_blind_checks(self):
        blind = {(u['model'], u['dataset'], u['role']) for u in self.ledger['uses'] if u['role'] in dl.BLIND_ROLES}
        self.assertEqual(blind, {('lenalidomide_hughes_2019', 'bridoux_2016', 'checked_blind_with_deviation'),
                                 ('lenalidomide_kim_2026', 'bridoux_2016', 'checked_blind_with_deviation'),
                                 ('label_exposure_dexamethasone', 'neofordex_epar_studies', 'checked_blind'),
                                 ('eligibility_extractor_v1', 'eligibility_v1_sample', 'checked_blind'),
                                 ('eligibility_extractor_v1_1', 'eligibility_v2_sample', 'checked_blind'),
                                 ('eligibility_extractor_llm_c1', 'eligibility_v2_sample', 'checked_blind'),
                                 ('bortezomib_pk_lignet_2022', 'nct01801436_bortezomib_pk_unread', 'checked_blind'),
                                 ('bortezomib_pbpk_iwasaki_2020_candidate', 'nct01801436_bortezomib_pk_unread', 'checked_blind')})

    def test_reports_that_say_not_blind_are_not_listed_as_blind(self):
        for u in self.ledger['uses']:
            if u['role'] in dl.BLIND_ROLES:
                report = json.loads((ROOT / u['report']).read_text())
                self.assertNotIn('not_blind', str(report.get('classification', '')))


class Gate(unittest.TestCase):
    def test_seen_datasets_refuse_a_blind_check(self):
        for did in ('cc5013_pk001', 'bridoux_2016', 'kim_2026_patients'):
            with self.assertRaises(dl.LedgerError):
                dl.assert_blind_allowed('lenalidomide_renal_pathways_2026', did)

    def test_reserved_before_the_values_were_seen_is_allowed(self):
        # The v2 sample was seen on 12 November (extractor v1.1 scored); the Track C plan was locked on 11 November.
        plan = json.loads((ROOT / 'intelligence_store/data/eligibility_validation_plan_v3.json').read_text())
        self.assertLessEqual(plan['recorded_on'], dl.load_ledger()['datasets']['eligibility_v2_sample']['values_first_seen'])
        self.assertNotIn('eligibility_v2_sample', dl.summary()['unseen_datasets'])
        # A model with no such reservation is refused.
        with self.assertRaises(dl.LedgerError):
            dl.assert_blind_allowed('eligibility_extractor_v2_future', 'eligibility_v2_sample')

    def test_unknown_dataset_must_be_added_first(self):
        with self.assertRaises(dl.LedgerError):
            dl.assert_blind_allowed('lenalidomide_renal_pathways_2026', 'some_new_study')

    def test_plan_declaring_a_blind_check_on_seen_data_is_refused(self):
        plan = {'model': 'lenalidomide_renal_pathways_2026', 'datasets': [{'id': 'bridoux_2016', 'role': 'checked_blind'}]}
        with self.assertRaises(dl.LedgerError):
            dl.validate_plan_datasets(plan)
        plan['datasets'][0]['role'] = 'checked_not_blind'
        self.assertIs(dl.validate_plan_datasets(plan), plan)

    def test_v1_kept_and_v2_only_adds_the_five_labels(self):
        import hashlib
        v1_path = dl.LEDGER_PATH.with_name('dataset_ledger_v1.json')
        self.assertEqual(hashlib.sha256(v1_path.read_bytes()).hexdigest(), dl.LEDGER_V1_SHA256)
        v2_path = dl.LEDGER_PATH.with_name('dataset_ledger_v2.json')
        self.assertEqual(hashlib.sha256(v2_path.read_bytes()).hexdigest(), dl.LEDGER_V2_SHA256)
        v1, v2 = json.loads(v1_path.read_text()), json.loads(v2_path.read_text())
        self.assertEqual(v2['uses'], v1['uses'])
        added = set(v2['datasets']) - set(v1['datasets'])
        self.assertEqual(added, {'kyprolis_label', 'xpovio_label', 'thalomid_label', 'sarclisa_label', 'empliciti_label'})
        self.assertTrue(all(v2['datasets'][d]['values_first_seen'] == '2026-11-04' for d in added))
        self.assertEqual({d: v2['datasets'][d] for d in v1['datasets']}, v1['datasets'])

    def test_v3_only_adds_three_time_course_uses(self):
        v2 = json.loads(dl.LEDGER_PATH.with_name('dataset_ledger_v2.json').read_text())
        v3_path = dl.LEDGER_PATH.with_name('dataset_ledger_v3.json')
        import hashlib
        self.assertEqual(hashlib.sha256(v3_path.read_bytes()).hexdigest(), dl.LEDGER_V3_SHA256)
        v3 = json.loads(v3_path.read_text())
        self.assertEqual(v3['datasets'], v2['datasets'])
        self.assertEqual(v3['uses'][:len(v2['uses'])], v2['uses'])
        added = v3['uses'][len(v2['uses']):]
        self.assertEqual({(u['dataset'], u['role']) for u in added},
                         {('kim_2026_patients', 'built_from'), ('cc5013_pk001', 'checked_not_blind'), ('bridoux_2016', 'checked_not_blind')})
        self.assertTrue(all(u['model'] == 'lenalidomide_body_map_time_course' for u in added))

    def test_v4_adds_the_mass_balance_and_2_0e(self):
        v3 = json.loads(dl.LEDGER_PATH.with_name('dataset_ledger_v3.json').read_text())
        v4 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v4.json'), dl.LEDGER_V4_SHA256)
        self.assertEqual(set(v4['datasets']) - set(v3['datasets']), {'chen_2012_mass_balance'})
        self.assertEqual(v4['uses'][:len(v3['uses'])], v3['uses'])
        added = v4['uses'][len(v3['uses']):]
        self.assertTrue(all(u['report'].endswith('lenalidomide_renal_pathways_check_v3.json') for u in added))
        self.assertFalse(any(u['role'] in dl.BLIND_ROLES for u in added))

    def test_v5_adds_notes_and_one_use(self):
        v4 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v4.json'), dl.LEDGER_V4_SHA256)
        v5 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v5.json'), dl.LEDGER_V5_SHA256)
        self.assertEqual(v5['datasets'], v4['datasets'])
        self.assertEqual(set(v5['roles']), set(v4['roles']))
        strip = lambda u: {k: v for k, v in u.items() if k != 'note'}
        self.assertEqual([strip(u) for u in v5['uses'][:len(v4['uses'])]], v4['uses'])
        self.assertEqual([(u['model'], u['dataset'], u['role']) for u in v5['uses'][len(v4['uses']):]],
                         [('lenalidomide_exposure_safety_2016', 'cc5013_pk001', 'built_from')])
        self.assertTrue(all('largely known' in u['note'] for u in v5['uses'] if u['role'] == 'checked_blind_with_deviation'))

    def test_v6_adds_two_track_c_uses(self):
        v5 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v5.json'), dl.LEDGER_V5_SHA256)
        v6 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v6.json'), dl.LEDGER_V6_SHA256)
        self.assertEqual(v6['datasets'], v5['datasets'])
        self.assertEqual(v6['uses'][:len(v5['uses'])], v5['uses'])
        self.assertEqual([(u['model'], u['dataset'], u['role']) for u in v6['uses'][len(v5['uses']):]],
                         [('eligibility_extractor_llm_c1', 'eligibility_v1_sample', 'tuned_on'),
                          ('eligibility_extractor_llm_c1', 'eligibility_v2_sample', 'reserved_for_blind_check')])

    def test_v7_adds_four_acceptance_rule_v2_uses(self):
        v6 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v6.json'), dl.LEDGER_V6_SHA256)
        v7 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v7.json'), dl.LEDGER_V7_SHA256)
        self.assertEqual(v7['datasets'], v6['datasets'])
        self.assertEqual(v7['uses'][:len(v6['uses'])], v6['uses'])
        added = v7['uses'][len(v6['uses']):]
        self.assertEqual({(u['model'], u['dataset'], u['role']) for u in added},
                         {(m, d, 'checked_not_blind') for m in ('lenalidomide_hughes_2019', 'lenalidomide_kim_2026')
                          for d in ('cc5013_pk001', 'bridoux_2016')})

    def test_v8_records_the_blind_eligibility_v2_check(self):
        v8 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v8.json'), dl.LEDGER_V8_SHA256)
        use = next(u for u in v8['uses'] if (u['model'], u['dataset']) == ('eligibility_extractor_v1_1', 'eligibility_v2_sample'))
        self.assertEqual((use['role'], use['report']), ('checked_blind', 'docs/verification/eligibility_validation_v2.json'))
        llm = next(u for u in v8['uses'] if (u['model'], u['dataset']) == ('eligibility_extractor_llm_c1', 'eligibility_v2_sample'))
        self.assertEqual(llm['role'], 'reserved_for_blind_check')

    def test_v9_records_the_blind_track_c_check(self):
        llm = next(u for u in dl.load_ledger()['uses'] if (u['model'], u['dataset']) == ('eligibility_extractor_llm_c1', 'eligibility_v2_sample'))
        self.assertEqual((llm['role'], llm['report']), ('checked_blind', 'docs/verification/eligibility_validation_llm_c1.json'))

    def test_v13_adds_six_unread_sources_and_nothing_else(self):
        v12 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v12.json'), dl.LEDGER_V12_SHA256)
        v13 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v13.json'), dl.LEDGER_V13_SHA256)
        self.assertEqual(v13['ledger_version'], 'dataset-ledger-v13.0')
        self.assertEqual(v13['uses'], v12['uses'])
        self.assertEqual({d: v13['datasets'][d] for d in v12['datasets']}, v12['datasets'])
        added = set(v13['datasets']) - set(v12['datasets'])
        self.assertEqual(added, {'badros_2013_carfilzomib_renal', 'quach_2017_carfilzomib_esrd', 'dimopoulos_2021_icaria_renal',
                                 'sarclisa_epar_2020', 'nct04256707_selinexor_hepatic',
                                 'zhang_mager_2020_bortezomib_er_supplement'})
        for d in added:
            entry = v13['datasets'][d]
            self.assertIsNone(entry['values_first_seen'], d)
            self.assertEqual(entry['files'], [], d)
            self.assertEqual(len(entry['source_files']), 1, d)
            self.assertRegex(entry['source_files'][0]['sha256'], r'^[0-9a-f]{64}$')
            self.assertTrue(entry['seen_note'], d)
            self.assertIn(d, dl.summary()['unseen_datasets'])

    def test_v14_adds_the_two_acceptance_rule_uses_and_nothing_else(self):
        v13 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v13.json'), dl.LEDGER_V13_SHA256)
        v14 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v14.json'), dl.LEDGER_V14_SHA256)
        self.assertEqual(v14['datasets'], v13['datasets'])
        self.assertEqual(v14['uses'][:len(v13['uses'])], v13['uses'])
        added = v14['uses'][len(v13['uses']):]
        self.assertEqual({(u['model'], u['dataset'], u['role']) for u in added},
                         {('ixazomib_pk_gupta_2017', 'ixazomib_impairment_studies', 'checked_not_blind'),
                          ('daratumumab_pk_luo_2021', 'clemens_2017_gen501_sirius', 'checked_not_blind')})
        self.assertTrue(all(u['report'] == 'docs/verification/acceptance_rule_v2_gupta_luo_v1.json' for u in added))

    def test_v15_adds_the_ninlaro_label_as_seen_and_nothing_else(self):
        v14 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v14.json'), dl.LEDGER_V14_SHA256)
        v15 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v15.json'), dl.LEDGER_V15_SHA256)
        self.assertEqual(v15['ledger_version'], 'dataset-ledger-v15.0')
        self.assertEqual(v15['uses'], v14['uses'])
        self.assertEqual({d: v15['datasets'][d] for d in v14['datasets']}, v14['datasets'])
        self.assertEqual(set(v15['datasets']) - set(v14['datasets']), {'ninlaro_label'})
        label = v15['datasets']['ninlaro_label']
        self.assertEqual(label['values_first_seen'], '2026-10-31')       # the 2024 label behind the extract
        self.assertTrue(dl.is_seen('ninlaro_label'))
        for f in label['files']:
            self.assertTrue((dl.ROOT / f).exists(), f)
        self.assertEqual(v15['supersedes']['sha256'], dl.LEDGER_V14_SHA256)

    def test_v16_adds_the_round_two_uses_only_and_they_are_not_blind(self):
        v15 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v15.json'), dl.LEDGER_V15_SHA256)
        v16 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v16.json'), dl.LEDGER_V16_SHA256)
        self.assertEqual(v16['datasets'], v15['datasets'])
        self.assertEqual(v16['uses'][:-2], v15['uses'])
        added = v16['uses'][-2:]
        self.assertEqual({u['model'] for u in added}, {'eligibility_extractor_v1_1', 'eligibility_extractor_llm_c1'})
        self.assertTrue(all(u['role'] == 'checked_not_blind' and u['dataset'] == 'eligibility_v2_sample'
                            and u['report'] == 'docs/verification/eligibility_second_annotation_v2.json'
                            and u['plan'] == 'intelligence_store/data/eligibility_second_annotation_plan_v2_1.json' for u in added))
        self.assertEqual(v16['supersedes']['sha256'], dl.LEDGER_V15_SHA256)

    def test_v17_adds_the_carfilzomib_label_use_and_leaves_badros_and_quach_unread(self):
        v16 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v16.json'), dl.LEDGER_V16_SHA256)
        v17 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v17.json'), dl.LEDGER_V17_SHA256)
        self.assertEqual(v17['datasets'], v16['datasets'])
        self.assertEqual(v17['uses'][:-1], v16['uses'])
        u = v17['uses'][-1]
        self.assertEqual((u['model'], u['dataset'], u['role']), ('label_exposure_carfilzomib', 'kyprolis_label', 'built_from'))
        for d in ('badros_2013_carfilzomib_renal', 'quach_2017_carfilzomib_esrd'):
            self.assertFalse(any(x['dataset'] == d for x in v17['uses']), d)

    def test_v18_records_the_quach_snippet_and_keeps_its_values_unread(self):
        v17 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v17.json'), dl.LEDGER_V17_SHA256)
        v18 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v18.json'), dl.LEDGER_V18_SHA256)
        self.assertEqual(v18['uses'], v17['uses'])
        changed = {k for k in v18['datasets'] if v18['datasets'][k] != v17['datasets'][k]}
        self.assertEqual(changed, {'quach_2017_carfilzomib_esrd'})
        q = v18['datasets']['quach_2017_carfilzomib_esrd']
        self.assertIsNone(q['values_first_seen'])
        self.assertTrue(q['seen_note'].startswith(v17['datasets']['quach_2017_carfilzomib_esrd']['seen_note']))
        self.assertIn('may not use the direction', q['seen_note'])

    def test_v19_registers_nct01801436_as_partly_seen(self):
        v18 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v18.json'), dl.LEDGER_V18_SHA256)
        v19 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v19.json'), dl.LEDGER_V19_SHA256)
        self.assertEqual(v19['uses'], v18['uses'])
        self.assertEqual({k: v for k, v in v19['datasets'].items() if k in v18['datasets']}, v18['datasets'])
        self.assertEqual(set(v19['datasets']) - set(v18['datasets']), {'nct01801436_bortezomib_pk'})
        self.assertTrue(dl.is_seen('nct01801436_bortezomib_pk'))

    def test_v20_registers_four_documents_held_unread(self):
        v19 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v19.json'), dl.LEDGER_V19_SHA256)
        v20 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v20.json'), dl.LEDGER_V20_SHA256)
        self.assertEqual(v20['uses'], v19['uses'])
        added = set(v20['datasets']) - set(v19['datasets'])
        self.assertEqual(added, {'fda_2012_kyprolis_clinpharm_review', 'fda_2025_kyprolis_s036_review',
                                 'pmda_2016_kyprolis_review', 'zhang_mager_2015_bortezomib_mouse_pbpk'})
        for k in added:
            d = v20['datasets'][k]
            self.assertIsNone(d['values_first_seen'], k)
            self.assertFalse(dl.is_seen(k), k)
            self.assertEqual(len(d['source_files']), 1, k)

    def test_v24_records_the_kit_check_only(self):
        v23 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v23.json'), dl.LEDGER_V23_SHA256)
        v24 = dl.load_ledger()
        self.assertEqual(v24['supersedes']['sha256'], dl.LEDGER_V23_SHA256)
        self.assertEqual(v24['uses'][:-1], v23['uses'])
        added = v24['uses'][-1]
        self.assertEqual((added['model'], added['dataset'], added['role']),
                         ('spl_ingredients_reader_v2', 'dailymed_rx_kits_drawn_30', 'checked_not_blind'))
        self.assertEqual(set(v24['datasets']) - set(v23['datasets']), {'dailymed_rx_kits_drawn_30'})
        self.assertTrue(all(v24['datasets'][k] == v23['datasets'][k] for k in v23['datasets']))

    def test_v23_records_the_label_pilot_only(self):
        v22 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v22.json'), dl.LEDGER_V22_SHA256)
        v23 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v23.json'), dl.LEDGER_V23_SHA256)
        self.assertEqual(v23['supersedes']['sha256'], dl.LEDGER_V22_SHA256)
        self.assertEqual(v23['uses'][:-2], v22['uses'])
        self.assertEqual({(u['model'], u['dataset'], u['role']) for u in v23['uses'][-2:]},
                         {('spl_label_reader_v1', 'ninlaro_label', 'tuned_on'),
                          ('spl_label_reader_v1', 'dailymed_label_pilot_50', 'checked_not_blind')})
        self.assertEqual(set(v23['datasets']) - set(v22['datasets']), {'dailymed_label_pilot_50'})
        self.assertTrue(all(v23['datasets'][k] == v22['datasets'][k] for k in v22['datasets']))

    def test_v22_records_the_blind_nct01801436_check_only(self):
        v21 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v21.json'), dl.LEDGER_V21_SHA256)
        v22 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v22.json'), dl.LEDGER_V22_SHA256)
        self.assertEqual(v22['supersedes']['sha256'], dl.LEDGER_V21_SHA256)
        self.assertEqual(v22['uses'][:-2], v21['uses'])
        self.assertEqual({(u['model'], u['role']) for u in v22['uses'][-2:]},
                         {('bortezomib_pk_lignet_2022', 'checked_blind'), ('bortezomib_pbpk_iwasaki_2020_candidate', 'checked_blind')})
        self.assertEqual(set(v22['datasets']), set(v21['datasets']))
        changed = {k for k in v22['datasets'] if v22['datasets'][k] != v21['datasets'][k]}
        self.assertEqual(changed, {'nct01801436_bortezomib_pk_unread'})
        self.assertEqual(v22['datasets']['nct01801436_bortezomib_pk_unread']['values_first_seen'], '2026-11-20')

    def test_v21_holds_nct01801436_and_keeps_its_unread_values_separate(self):
        v20 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v20.json'), dl.LEDGER_V20_SHA256)
        v21 = dl.load_ledger(dl.LEDGER_PATH.with_name('dataset_ledger_v21.json'), dl.LEDGER_V21_SHA256)
        self.assertEqual(v21['uses'], v20['uses'])
        self.assertEqual(set(v21['datasets']) - set(v20['datasets']), {'nct01801436_bortezomib_pk_unread'})
        self.assertTrue(dl.is_seen('nct01801436_bortezomib_pk', v21))
        self.assertFalse(dl.is_seen('nct01801436_bortezomib_pk_unread', v21))
        unread = v21['datasets']['nct01801436_bortezomib_pk_unread']
        self.assertIn('Day 1 systemic clearance', unread['seen_note'])
        self.assertIn('Day 1 AUC to infinity', unread['seen_note'])
        self.assertEqual(unread['source_files'], v21['datasets']['nct01801436_bortezomib_pk']['source_files'])

    def test_sources_whose_conclusion_was_read_say_what_a_blind_check_may_not_use(self):
        datasets = dl.load_ledger()['datasets']
        for d in ('badros_2013_carfilzomib_renal', 'dimopoulos_2021_icaria_renal', 'sarclisa_epar_2020'):
            self.assertIn('never the direction' if d != 'sarclisa_epar_2020' else 'not the direction',
                          datasets[d]['seen_note'], d)

    def test_changed_ledger_is_refused(self):
        with self.assertRaises(dl.LedgerError):
            dl.load_ledger(sha256='0' * 64)


if __name__ == '__main__':
    unittest.main()
