"""Drug pages from the label release: the ingredient pass (method spl-ingredients-v2) and the page index.

Plan: docs/DRUG_PAGES_PLAN.md (approved by the owner on 11 December 2026). One page per active moiety or fixed
combination of moieties; every label on exactly one page; NDA and BLA labels first, grouped by application number.

Method spl-ingredients-v2 reads, for each label version in the pinned release manifest:
- active ingredients (class ACTIB, ACTIM or ACTIR, coded by UNII) of every product, as spl-text-v1 does, and also of
  every kit part (partProduct), which spl-text-v1 does not read;
- each ingredient's active moiety as the label states it (ingredientSubstance/activeMoiety), UNII and name. When the
  label states none, the substance itself is used and the row says so (moiety_stated = 0);
- the labeller's name (author/assignedEntity/representedOrganization/name), as written.
Nothing is inferred: no name matching, no salt stripping, no outside source. A kit's parts can include accessories that
the label codes as active ingredients (an alcohol prep pad); the kit is placed on the page of all its moieties, as the
label states them, and also listed on the single-moiety page of each.

The rows go to a new database beside the label database; the label database is opened read-only and never changed.
"""
import hashlib
import json
import re
import sqlite3
from pathlib import Path

from .label_release import CURRENT_MANIFEST_SHA256, RELEASE_MANIFEST_SCHEMA, _Part, _listing_digest, label_members, sample_keys
from .label_store import sha256_file
from .spl_labels import ACTIVE_CLASS_CODES, NS, UNII, V3, SplError, _attr, _clean, parse_xml, xml_from_zip

METHOD_VERSION = 'spl-ingredients-v2'
INDEX_VERSION = 'drug-page-index-v1'      # one page per active moiety as each label states it (built 11 December)
INDEX_VERSION_V2 = 'drug-page-index-v2'   # one page per active ingredient as coded (owner's choice, 14 December)
UNITS = {'moiety': ('moiety_unii', 'moiety_name', INDEX_VERSION), 'substance': ('unii', 'name', INDEX_VERSION_V2)}
BRAND, AUTHORISED_GENERIC, GENERIC, OTHER = 'brand', 'authorised_generic', 'generic', 'other'
GROUPS = (BRAND, AUTHORISED_GENERIC, GENERIC, OTHER)
GROUP_TITLES = {BRAND: 'NDA and BLA labels', AUTHORISED_GENERIC: 'Authorised generics',
                GENERIC: 'ANDA labels (generics)', OTHER: 'Other labels (unapproved, medical gases, export only and others)'}
REVIEW_STATE = 'Taken from the label by script, not reviewed'

# The page index in use: v2 of 14 December 2026 (one page per active ingredient as coded), built in the Claude
# workspace on the owner's iMac from the v1 database's ingredient rows. The report is pinned here; the pages database is
# on the MarloData drive beside the label database and is identified by the index digest the report records.
CURRENT_BUILD_REPORT = Path(__file__).parent / 'data' / 'drug_pages_build_report_2026-12-14_v2.json'
CURRENT_BUILD_REPORT_SHA256 = 'ebefc9cf16728f9e16ef355beaf86da7111abf3f1f23089755d319cd6620c759'
CURRENT_INDEX_DIGEST = 'f2157dcef6c29ce6afee046afbd3ee191a1b55502559332f59cb625f0766e6c3'
V1_INDEX_DIGEST = 'c29e3bf41317668b2cd53af7dfa97085ad6c8cd93414539bea0adfe7b985bbe4'
# Index v1 (one page per stated active moiety), kept as the source of the ingredient rows that index v2 copies.
V1_BUILD_REPORT = Path(__file__).parent / 'data' / 'drug_pages_build_report_2026-12-11_v1.json'
V1_BUILD_REPORT_SHA256 = 'b3265fc6cdd88e22d0939a729e3ccd0bced29bd1a11f43ce5b085900696e51e0'


