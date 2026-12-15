"""Read-only access to the drug pages for the web pages (docs/DRUG_PAGES_PLAN.md, step 5).

The pages database and the label database live on the owner's MarloData drive (decision 0009, amended); the
repository pins the build report. Before the first use in a process, the pages database's index digest is compared with
the digest pinned in label_pages.CURRENT_INDEX_DIGEST, so a changed or different database is refused, not shown.
Nothing here writes, summarises or interprets: label sections are returned as the reader stored them, with their
review state.
"""
import json
import re
import sqlite3
import threading

from . import data_paths
from . import label_pages as lp

READER_METHOD = 'spl-text-v1'
PAGE_SIZE = 100
DAILYMED_SETID = 'https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={}'
DAILYMED_VERSION = 'https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={}&version={}'
CTGOV_SEARCH = 'https://clinicaltrials.gov/search?intr={}'
CHECKS = ({'finding': 'label_pilot_spl_text_v1', 'report': 'docs/verification/label_pilot_review_v1.json',
           'text': 'The section reader matched DailyMed in 80 of 80 sampled sections (95% lower bound 0.955; not blind).'},
          {'finding': 'label_kit_ingredients_v2', 'report': 'docs/verification/label_kit_check_review_v1.json',
           'text': 'Kit ingredients and page placement matched DailyMed in 20 of 20 sampled kits (95% lower bound 0.832; not blind).'})

CATALOGUE_LINKS_PATH = __import__('pathlib').Path(__file__).parent / 'data' / 'catalogue_label_pages_v1.json'
CATALOGUE_LINKS_SHA256 = 'cdf8eef149b2580738b9fbd32fda568f7abae67ed9544fff76bf79631e0c4a22'
# Sections shown on a catalogue drug's page in place of its AI-written summaries (LOINC section codes, as in the labels).
CATALOGUE_SECTIONS = (('34066-1', 'Boxed warning'), ('43685-7', 'Warnings and precautions'), ('34073-7', 'Drug interactions'))

_verified = {}
_lock = threading.Lock()


class LabelDataUnavailable(RuntimeError):
    """The MarloData drive, or one of the databases on it, is not available."""


def _paths(environ=None, build_report=None):
    report = build_report or lp.load_build_report()
    try:
        pages = data_paths.subfolder('label_pages', environ) / report['database']['file']
        labels = data_paths.subfolder('label_db', environ) / report['label_database']
    except data_paths.DataDirError as exc:
        raise LabelDataUnavailable(str(exc)) from exc
    for p in (pages, labels):
        if not p.is_file():
            raise LabelDataUnavailable(f'{p.name} is not on the Marlo data drive.')
    return pages, labels, report


def connect(environ=None, build_report=None, expected_digest=None):
    """Read-only connections (pages, labels). The pages database must match the pinned index digest."""
    pages, labels, report = _paths(environ, build_report)
    expected = expected_digest or report['index_digest']
    pcon = sqlite3.connect(f'file:{pages}?mode=ro', uri=True, check_same_thread=False)
    key = (str(pages), pages.stat().st_mtime_ns, expected)
    with _lock:
        if key not in _verified:
            _verified[key] = lp.index_digest(pcon) == expected
    if not _verified[key]:
        pcon.close()
        raise LabelDataUnavailable(f'{pages.name} does not match the pinned drug pages build; it is not shown.')
    lcon = sqlite3.connect(f'file:{labels}?mode=ro', uri=True, check_same_thread=False)
    return pcon, lcon


def index(pcon, q='', letter=''):
    rows = pcon.execute('SELECT slug, title, n_moieties, n_labels, page_key FROM drug_page ORDER BY title').fetchall()
    brand = {r[0] for r in pcon.execute(f"SELECT DISTINCT page_key FROM drug_page_label WHERE group_name = '{lp.BRAND}'")}
    out = [{'slug': s, 'title': t, 'combination': n > 1, 'labels': c, 'has_brand': k in brand} for s, t, n, c, k in rows]
    if letter:
        out = [r for r in out if (r['title'][:1].upper() if r['title'][:1].isalpha() else '#') == letter]
    if q:
        out = [r for r in out if q.casefold() in r['title'].casefold()]
    return out


def _documents(lcon, keys):
    docs = {}
    for s, v in keys:
        r = lcon.execute('SELECT title, effective_time, marketing_categories, application_numbers FROM label_document '
                         'WHERE set_id=? AND version=? AND method_version=?', (s, v, READER_METHOD)).fetchone()
        if r:
            docs[(s, v)] = {'title': r[0], 'effective_time': r[1], 'marketing_categories': json.loads(r[2]),
                            'application_numbers': json.loads(r[3])}
    return docs


