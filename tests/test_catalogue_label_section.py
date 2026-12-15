"""A catalogue drug's page shows its label's own sections, verbatim, in place of the AI-written safety and interaction
summaries (decision 0007, amendment; DRUG_PAGES_PLAN.md step 5). Made-up labels in a temporary Marlo data folder."""
import os
import unittest
from unittest import mock

from flask import render_template

from intelligence_store import label_pages as lp
from intelligence_store import label_pages_view as lpv
import test_catalogue_regression_before_drug_pages as reg
import test_label_pages_view as tlv

LINKS = {'lenalidomide': [{'unii': 'TTTTTTTTTT', 'ingredient': 'METOPROLOL TARTRATE'}]}


class CatalogueLabelSection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.env, cls.report = tlv.make_data_dir()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def render(self, label_ref):
        from app.app import app
        from intelligence_store.drug_knowledge import build_drug_knowledge
        report = build_drug_knowledge(reg.synthetic_summary())
        entry = next(e for e in report['entries'] if e['entity_id'] == 'lenalidomide')
        with app.test_request_context('/landscape/drugs/lenalidomide'):
            return render_template('landscape_drug_detail.html', report=report, entry=entry, drug_capability_level=None,
                                   hub=None, label_ref=label_ref, cohorts=[], cohort_id=1, rows=[], filtered_count=0, q='',
                                   page=1, page_count=1)

    def test_label_sections_replace_the_summaries(self):
        from landscape_ui.drug_knowledge_pages import catalogue_label_reference
        with mock.patch.dict(os.environ, self.env), mock.patch.object(lp, 'load_build_report', return_value=self.report), \
                mock.patch.object(lpv, 'catalogue_links', return_value=LINKS):
            ref = catalogue_label_reference('lenalidomide', {'url': 'https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=00000001-0000-0000-0000-000000000000'})
        self.assertTrue(ref['reference_in_release'])
        html = self.render(ref)
        for text in ('The label, verbatim', "the catalogue's reference label, newest version in the release", 'WARNING: EXAMPLE', 'Boxed text.', '7.1 Example', 'Subsection text.',
                     'Taken from the label by script, not reviewed', 'Not in this label: Warnings and precautions',
                     'AI-written safety and interaction summaries this page used to show are retired'):
            self.assertIn(text, html)
        for gone in ('Selected reference-label safety topics', 'Selected interaction and other label references',
                     'Selected curated summary'):
            self.assertNotIn(gone, html)

    def test_without_the_drive_the_page_says_so(self):
        from landscape_ui.drug_knowledge_pages import catalogue_label_reference
        with mock.patch.dict(os.environ, {'MARLO_DATA_DIR': ''}):
            ref = catalogue_label_reference('lenalidomide')
        self.assertIn('unavailable', ref)
        html = self.render(ref)
        self.assertIn('The label data are not available here', html)
        self.assertNotIn('Selected reference-label safety topics', html)


if __name__ == '__main__':
    unittest.main()
