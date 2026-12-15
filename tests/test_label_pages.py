"""Drug pages: ingredient pass (spl-ingredients-v2) and page index, on made-up labels (DRUG_PAGES_PLAN.md).

No DailyMed file is used. The labels cover a salt with its moiety stated, a second salt of the same moiety, a
fixed combination, a kit whose active ingredients sit only in its parts, a label with no active ingredient, a label
with no moiety stated, two versions of one set ID, and every page group.
"""
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from intelligence_store import label_pages as lp
from intelligence_store import label_release as lr
from test_label_pilot import make_zip

MOIETY = '<activeMoiety><activeMoiety><code code="{mu}" codeSystem="2.16.840.1.113883.4.9"/><name>{mn}</name></activeMoiety></activeMoiety>'


def ing(unii, name, moiety=None, cls='ACTIB'):
    m = MOIETY.format(mu=moiety[0], mn=moiety[1]) if moiety else ''
    return (f'<ingredient classCode="{cls}"><ingredientSubstance><code code="{unii}" codeSystem="2.16.840.1.113883.4.9"/>'
            f'<name>{name}</name>{m}</ingredientSubstance></ingredient>')


def spl(set_id, version=1, effective='20260101', category='NDA', application='NDA000001', ingredients=(), parts=(),
        labeller='Example Pharma Inc.', extra_sections=''):
    part_xml = ''.join(f'<part><quantity/><partProduct><name>Part</name>{"".join(p)}</partProduct></part>' for p in parts)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<document xmlns="urn:hl7-org:v3">
  <id root="AAAAAAAA-0000-0000-0000-{version:012d}"/>
  <code code="34391-3" codeSystem="2.16.840.1.113883.6.1" displayName="HUMAN PRESCRIPTION DRUG LABEL"/>
  <title>Example label</title>
  <effectiveTime value="{effective}"/>
  <setId root="{set_id.upper()}"/>
  <versionNumber value="{version}"/>
  <author><assignedEntity><representedOrganization><name>{labeller}</name></representedOrganization></assignedEntity></author>
  <component><structuredBody>
    <component><section>
      <code code="48780-1" codeSystem="2.16.840.1.113883.6.1" displayName="SPL PRODUCT DATA ELEMENTS SECTION"/>
      <subject><manufacturedProduct><manufacturedProduct><name>Example</name>
        {"".join(ingredients)}{ing("BBBBBBBBBB", "LACTOSE", cls="IACT")}{part_xml}
      </manufacturedProduct>
      <subjectOf><approval><id extension="{application}" root="2.16.840.1.113883.3.150"/>
        <code code="C73594" codeSystem="2.16.840.1.113883.3.26.1.1" displayName="{category}"/></approval></subjectOf>
      </manufacturedProduct></subject>
    </section></component>
    <component><section><code code="34067-9" codeSystem="2.16.840.1.113883.6.1"/><title>1 INDICATIONS</title>
      <text><paragraph>Text.</paragraph></text></section></component>{extra_sections}
  </structuredBody></component>