_HIGHLIGHTS = re.compile(r'needed to use\s+(.+?)\s+safely', re.S)
_MARKUP = re.compile(r'[\^_]\(([^)]*)\)')


def display_name(title):
    """A short name for a label in lists: the product name the label's own title gives ("...needed to use REVLIMID
    safely..."), otherwise the title's first line. Superscript and subscript markers are dropped; nothing is added."""
    m = _HIGHLIGHTS.search(title or '')
    name = m.group(1) if m else (title or '').strip().split('\n')[0]
    name = ' '.join(_MARKUP.sub(r'\1', name).split())
    return name[:160] + ('…' if len(name) > 160 else '')


def _date(et):
    return f'{et[:4]}-{et[4:6]}-{et[6:8]}' if et and len(et) >= 8 else (et or '')


def drug_page(pcon, lcon, slug, page=1):
    row = pcon.execute('SELECT page_key, title, moieties, n_moieties, n_labels FROM drug_page WHERE slug=?', (slug,)).fetchone()
    if row is None:
        return None
    key, title, moieties, n_moieties, n_labels = row
    pages = max(1, (n_labels + PAGE_SIZE - 1) // PAGE_SIZE)
    if page < 1 or page > pages:
        return None
    placed = pcon.execute('SELECT set_id, version, group_name, application_number FROM drug_page_label WHERE page_key=? '
                          'ORDER BY rank LIMIT ? OFFSET ?', (key, PAGE_SIZE, (page - 1) * PAGE_SIZE)).fetchall()
    kits = pcon.execute('SELECT k.set_id, k.version, p.slug, p.title FROM drug_page_kit k JOIN drug_page p '
                        'ON p.page_key = k.placed_on WHERE k.page_key=? ORDER BY p.title, k.set_id', (key,)).fetchall()
    docs = _documents(lcon, [(s, v) for s, v, *_ in placed] + [(s, v) for s, v, *_ in kits])
    labellers = {}
    for s, v, *_ in placed + kits:
        r = pcon.execute('SELECT labeller FROM label_labeller WHERE set_id=? AND version=?', (s, v)).fetchone()
        labellers[(s, v)] = r[0] if r else ''

    def label_row(s, v, **extra):
        d = docs.get((s, v), {})
        return {'set_id': s, 'version': v, 'title': d.get('title', ''), 'name': display_name(d.get('title', '')), 'labeller': labellers.get((s, v), ''),
                'date': _date(d.get('effective_time')), 'marketing_categories': d.get('marketing_categories', []),
                'application_numbers': d.get('application_numbers', []), **extra}
    groups = []
    for s, v, g, app in placed:
        if not groups or groups[-1]['group'] != g:
            groups.append({'group': g, 'title': lp.GROUP_TITLES[g], 'labels': []})
        groups[-1]['labels'].append(label_row(s, v, application_number=app))
    combos = [{'slug': s, 'title': t, 'labels': n} for s, t, n in pcon.execute(
        'SELECT p.slug, p.title, p.n_labels FROM drug_page_contains c JOIN drug_page p ON p.page_key = c.combination_key '
        'WHERE c.page_key=? ORDER BY p.title', (key,))]
    singles = [{'slug': s, 'title': t} for s, t in pcon.execute(
        'SELECT slug, title FROM drug_page WHERE page_key IN (%s) ORDER BY title' % ','.join('?' * n_moieties),
        key.split('+'))] if n_moieties > 1 else []
    brand_apps = sorted({a for a, in pcon.execute(
        f"SELECT DISTINCT application_number FROM drug_page_label WHERE page_key=? AND group_name='{lp.BRAND}' "
        'AND application_number IS NOT NULL', (key,))})
    salts = [{'name': n, 'unii': u, 'moiety': m} for u, n, m in pcon.execute(
        'SELECT DISTINCT i.unii, i.name, i.moiety_name FROM label_ingredient_v2 i JOIN drug_page_label l '
        'ON l.set_id = i.set_id AND l.version = i.version WHERE l.page_key=? ORDER BY i.name', (key,))]
    stated = [{'moiety': n, 'unii': u, 'labels': c} for u, n, c in pcon.execute(
        'SELECT i.moiety_unii, MIN(i.moiety_name), COUNT(DISTINCT l.set_id) FROM label_ingredient_v2 i JOIN drug_page_label l '
        'ON l.set_id = i.set_id AND l.version = i.version WHERE l.page_key=? GROUP BY i.moiety_unii '
        'ORDER BY 3 DESC, 2', (key,))]
    related = []
    if n_moieties == 1 and stated:
        marks = ','.join('?' * len(stated))
        related = [{'slug': sl, 'title': t, 'labels': c, 'via': m} for sl, t, c, m in pcon.execute(
            'SELECT d.slug, d.title, d.n_labels, MIN(i.moiety_name) FROM label_ingredient_v2 i JOIN drug_page_label l '
            'ON l.set_id = i.set_id AND l.version = i.version JOIN drug_page d ON d.page_key = l.page_key '
            f'WHERE i.moiety_unii IN ({marks}) AND d.n_moieties = 1 AND d.page_key != ? GROUP BY d.page_key ORDER BY d.title',
            [x['unii'] for x in stated] + [key])]
    names = json.loads(moieties)
    return {'slug': slug, 'title': title, 'moieties': names, 'combination': n_moieties > 1, 'n_labels': n_labels,
            'page': page, 'pages': pages, 'groups': groups, 'brand_applications': brand_apps,
            'kits': [label_row(s, v, placed_on_slug=ps, placed_on_title=pt) for s, v, ps, pt in kits] if page == 1 else [],
            'combinations': combos if page == 1 else [], 'singles': singles, 'substances': salts,
            'stated_moieties': stated, 'related': related,
            'trial_search': CTGOV_SEARCH.format('+'.join(m['name'].replace(' ', '+') for m in names)),
            'review_state': lp.REVIEW_STATE, 'checks': CHECKS}


def label_view(pcon, lcon, set_id):
    row = pcon.execute('SELECT l.version, p.slug, p.title FROM drug_page_label l JOIN drug_page p USING (page_key) '
                       'WHERE l.set_id=?', (set_id,)).fetchone()
    unassigned = None
    if row is None:
        u = pcon.execute('SELECT version, reason FROM unassigned_label WHERE set_id=?', (set_id,)).fetchone()
        if u is None:
            return None
        version, slug, page_title, unassigned = u[0], None, None, u[1]
    else:
        version, slug, page_title = row
    doc = _documents(lcon, [(set_id, version)]).get((set_id, version))
    if doc is None:
        return None
    sections = [{'ord': o, 'parent_ord': p, 'heading': h, 'code_name': c, 'text': t} for o, p, h, c, t in lcon.execute(
        'SELECT ord, parent_ord, heading, code_name, text FROM label_section WHERE set_id=? AND version=? AND method_version=? '
        'ORDER BY ord', (set_id, version, READER_METHOD))]
    depth = {}
    for s in sections:
        depth[s['ord']] = depth.get(s['parent_ord'], -1) + 1 if s['parent_ord'] is not None else 0
        s['depth'] = min(depth[s['ord']], 3)
    earlier = [v for v, in lcon.execute('SELECT version FROM label_document WHERE set_id=? AND method_version=? AND version<? '
                                        'ORDER BY version DESC', (set_id, READER_METHOD, version))]
    labeller = pcon.execute('SELECT labeller FROM label_labeller WHERE set_id=? AND version=?', (set_id, version)).fetchone()
    ings = [{'name': n, 'moiety': m, 'in_kit_part': bool(k)} for n, m, k in pcon.execute(
        'SELECT name, moiety_name, in_kit_part FROM label_ingredient_v2 WHERE set_id=? AND version=? ORDER BY name',
        (set_id, version))]
    return {'set_id': set_id, 'version': version, **doc, 'name': display_name(doc['title']), 'date': _date(doc['effective_time']),
            'labeller': labeller[0] if labeller else '', 'ingredients': ings, 'page_slug': slug, 'page_title': page_title,
            'unassigned_reason': unassigned, 'earlier_versions_in_release': earlier, 'sections': sections,
            'source_url': DAILYMED_VERSION.format(set_id, version), 'current_url': DAILYMED_SETID.format(set_id),
            'reader_method': READER_METHOD, 'review_state': lp.REVIEW_STATE, 'checks': CHECKS}


def unassigned(pcon, lcon):
    rows = pcon.execute('SELECT set_id, version, reason FROM unassigned_label ORDER BY set_id').fetchall()
    docs = _documents(lcon, [(s, v) for s, v, _ in rows])
    return [{'set_id': s, 'version': v, 'reason': r, 'name': display_name(docs.get((s, v), {}).get('title', '')),
             'marketing_categories': docs.get((s, v), {}).get('marketing_categories', [])} for s, v, r in rows]


def catalogue_links(path=CATALOGUE_LINKS_PATH, expected=CATALOGUE_LINKS_SHA256):
    raw = path.read_bytes()
    if __import__('hashlib').sha256(raw).hexdigest() != expected:
        raise ValueError('The catalogue to label pages file is missing or changed.')
    return {e['entity_id']: e['pages'] for e in json.loads(raw)['entries']}


def catalogue_reference_overrides(path=CATALOGUE_LINKS_PATH, expected=CATALOGUE_LINKS_SHA256):
    """Reference set IDs recorded in the catalogue file where the catalogue's own cited set ID is not in the release."""
    catalogue_links(path, expected)
    return {e['entity_id']: e['reference_set_id'] for e in json.loads(path.read_bytes())['entries'] if e.get('reference_set_id')}


def catalogue_label(pcon, lcon, entity_id, links=None, reference_set_id=None):
    """For a catalogue drug: its label pages, and from its reference label the boxed warning, warnings and precautions,
    and drug interactions sections with their subsections, verbatim. The reference label is the one the catalogue entry
    already cites (reference_set_id), in its newest version in the release, when it is on one of the drug's pages;
    otherwise the first label on the first page, and the result says so. None if the drug is not in the catalogue file."""
    pages = (links or catalogue_links()).get(entity_id)
    if pages is None:
        return None
    found = []
    for p in pages:
        row = pcon.execute('SELECT page_key, slug, title, n_labels FROM drug_page WHERE page_key=?', (p['unii'],)).fetchone()
        if row:
            found.append({'unii': row[0], 'slug': row[1], 'title': row[2], 'labels': row[3]})
    out = {'pages': found, 'label': None, 'sections': [], 'missing': [], 'reference_in_release': False, 'review_state': lp.REVIEW_STATE, 'checks': CHECKS}
    if not found:
        return out
    keys = [p['unii'] for p in found]
    chosen = None
    if reference_set_id:
        chosen = pcon.execute('SELECT set_id, version, group_name FROM drug_page_label WHERE set_id=? AND page_key IN (%s)'
                              % ','.join('?' * len(keys)), [reference_set_id.lower()] + keys).fetchone()
    out['reference_in_release'] = chosen is not None
    if chosen is None:
        chosen = pcon.execute('SELECT set_id, version, group_name FROM drug_page_label WHERE page_key=? ORDER BY rank LIMIT 1',
                              (keys[0],)).fetchone()
    lab = label_view(pcon, lcon, chosen[0])
    out['label'] = {k: lab[k] for k in ('set_id', 'version', 'name', 'labeller', 'date', 'source_url', 'application_numbers')}
    out['label']['brand'] = chosen[2] == lp.BRAND
    codes = {}
    for o, c in lcon.execute('SELECT ord, code FROM label_section WHERE set_id=? AND version=? AND method_version=?',
                             (lab['set_id'], lab['version'], READER_METHOD)):
        codes[o] = c
    wanted = dict(CATALOGUE_SECTIONS)
    keep, top = set(), {}
    for s in lab['sections']:  # sections come in document order, so a parent is seen before its subsections
        if s['parent_ord'] is None and codes.get(s['ord']) in wanted:
            keep.add(s['ord'])
            top[s['ord']] = wanted[codes[s['ord']]]
        elif s['parent_ord'] in keep:
            keep.add(s['ord'])
    titles = [t for _, t in CATALOGUE_SECTIONS]
    for r in sorted(top, key=lambda o: (titles.index(top[o]), o)):
        block = [s for s in lab['sections'] if s['ord'] in keep and _root(s, lab['sections']) == r]
        out['sections'].append({'title': top[r], 'sections': block})
    out['missing'] = [t for c, t in CATALOGUE_SECTIONS if t not in top.values()]
    return out


def _root(section, sections):
    by_ord = {s['ord']: s for s in sections}
    while section['parent_ord'] is not None:
        section = by_ord[section['parent_ord']]
    return section['ord']


def build_summary(report=None):
    r = report or lp.load_build_report()
    return {'built_on': r['built_on'], 'labels': r['summary']['labels_read'], 'pages': r['summary']['pages'],
            'unassigned': r['summary']['labels_unassigned'], 'manifest_sha256': r['manifest']['sha256']}


__all__ = ['LabelDataUnavailable', 'connect', 'catalogue_links', 'catalogue_label', 'index', 'drug_page', 'label_view', 'unassigned', 'build_summary',
           'PAGE_SIZE']