def load_build_report(path=CURRENT_BUILD_REPORT, expected=CURRENT_BUILD_REPORT_SHA256, index_digest=None):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('The drug pages build report is missing or changed.')
    report = json.loads(raw)
    if report['manifest']['sha256'] != CURRENT_MANIFEST_SHA256:
        raise ValueError('The drug pages build report names a different release manifest.')
    copied = report['gates'].get('ingredient_rows_copied_identical', {'identical': True})['identical']
    if report['index_digest'] != (index_digest or CURRENT_INDEX_DIGEST) or report['gates']['v1_equality_failures'] \
            or not report['gates']['sample_rebuild']['identical'] or not copied:
        raise ValueError('The drug pages build report does not record a passed build.')
    return report


SCHEMA = """
CREATE TABLE label_ingredient_v2 (
  set_id TEXT NOT NULL, version INTEGER NOT NULL, method_version TEXT NOT NULL, unii TEXT NOT NULL, name TEXT NOT NULL,
  moiety_unii TEXT NOT NULL, moiety_name TEXT NOT NULL, moiety_stated INTEGER NOT NULL, in_kit_part INTEGER NOT NULL,
  PRIMARY KEY (set_id, version, method_version, unii, moiety_unii));
CREATE TABLE label_labeller (
  set_id TEXT NOT NULL, version INTEGER NOT NULL, method_version TEXT NOT NULL, labeller TEXT NOT NULL, is_kit INTEGER NOT NULL,
  PRIMARY KEY (set_id, version, method_version));
CREATE TABLE drug_page (
  page_key TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, moieties TEXT NOT NULL,
  n_moieties INTEGER NOT NULL, n_labels INTEGER NOT NULL, index_version TEXT NOT NULL);
CREATE TABLE drug_page_label (
  page_key TEXT NOT NULL, set_id TEXT NOT NULL, version INTEGER NOT NULL, group_name TEXT NOT NULL,
  application_number TEXT, rank INTEGER NOT NULL, index_version TEXT NOT NULL, PRIMARY KEY (page_key, set_id));
CREATE TABLE drug_page_contains (
  page_key TEXT NOT NULL, combination_key TEXT NOT NULL, PRIMARY KEY (page_key, combination_key));
CREATE TABLE drug_page_kit (
  page_key TEXT NOT NULL, set_id TEXT NOT NULL, version INTEGER NOT NULL, placed_on TEXT NOT NULL, PRIMARY KEY (page_key, set_id));
CREATE TABLE unassigned_label (set_id TEXT NOT NULL, version INTEGER NOT NULL, reason TEXT NOT NULL, PRIMARY KEY (set_id));
CREATE INDEX drug_page_label_set ON drug_page_label (set_id);
CREATE INDEX drug_page_title ON drug_page (title);
"""
TABLES = ('label_ingredient_v2', 'label_labeller', 'drug_page', 'drug_page_label', 'drug_page_contains', 'drug_page_kit',
          'unassigned_label')
TRIGGERS = ''.join(
    f"CREATE TRIGGER {t}_no_{op} BEFORE {op.upper()} ON {t} BEGIN SELECT RAISE(ABORT, '{t} is insert-only'); END;"
    for t in TABLES for op in ('update', 'delete'))


# ---------------------------------------------------------------- ingredient reader (spl-ingredients-v2)

def _ingredient_rows(holder, in_kit_part):
    rows = []
    for ing in holder.findall('v3:ingredient', NS):
        if ing.get('classCode') not in ACTIVE_CLASS_CODES:
            continue
        sub = ing.find('v3:ingredientSubstance', NS)
        code = sub.find('v3:code', NS) if sub is not None else None
        if code is None or code.get('codeSystem') != UNII or not code.get('code'):
            continue
        nm = sub.find('v3:name', NS)
        name = _clean(nm.text or '') if nm is not None else ''
        moieties = []
        for m in sub.findall('v3:activeMoiety/v3:activeMoiety', NS):
            mcode = m.find('v3:code', NS)
            if mcode is None or mcode.get('codeSystem') != UNII or not mcode.get('code'):
                continue
            mname = m.find('v3:name', NS)
            moieties.append((mcode.get('code'), _clean(mname.text or '') if mname is not None else ''))
        if moieties:
            for mu, mn in moieties:
                rows.append({'unii': code.get('code'), 'name': name, 'moiety_unii': mu, 'moiety_name': mn,
                             'moiety_stated': 1, 'in_kit_part': in_kit_part})
        else:
            rows.append({'unii': code.get('code'), 'name': name, 'moiety_unii': code.get('code'), 'moiety_name': name,
                         'moiety_stated': 0, 'in_kit_part': in_kit_part})
    return rows


