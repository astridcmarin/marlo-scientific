"""Pins the current trial-to-drug matching (method drug-aliases-v1.2) before combination-name splitting is added beside
it (decision 0010). The names are fixed and made up into a synthetic cohort; the NCT numbers are invented.

Splitting is to be a new method version. This test must keep passing unchanged: names matched today stay matched the
same way, and today's output for every name below stays byte-for-byte the same.
"""
import unittest

from intelligence_store.drug_aliases import ALIAS_METHOD_VERSION, reconcile_drug_aliases
from intelligence_store.regulatory import digest

NAMES = [
    'Lenalidomide', '  LENALIDOMIDE ', 'Revlimid', 'CC-5013',           # catalogue alias, spacing and case, reviewed name
    'Thalidomide', 'Transplant 1 and 2 Thalidomide',                     # reviewed mapping to a drug outside the catalogue
    'Lenalidomide and Dexamethasone', 'Bortezomib + Dexamethasone',      # combinations written as one name
    'lenalidomide, bortezomib, dexamethasone', 'Dara-VRd',               # combination list; regimen abbreviation
    'SNS01-T', 'BI-505',                                                 # investigational codes
    'anti-BCMA CAR-T', 'Autologous stem cell transplantation',          # cell therapy; procedure
    'Dexamethasone', 'dexamethasone 40 mg',                              # alias; dose in the name
]


def synthetic_summary():
    rows = [{'label': n, 'count': 1, 'nct_ids': [f'NCT9{i:07d}']} for i, n in enumerate(NAMES, 1)]
    return {'groups': {'drug_intervention': rows}}


def outcome(result):
    return {g['key']: (g['mapping_status'], g['label'], g['count']) for g in result['groups']}


# Recorded 15 December 2026 on main at f941764 (method drug-aliases-v1.2, catalogue v2, formatting mappings v1).
PINNED_OUTCOME = {
    'catalog:lenalidomide': ('source-backed', 'Lenalidomide', 4),
    'reviewed:thalidomide': ('reviewed-mapping', 'thalidomide', 2),
    'catalog:dexamethasone': ('source-backed', 'Dexamethasone', 1),
    'unmapped:autologous stem cell transplantation': ('unmapped', 'Autologous stem cell transplantation', 1),
    'unmapped:bi-505': ('unmapped', 'BI-505', 1),
    'unmapped:bortezomib + dexamethasone': ('unmapped', 'Bortezomib + Dexamethasone', 1),
    'unmapped:dara-vrd': ('unmapped', 'Dara-VRd', 1),
    'unmapped:lenalidomide and dexamethasone': ('unmapped', 'Lenalidomide and Dexamethasone', 1),
    'unmapped:sns01-t': ('unmapped', 'SNS01-T', 1),
    'unmapped:anti-bcma car-t': ('unmapped', 'anti-BCMA CAR-T', 1),
    'unmapped:dexamethasone 40 mg': ('unmapped', 'dexamethasone 40 mg', 1),
    'unmapped:lenalidomide, bortezomib, dexamethasone': ('unmapped', 'lenalidomide, bortezomib, dexamethasone', 1),
}
PINNED_RESULT_SHA256 = '8b745839329e9783e425b424f9c828bc21bc43ee2449170bef819b4122187817'


class AliasMatchingRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = reconcile_drug_aliases(synthetic_summary())

    def test_method_version(self):
        self.assertEqual(ALIAS_METHOD_VERSION, 'drug-aliases-v1.2')

    def test_outcome_per_name(self):
        self.assertEqual(outcome(self.result), PINNED_OUTCOME)

    def test_whole_result(self):
        self.assertEqual(digest({k: v for k, v in self.result.items() if k != 'catalog_entries'}), PINNED_RESULT_SHA256)


if __name__ == '__main__':
    unittest.main()
