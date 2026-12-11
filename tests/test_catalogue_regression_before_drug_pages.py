"""Pins the ten catalogue drugs' data before the drug pages replace their AI-written summaries (DRUG_PAGES_PLAN.md, step 1).

The drug pages step changes what the catalogue pages show, not what the catalogues hold: aliases, mechanism annotations,
safety and interaction references, and the drug knowledge report built from them must stay exactly as pinned here. Values
that feed calculations come from their own pinned data files and loaders, which have their own tests. A deliberate change to
a catalogue is a new catalogue version with a new pin here, recorded in the change's commit.
"""
import unittest

from intelligence_store.drug_aliases import load_alias_catalog
from intelligence_store.drug_knowledge import build_drug_knowledge
from intelligence_store.regulatory import digest

# Synthetic summary: invented NCT numbers, real catalogue names, one unmapped name.
NAMES = {'NCT90000001': ['Lenalidomide', 'Dexamethasone'], 'NCT90000002': ['Bortezomib', 'Invented compound X'],
         'NCT90000003': ['Revlimid', 'Daratumumab'], 'NCT90000004': ['Carfilzomib', 'Pomalidomide', 'Ixazomib']}

CATALOGUE_IDS = ['bortezomib', 'carfilzomib', 'cyclophosphamide', 'daratumumab', 'dexamethasone', 'fludarabine',
                 'ixazomib', 'lenalidomide', 'melphalan', 'pomalidomide']

# Recorded 11 December 2026 from the catalogues on batch-30 (commit 219d7d3).
PINNED_REPORT_SHA256 = '44c6e21a4c73d3ec2eb6f2672bff0380a1ced4da21eca0015736a6c49e1c3761'
PINNED_ENTRY_SHA256 = {
    'bortezomib': 'b5bcbb936c88ed7d507aa07da3e69e25a1ee3fe8edf081fec3072f0c54cae886',
    'carfilzomib': 'f39d023a4e4939fa9f886db121c9b33ede424b46220aeac47f89b925997a4531',
    'cyclophosphamide': 'a6a1301ce56fd2db43945d681187e5560cc1c79840aa346a12c9f33a3aa7e9fd',
    'daratumumab': '7e201f90702492cc638d44ec0b7ac56ed7f261b1cd2364d41fbd5e0e363d8b78',
    'dexamethasone': '606651f30128e87c98693105c96a111d93467a3cd0ff85ad1c98abc0da2c17d5',
    'fludarabine': '2137507ecc7a82c1de1c26394cff63c8c34e8e0c549c33ee6adee2b61c53ff19',
    'ixazomib': '4b403c0f09bee10300f565c43aee519fbf066499525d3c7d3c565cf9d4e8f1b6',
    'lenalidomide': '4e07d7597e1d6341a7ca624b9a202a9448887b0212d64ac8ce110557688b75d5',
    'melphalan': '4037f74953e1e9f797915971b7176b287ea26de2626af49b7067b9288b95d40f',
    'pomalidomide': '23007454e20fd84f16627b988a6bb657c69e2c74bab4b8a4a92812b70105ec66',
}


def synthetic_summary():
    rows = {}
    for nct, names in NAMES.items():
        for name in names:
            rows.setdefault(name, []).append(nct)
    return {'cohort': {'id': 0, 'label': 'synthetic regression cohort'},
            'evidence': {nct: {'snapshot_id': i, 'retrieved_at_utc': '2026-01-01T00:00:00Z'}
                         for i, nct in enumerate(NAMES, 1)},
            'metrics': {'recruiting_trials': {'nct_ids': ['NCT90000001']}, 'total_trials': {'nct_ids': sorted(NAMES)}},
            'groups': {'drug_intervention': [{'label': n, 'count': len(v), 'nct_ids': v} for n, v in sorted(rows.items())]}}


def entry_digests(report):
    keep = ('entity_id', 'label', 'curated_aliases', 'source', 'annotation', 'safety', 'interactions')
    return {e['entity_id']: digest({k: e[k] for k in keep}) for e in report['entries']}


class CatalogueRegressionBeforeDrugPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_drug_knowledge(synthetic_summary())

    def test_the_ten_catalogue_drugs(self):
        self.assertEqual(sorted(e['id'] for e in load_alias_catalog()['entries']), CATALOGUE_IDS)

    def test_each_entry_is_unchanged(self):
        self.assertEqual(entry_digests(self.report), PINNED_ENTRY_SHA256)

    def test_report_is_unchanged(self):
        self.assertEqual(self.report['report_sha256'], PINNED_REPORT_SHA256)

    def test_synthetic_matches(self):
        counts = {e['entity_id']: e['count'] for e in self.report['entries']}
        self.assertEqual(counts['lenalidomide'], 2)
        self.assertEqual(counts['bortezomib'], 1)
        self.assertEqual(self.report['coverage']['unmapped_group_count'], 1)


if __name__ == '__main__':
    unittest.main()