def read_ingredients(raw_xml):
    """Ingredients with moieties, kit flag and labeller of one label version. Raises SplError if unreadable."""
    root = parse_xml(raw_xml)
    set_id = _attr(root, 'v3:setId', 'root')
    version = _attr(root, 'v3:versionNumber', 'value')
    if not set_id or not version:
        raise SplError('SPL lacks a set ID or version number.')
    found = {}
    for prod in root.iter(V3 + 'manufacturedProduct'):
        for r in _ingredient_rows(prod, 0):
            found.setdefault((r['unii'], r['moiety_unii']), r)
    kit = False
    for part in root.iter(V3 + 'partProduct'):
        rows = _ingredient_rows(part, 1)
        kit = kit or bool(rows)
        for r in rows:
            found.setdefault((r['unii'], r['moiety_unii']), r)
    org = root.find('v3:author/v3:assignedEntity/v3:representedOrganization/v3:name', NS)
    return {'set_id': set_id.lower(), 'version': int(version), 'is_kit': int(kit),
            'labeller': _clean(org.text or '') if org is not None else '',
            'ingredients': [found[k] for k in sorted(found)], 'xml_sha256': hashlib.sha256(raw_xml).hexdigest(),
            'method_version': METHOD_VERSION}


def create(db_path):
    if Path(db_path).exists():
        raise FileExistsError(f'{db_path} exists; a build never writes into an existing database.')
    con = sqlite3.connect(str(db_path), uri=True)  # uri: lets copy_ingredients attach its source read-only
    con.executescript(SCHEMA + TRIGGERS)
    return con


def insert_ingredients(con, lab):
    con.execute('INSERT INTO label_labeller VALUES (?,?,?,?,?)',
                (lab['set_id'], lab['version'], lab['method_version'], lab['labeller'], lab['is_kit']))
    con.executemany('INSERT INTO label_ingredient_v2 VALUES (?,?,?,?,?,?,?,?,?)',
                    [(lab['set_id'], lab['version'], lab['method_version'], r['unii'], r['name'], r['moiety_unii'],
                      r['moiety_name'], r['moiety_stated'], r['in_kit_part']) for r in lab['ingredients']])


def ingredient_pass(db_path, manifest_raw, part_dir, only=None, progress=None):
    """Read every label in the manifest (checksums first, as the label build does) into a new pages database."""
    manifest = json.loads(manifest_raw)
    if manifest.get('schema_version') != RELEASE_MANIFEST_SCHEMA:
        raise ValueError('Unknown release manifest schema.')
    by_part = {}
    for e in manifest['labels']:
        if only is None or (e['set_id'], e['version']) in only:
            by_part.setdefault(e['part_name'], []).append(e)
    shas = {p['part_name']: p['part_sha256'] for p in manifest['parts']}
    con = create(db_path)
    done = 0
    for part_name in sorted(by_part):
        path = Path(part_dir) / part_name
        if path.is_dir():
            with _Part(path) as z:
                listing = [(n, hashlib.sha256(z.read(n)).hexdigest()) for n in label_members(path)]
            if _listing_digest(listing) != shas[part_name]:
                raise ValueError(f'{part_name} does not match the manifest (its label zips differ).')
        elif sha256_file(path) != shas[part_name]:
            raise ValueError(f'{part_name} does not match the manifest.')
        with _Part(path) as z, con:
            for e in sorted(by_part[part_name], key=lambda x: x['member']):
                raw = z.read(e['member'])
                if hashlib.sha256(raw).hexdigest() != e['zip_sha256']:
                    raise ValueError(f'{part_name}/{e["member"]} does not match the manifest.')
                _, xml = xml_from_zip(raw)
                lab = read_ingredients(xml)
                if lab['xml_sha256'] != e['xml_sha256'] or (lab['set_id'], lab['version']) != (e['set_id'], e['version']):
                    raise ValueError(f'{part_name}/{e["member"]}: XML does not match the manifest.')
                insert_ingredients(con, lab)
                done += 1
                if progress and done % 5000 == 0:
                    progress(f'read ingredients of {done} labels')
    return con