</document>'''.encode('utf-8')


def sid(i):
    return f'{i:08d}-0000-0000-0000-000000000000'


METO = ('MMMMMMMMMM', 'METOPROLOL')
BOXED_AND_INTERACTIONS = '''
    <component><section><code code="34073-7" codeSystem="2.16.840.1.113883.6.1"/><title>7 DRUG INTERACTIONS</title>
      <text><paragraph>Interaction text.</paragraph></text>
      <component><section><code code="42229-5" codeSystem="2.16.840.1.113883.6.1"/><title>7.1 Example</title>
        <text><paragraph>Subsection text.</paragraph></text></section></component></section></component>
    <component><section><code code="34066-1" codeSystem="2.16.840.1.113883.6.1"/><title>WARNING: EXAMPLE</title>
      <text><paragraph>Boxed text.</paragraph></text></section></component>'''
LABELS = [
    # metoprolol tartrate, brand, application NDA000010, older label
    spl(sid(1), effective='20240101', application='NDA000010', ingredients=[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO)],
        extra_sections=BOXED_AND_INTERACTIONS),
    # metoprolol succinate, brand, application NDA000020, newer label
    spl(sid(2), effective='20260301', application='NDA000020', ingredients=[ing('SSSSSSSSSS', 'METOPROLOL SUCCINATE', METO)]),
    # metoprolol tartrate generic, two versions in the release (v1 older, v2 newer)
    spl(sid(3), version=1, effective='20250101', category='ANDA', application='ANDA000030',
        ingredients=[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO)]),
    spl(sid(3), version=2, effective='20260101', category='ANDA', application='ANDA000030',
        ingredients=[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO)]),
    # authorised generic and an unapproved label of the same moiety
    spl(sid(4), category='NDA AUTHORIZED GENERIC', application='NDA000010',
        ingredients=[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO)]),
    spl(sid(5), category='UNAPPROVED DRUG OTHER', application='',
        ingredients=[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO)]),
    # fixed combination: metoprolol tartrate and hydrochlorothiazide (moiety stated as itself)
    spl(sid(6), category='ANDA', application='ANDA000060',
        ingredients=[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO), ing('HHHHHHHHHH', 'HYDROCHLOROTHIAZIDE', ('HHHHHHHHHH', 'HYDROCHLOROTHIAZIDE'))]),
    # kit: ingredients only in its parts (as in IMDELLTRA, LUPRON DEPOT)
    spl(sid(7), category='BLA', application='BLA000070',
        parts=[[ing('KKKKKKKKKK', 'KITAMAB', ('KKKKKKKKKK', 'KITAMAB'))], [ing('WWWWWWWWWW', 'SODIUM CHLORIDE', ('WWWWWWWWWW', 'SODIUM CHLORIDE'), cls='IACT')]]),
    # kit with an accessory coded as active (alcohol prep pad), as in LUPRON DEPOT
    spl(sid(10), category='NDA', application='NDA000100',
        parts=[[ing('TTTTTTTTTT', 'METOPROLOL TARTRATE', METO)], [ing('IIIIIIIIII', 'ISOPROPYL ALCOHOL', ('IIIIIIIIII', 'ISOPROPYL ALCOHOL'))]]),
    # no active ingredient coded at all
    spl(sid(8), category='UNAPPROVED MEDICAL GAS', application=''),
    # moiety not stated: the substance is used
    spl(sid(9), category='ANDA', application='ANDA000090', ingredients=[ing('NNNNNNNNNN', 'NOMOIETYCAINE', None, cls='ACTIM')]),
]


class LabelPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        part = d / 'parts' / 'prescription-1'
        part.mkdir(parents=True)
        for i, raw in enumerate(LABELS):
            (part / f'2026_{i:02d}.zip').write_bytes(make_zip(raw))
        cls.man = lr.release_manifest(lr.list_parts(d / 'parts'), '2026-12-11', 'test', 'synthetic')
        cls.raw = json.dumps(cls.man, sort_keys=True).encode()
        cls.label_db = d / 'labels.sqlite'
        lr.build_from_release(cls.label_db, cls.raw, d / 'parts').commit()
        cls.pages_db = d / 'pages.sqlite'
        cls.con = lp.ingredient_pass(cls.pages_db, cls.raw, d / 'parts')
        cls.digest = lp.build_index(cls.con, cls.label_db)
        cls.d = d

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def q(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def page(self, title):
        return self.q('SELECT page_key, slug, n_labels FROM drug_page WHERE title = ?', title)[0]

    def test_reader_keeps_moiety_kit_and_labeller(self):
        kit = lp.read_ingredients(LABELS[7])
        self.assertEqual(kit['is_kit'], 1)
        self.assertEqual(kit['labeller'], 'Example Pharma Inc.')
        self.assertEqual([(r['unii'], r['moiety_unii'], r['in_kit_part']) for r in kit['ingredients']],
                         [('KKKKKKKKKK', 'KKKKKKKKKK', 1)])
        salt = lp.read_ingredients(LABELS[0])['ingredients']
        self.assertEqual([(r['name'], r['moiety_name'], r['moiety_stated']) for r in salt], [('METOPROLOL TARTRATE', 'METOPROLOL', 1)])
        bare = lp.read_ingredients(LABELS[-1])['ingredients']
        self.assertEqual([(r['moiety_unii'], r['moiety_stated']) for r in bare], [('NNNNNNNNNN', 0)])

    def test_v1_equality_gate_passes_and_kit_is_the_only_addition(self):
        self.assertEqual(lp.v1_equality_failures(self.con, self.label_db), [])
        lcon = sqlite3.connect(self.label_db)
        v1_kit = lcon.execute('SELECT COUNT(*) FROM label_ingredient WHERE set_id = ?', (sid(7),)).fetchone()[0]
        self.assertEqual(v1_kit, 0)  # spl-text-v1 does not read kit parts; that is the gap this pass closes

    def test_one_page_per_moiety_with_salts_together(self):
        titles = [r[0] for r in self.q('SELECT title FROM drug_page ORDER BY title')]
        self.assertEqual(titles, ['HYDROCHLOROTHIAZIDE and METOPROLOL', 'ISOPROPYL ALCOHOL and METOPROLOL', 'KITAMAB',
                                  'METOPROLOL', 'NOMOIETYCAINE'])
        key, slug, n = self.page('METOPROLOL')
        self.assertEqual((key, n), ('MMMMMMMMMM', 5))
        self.assertTrue(slug.startswith('metoprolol-'))

    def test_every_label_on_exactly_one_page_newest_version_only(self):
        placed = self.q('SELECT set_id, version FROM drug_page_label ORDER BY set_id')
        self.assertEqual(len(placed), len({s for s, _ in placed}))
        self.assertIn((sid(3), 2), placed)
        self.assertNotIn((sid(3), 1), placed)
        self.assertEqual(self.q('SELECT set_id FROM unassigned_label'), [(sid(8),)])
        self.assertEqual(len(placed) + 1, len({l['set_id'] for l in self.man['labels']}))

    def test_order_brand_by_application_then_groups(self):
        rows = self.q("SELECT set_id, group_name, application_number FROM drug_page_label WHERE page_key = 'MMMMMMMMMM' ORDER BY rank")
        self.assertEqual(rows, [(sid(2), 'brand', 'NDA000020'), (sid(1), 'brand', 'NDA000010'),
                                (sid(4), 'authorised_generic', None), (sid(3), 'generic', None), (sid(5), 'other', None)])

    def test_combination_is_linked_from_its_single_moiety_page(self):
        combo = self.page('HYDROCHLOROTHIAZIDE and METOPROLOL')[0]
        self.assertEqual(self.q('SELECT page_key FROM drug_page_contains WHERE combination_key = ?', combo), [('MMMMMMMMMM',)])

    def test_kit_with_accessory_is_listed_on_the_single_moiety_page(self):
        placed = self.q('SELECT page_key FROM drug_page_label WHERE set_id = ?', sid(10))
        self.assertEqual(placed, [('IIIIIIIIII+MMMMMMMMMM',)])
        self.assertEqual(self.q('SELECT page_key, set_id, placed_on FROM drug_page_kit'),
                         [('MMMMMMMMMM', sid(10), 'IIIIIIIIII+MMMMMMMMMM')])

    def test_insert_only_and_no_overwrite(self):
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute('DELETE FROM drug_page')
        with self.assertRaises(FileExistsError):
            lp.ingredient_pass(self.pages_db, self.raw, self.d / 'parts')

    def test_sample_rebuild_and_index_are_deterministic(self):
        keys = lr.sample_keys(self.man, fraction=0.0, minimum=4)
        part = lp.ingredient_pass(self.d / 'sample.sqlite', self.raw, self.d / 'parts', only=keys)
        self.assertEqual(lp.ingredient_digest(self.con, keys), lp.ingredient_digest(part, keys))
        part.close()
        again = lp.ingredient_pass(self.d / 'again.sqlite', self.raw, self.d / 'parts')
        self.assertEqual(lp.build_index(again, self.label_db), self.digest)
        again.close()

    def test_changed_part_is_refused(self):
        bad = self.d / 'bad-parts' / 'prescription-1'
        bad.mkdir(parents=True)
        for i, raw in enumerate(LABELS):
            (bad / f'2026_{i:02d}.zip').write_bytes(make_zip(raw if i else raw.replace(b'Example label', b'Changed label')))
        with self.assertRaises(ValueError):
            lp.ingredient_pass(self.d / 'bad.sqlite', self.raw, self.d / 'bad-parts')

    def test_report(self):
        r = lp.report(self.con)
        self.assertEqual((r['pages'], r['single_moiety_pages'], r['combination_pages']), (5, 3, 2))
        self.assertEqual((r['kits_with_part_ingredients'], r['labels_unassigned'], r['ingredient_rows_moiety_not_stated']), (2, 1, 1))
        self.assertEqual((r['kits_on_combination_pages'], r['kit_listings_on_single_pages']), (1, 1))
        self.assertEqual(r['moieties_with_more_than_one_substance'], 1)
        self.assertEqual(r['pages_with_more_than_one_brand_application'], 1)

    def test_pinned_build_reports(self):
        r = lp.load_build_report()
        self.assertEqual((r['index_version'], r['summary']['labels_read'], r['summary']['pages'], r['summary']['labels_placed'],
                          r['summary']['labels_unassigned']), ('drug-page-index-v2', 55195, 3093, 52589, 297))
        self.assertTrue(r['gates']['ingredient_rows_copied_identical']['identical'])
        v1 = lp.load_build_report(lp.V1_BUILD_REPORT, lp.V1_BUILD_REPORT_SHA256, lp.V1_INDEX_DIGEST)
        self.assertEqual(r['source_pages_database']['index_digest'], v1['index_digest'])
        self.assertEqual((v1['summary']['pages'], v1['summary']['labels_placed'] + v1['summary']['labels_unassigned']), (2819, 52886))
        self.assertEqual(r['method_version'], lp.METHOD_VERSION)
        with self.assertRaises(ValueError):
            lp.load_build_report(lp.V1_BUILD_REPORT, lp.V1_BUILD_REPORT_SHA256)  # v1 is not the index in use

    def test_substance_index_v2(self):
        con = lp.copy_ingredients(self.pages_db, self.d / 'pages_v2.sqlite')
        self.assertEqual(lp.ingredient_digest(con, self.keys()), lp.ingredient_digest(self.con, self.keys()))
        digest = lp.build_index(con, self.label_db, unit='substance')
        titles = [r[0] for r in con.execute('SELECT title FROM drug_page ORDER BY title')]
        self.assertEqual(titles, ['HYDROCHLOROTHIAZIDE and METOPROLOL TARTRATE', 'ISOPROPYL ALCOHOL and METOPROLOL TARTRATE',
                                  'KITAMAB', 'METOPROLOL SUCCINATE', 'METOPROLOL TARTRATE', 'NOMOIETYCAINE'])
        self.assertEqual({r[0] for r in con.execute('SELECT DISTINCT index_version FROM drug_page')}, {'drug-page-index-v2'})
        placed = con.execute('SELECT COUNT(*) FROM drug_page_label').fetchone()[0]
        self.assertEqual(placed, self.con.execute('SELECT COUNT(*) FROM drug_page_label').fetchone()[0])
        self.assertEqual(con.execute("SELECT page_key FROM drug_page_kit").fetchall(), [('TTTTTTTTTT',)])
        again = lp.copy_ingredients(self.pages_db, self.d / 'pages_v2_again.sqlite')
        self.assertEqual(lp.build_index(again, self.label_db, unit='substance'), digest)
        self.assertNotEqual(digest, self.digest)
        con.close(), again.close()

    def keys(self):
        return [tuple(r) for r in self.con.execute('SELECT set_id, version FROM label_labeller')]

    def test_group_rules(self):
        self.assertEqual(lp.page_group(['ANDA', 'NDA']), 'brand')
        self.assertEqual(lp.page_group(['ANDA', 'NDA AUTHORIZED GENERIC']), 'authorised_generic')
        self.assertEqual(lp.page_group([]), 'other')
        self.assertEqual(lp.brand_application(['ANDA1', 'NDA2', 'BLA3']), 'BLA3')


if __name__ == '__main__':
    unittest.main()