# ---------------------------------------------------------------- gates

def v1_equality_failures(pages_con, label_db_path):
    """Labels that are not kits must give the same ingredient substances under v2 as under spl-text-v1; kits must
    keep every v1 substance. Returns the failing (set_id, version) keys with both lists."""
    lcon = sqlite3.connect(f'file:{label_db_path}?mode=ro', uri=True)
    v1 = {}
    for s, v, u in lcon.execute('SELECT set_id, version, unii FROM label_ingredient'):
        v1.setdefault((s, v), set()).add(u)
    docs = list(lcon.execute('SELECT set_id, version FROM label_document'))
    lcon.close()
    v2 = {}
    for s, v, u in pages_con.execute('SELECT set_id, version, unii FROM label_ingredient_v2'):
        v2.setdefault((s, v), set()).add(u)
    kits = {(s, v) for s, v in pages_con.execute('SELECT set_id, version FROM label_labeller WHERE is_kit = 1')}
    failures = []
    for key in docs:
        a, b = v1.get(tuple(key), set()), v2.get(tuple(key), set())
        if (key in kits and not a <= b) or (key not in kits and a != b):
            failures.append({'set_id': key[0], 'version': key[1], 'v1': sorted(a), 'v2': sorted(b), 'is_kit': key in kits})
    return failures


# ---------------------------------------------------------------- page index

def page_group(marketing_categories):
    cats = set(marketing_categories)
    if cats & {'NDA', 'BLA'}:
        return BRAND
    if 'NDA AUTHORIZED GENERIC' in cats:
        return AUTHORISED_GENERIC
    if cats and cats <= {'ANDA'}:
        return GENERIC
    return OTHER


def brand_application(application_numbers):
    """The NDA or BLA application number a brand label is grouped under: the first in sorted order; None if absent."""
    apps = sorted(a for a in application_numbers if a.upper().startswith(('NDA', 'BLA')))
    return apps[0] if apps else None


def slugify(title, key):
    base = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')[:80].rstrip('-') or 'drug'
    return f'{base}-{hashlib.sha256(key.encode()).hexdigest()[:8]}'


def copy_ingredients(source_db, db_path):
    """A new pages database holding the ingredient pass's rows copied unchanged from an earlier pages database, for an
    index built another way. The source is opened read-only."""
    con = create(db_path)
    con.execute('ATTACH DATABASE ? AS src', (f'file:{source_db}?mode=ro',))
    with con:
        con.execute('INSERT INTO label_ingredient_v2 SELECT * FROM src.label_ingredient_v2')
        con.execute('INSERT INTO label_labeller SELECT * FROM src.label_labeller')
    con.execute('DETACH DATABASE src')
    return con


def build_index(pages_con, label_db_path, unit='moiety'):
    """Pages from the ingredient rows and the label documents. Only the newest version of each set ID is placed;
    older versions in the release stay in the label database and are listed under it on the page.

    unit 'moiety' (index v1): one page per active moiety or set of moieties as each label states them.
    unit 'substance' (index v2): one page per active ingredient or set of ingredients as coded by UNII. Labels state
    moieties inconsistently (cyclophosphamide given as 4-hydroxycyclophosphamide, amoxicillin as anhydrous or not), so
    the owner chose the coded ingredient on 14 December 2026; forms sharing a stated moiety are linked by the pages."""
    key_col, name_col, index_version = UNITS[unit]
    lcon = sqlite3.connect(f'file:{label_db_path}?mode=ro', uri=True)
    docs = {}
    for s, v, et, cats, apps in lcon.execute(
            'SELECT set_id, version, effective_time, marketing_categories, application_numbers FROM label_document'):
        if s not in docs or v > docs[s][0]:
            docs[s] = (v, et or '', json.loads(cats), json.loads(apps))
    lcon.close()
    moieties = {}
    for s, v, mu, mn in pages_con.execute(f'SELECT set_id, version, {key_col}, {name_col} FROM label_ingredient_v2'):
        if s in docs and docs[s][0] == v:
            moieties.setdefault(s, {})[mu] = mn
    kits = {s for s, v in pages_con.execute('SELECT set_id, version FROM label_labeller WHERE is_kit = 1')
            if s in docs and docs[s][0] == v}
    names = {}
    pages = {}
    kit_keys = {}
    with pages_con:
        for s, (v, et, cats, apps) in sorted(docs.items()):
            ms = moieties.get(s)
            if not ms:
                pages_con.execute('INSERT INTO unassigned_label VALUES (?,?,?)',
                                  (s, v, 'no active ingredient coded by UNII in the products or kit parts'))
                continue
            key = '+'.join(sorted(ms))
            if s in kits and len(ms) > 1:
                kit_keys[s] = (v, key)
            for mu, mn in ms.items():
                names.setdefault(mu, set()).add(mn)
            group = page_group(cats)
            pages.setdefault(key, []).append((GROUPS.index(group), group,
                                              brand_application(apps) if group == BRAND else None, et, s, v))
        title_of = {mu: sorted(n for n in ns if n)[0] if any(ns) else mu for mu, ns in names.items()}
        singles = {k for k in pages if '+' not in k}
        for key, labels in sorted(pages.items()):
            ms = key.split('+')
            title = ' and '.join(sorted(title_of[m] for m in ms))
            pages_con.execute('INSERT INTO drug_page VALUES (?,?,?,?,?,?,?)',
                              (key, slugify(title, key), title,
                               json.dumps([{'unii': m, 'name': title_of[m]} for m in sorted(ms, key=lambda m: title_of[m])]),
                               len(ms), len(labels), index_version))
            # Groups in GROUPS order. Brand labels are kept together by application number, the application with the
            # newest label first; within an application, and in every other group, newest effective date first, then set ID.
            newest_app = {}
            for r in labels:
                if r[2] is not None:
                    newest_app[r[2]] = max(newest_app.get(r[2], ''), r[3])
            ordered = sorted(labels, key=lambda r: (r[0], r[2] is None, _desc(newest_app.get(r[2], '')), r[2] or '', _desc(r[3]), r[4]))
            pages_con.executemany('INSERT INTO drug_page_label VALUES (?,?,?,?,?,?,?)',
                                  [(key, s, v, group, app, i, index_version)
                                   for i, (_, group, app, _et, s, v) in enumerate(ordered)])
            if len(ms) > 1:
                pages_con.executemany('INSERT INTO drug_page_contains VALUES (?,?)',
                                      [(m, key) for m in ms if m in singles])
        # A kit's parts can include accessories that the label codes as active (an alcohol prep pad, a diluent), so a
        # kit is placed on the page of all its moieties and also listed on each single-moiety page of those moieties.
        for s, (v, key) in sorted(kit_keys.items()):
            pages_con.executemany('INSERT INTO drug_page_kit VALUES (?,?,?,?)',
                                  [(m, s, v, key) for m in key.split('+') if m in singles])
    return index_digest(pages_con)


def _desc(text):
    return ''.join(chr(0x10FFFF - ord(c)) for c in text)


def index_digest(con):
    """SHA-256 over every row of the ingredient and page tables, in key order."""
    h = hashlib.sha256()
    for table in TABLES:
        cols = [r[1] for r in con.execute(f'PRAGMA table_info({table})')]
        pk = [r[1] for r in sorted(con.execute(f'PRAGMA table_info({table})'), key=lambda r: r[5]) if r[5]] or cols
        for row in con.execute(f'SELECT * FROM {table} ORDER BY {", ".join(pk)}'):
            h.update(json.dumps([table, list(row)], ensure_ascii=False).encode('utf-8'))
    return h.hexdigest()


def ingredient_digest(con, keys):
    """SHA-256 over the ingredient pass's rows for the given label versions (for the sample rebuild)."""
    h = hashlib.sha256()
    for s, v in sorted(keys):
        for table, order in (('label_labeller', 'method_version'), ('label_ingredient_v2', 'unii, moiety_unii')):
            for row in con.execute(f'SELECT * FROM {table} WHERE set_id=? AND version=? ORDER BY {order}', (s, v)):
                h.update(json.dumps([table, list(row)], ensure_ascii=False).encode('utf-8'))
    return h.hexdigest()


def report(con):
    n = lambda q: con.execute(q).fetchone()[0]
    return {
        'labels_read': n('SELECT COUNT(*) FROM label_labeller'),
        'kits_with_part_ingredients': n('SELECT COUNT(*) FROM label_labeller WHERE is_kit = 1'),
        'labels_without_labeller_name': n("SELECT COUNT(*) FROM label_labeller WHERE labeller = ''"),
        'ingredient_rows': n('SELECT COUNT(*) FROM label_ingredient_v2'),
        'distinct_substances': n('SELECT COUNT(DISTINCT unii) FROM label_ingredient_v2'),
        'distinct_moieties': n('SELECT COUNT(DISTINCT moiety_unii) FROM label_ingredient_v2'),
        'ingredient_rows_moiety_not_stated': n('SELECT COUNT(*) FROM label_ingredient_v2 WHERE moiety_stated = 0'),
        'moieties_with_more_than_one_substance': n(
            'SELECT COUNT(*) FROM (SELECT moiety_unii FROM label_ingredient_v2 GROUP BY moiety_unii HAVING COUNT(DISTINCT unii) > 1)'),
        'pages': n('SELECT COUNT(*) FROM drug_page'),
        'single_moiety_pages': n('SELECT COUNT(*) FROM drug_page WHERE n_moieties = 1'),
        'combination_pages': n('SELECT COUNT(*) FROM drug_page WHERE n_moieties > 1'),
        'labels_placed': n('SELECT COUNT(*) FROM drug_page_label'),
        'labels_unassigned': n('SELECT COUNT(*) FROM unassigned_label'),
        'kits_on_combination_pages': n('SELECT COUNT(DISTINCT set_id) FROM drug_page_kit'),
        'kit_listings_on_single_pages': n('SELECT COUNT(*) FROM drug_page_kit'),
        'pages_with_brand_label': n(f"SELECT COUNT(DISTINCT page_key) FROM drug_page_label WHERE group_name = '{BRAND}'"),
        'pages_with_more_than_one_brand_application': n(
            f"SELECT COUNT(*) FROM (SELECT page_key FROM drug_page_label WHERE group_name = '{BRAND}' "
            "GROUP BY page_key HAVING COUNT(DISTINCT application_number) > 1)"),
        'largest_pages': [list(r) for r in con.execute('SELECT title, n_labels FROM drug_page ORDER BY n_labels DESC, title LIMIT 5')],
    }


__all__ = ['METHOD_VERSION', 'INDEX_VERSION', 'INDEX_VERSION_V2', 'copy_ingredients', 'GROUPS', 'GROUP_TITLES', 'REVIEW_STATE', 'read_ingredients',
           'ingredient_pass', 'v1_equality_failures', 'build_index', 'index_digest', 'ingredient_digest',
           'page_group', 'brand_application', 'slugify', 'report', 'sample_keys']
