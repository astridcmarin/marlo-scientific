"""Kit ingredient check for the drug pages (docs/DRUG_PAGES_PLAN.md, step 4): draw the kits, write the review sheet,
apply the rule.

The plan (intelligence_store/data/label_kit_ingredients_check_plan_v1.json) fixes the seed, the sample size and the
pass rule before the draw. The draw is deterministic: the same pages database and seed give the same kits.
"""
import hashlib
import json
import random
from pathlib import Path

from .label_pilot import lower_bound

PLAN_FILE = 'label_kit_ingredients_check_plan_v1.json'
PLAN_PATH = Path(__file__).parent / 'data' / PLAN_FILE
PLAN_SHA256 = '7fbcce040fb35922993b86bf52ed46dd7bc6f8da6dfb1d5e659996866a93e7af'  # locked 11 December 2026
# The draw of 11 December 2026 (after the plan was committed), with the review sheet built from it.
REVIEW_SHEET_PATH = Path(__file__).parent / 'data' / 'label_kit_check_review_sheet_v1.json'
REVIEW_SHEET_SHA256 = '402d96f241713c8e56ea94359c9c0f0c744151fdfd9f90e52f6b841f67cfaddb'
REVIEW_RECORD_PATH = Path(__file__).parent / 'data' / 'label_kit_check_review_record_v1.json'
REVIEW_RECORD_SHA256 = 'a7739453ac0cd124f11c0baebb758d21208a5ef26e2fa2d3d9a24789c7ffb44e'  # the owner's review, 11 December
SEED = 20261211
N_REVIEW = 20
N_SPARE = 10
VERDICTS = ('match', 'error', 'not_reviewable')
ERROR_KINDS = ('ingredient_missing', 'ingredient_not_active', 'moiety_wrong', 'not_on_a_page_it_belongs_to', 'other')


def load_plan(path=PLAN_PATH, expected=None):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != (expected or PLAN_SHA256):
        raise ValueError('The kit ingredient check plan is missing or changed.')
    return json.loads(raw)


def load_review_sheet(path=REVIEW_SHEET_PATH, expected=REVIEW_SHEET_SHA256):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('The kit check review sheet is missing or changed.')
    sheet = json.loads(raw)
    if sheet['plan_sha256'] != PLAN_SHA256 or sheet['seed'] != SEED:
        raise ValueError('The review sheet was not drawn under the locked plan.')
    return sheet


def load_review_record(path=REVIEW_RECORD_PATH, expected=REVIEW_RECORD_SHA256):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('The kit check review record is missing or changed.')
    record = json.loads(raw)
    drawn = [(it['draw'], it['set_id'], it['version']) for it in load_review_sheet()['items']]
    if [(it['draw'], it['set_id'], it['version']) for it in record['items']] != drawn:
        raise ValueError('The review record does not answer the drawn kits.')
    return record


def kit_frame(con):
    """Kits as placed on the pages: the newest version of each set ID whose active ingredients include a kit part's."""
    return [tuple(r) for r in con.execute(
        'SELECT l.set_id, l.version FROM label_labeller l JOIN drug_page_label p ON p.set_id = l.set_id AND '
        'p.version = l.version WHERE l.is_kit = 1 ORDER BY l.set_id')]


def draw_kits(con, seed=SEED, n=N_REVIEW + N_SPARE):
    frame = kit_frame(con)
    if len(frame) < n:
        raise ValueError(f'Only {len(frame)} kits; the plan draws {n}.')
    return [{'set_id': s, 'version': v} for s, v in random.Random(seed).sample(frame, n)]


def review_sheet(pages_con, label_con, draws):
    items = []
    for i, d in enumerate(draws, start=1):
        s, v = d['set_id'], d['version']
        title, cats, apps = label_con.execute(
            'SELECT title, marketing_categories, application_numbers FROM label_document WHERE set_id=? AND version=?',
            (s, v)).fetchone()
        labeller = pages_con.execute('SELECT labeller FROM label_labeller WHERE set_id=? AND version=?', (s, v)).fetchone()[0]
        ings = [dict(zip(('unii', 'name', 'moiety_unii', 'moiety_name', 'in_kit_part'), r)) for r in pages_con.execute(
            'SELECT unii, name, moiety_unii, moiety_name, in_kit_part FROM label_ingredient_v2 WHERE set_id=? AND version=? '
            'ORDER BY name, moiety_name', (s, v))]
        placed = pages_con.execute('SELECT p.title FROM drug_page_label l JOIN drug_page p USING (page_key) '
                                   'WHERE l.set_id=?', (s,)).fetchone()[0]
        listed = [r[0] for r in pages_con.execute('SELECT p.title FROM drug_page_kit k JOIN drug_page p USING (page_key) '
                                                  'WHERE k.set_id=? ORDER BY p.title', (s,))]
        items.append({'draw': i, 'set_id': s, 'version': v, 'label_title': title, 'labeller': labeller,
                      'marketing_categories': json.loads(cats), 'application_numbers': json.loads(apps),
                      'active_ingredients': ings, 'placed_on_page': placed, 'also_listed_on': listed,
                      'compare_with': f'https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={s}&version={v}',
                      'verdict': None, 'error_kind': None, 'note': None})
    return items


def evaluate(items):
    """Apply the locked rule: the first 20 items with a verdict other than not_reviewable are counted, in draw order;
    pass if all 20 match."""
    for it in items:
        if it['verdict'] not in VERDICTS:
            raise ValueError(f'Draw {it["draw"]}: verdict {it["verdict"]!r} is not one of {VERDICTS}.')
        if it['verdict'] == 'error' and it['error_kind'] not in ERROR_KINDS:
            raise ValueError(f'Draw {it["draw"]}: an error needs one of {ERROR_KINDS}.')
    counted = [it for it in sorted(items, key=lambda x: x['draw']) if it['verdict'] != 'not_reviewable'][:N_REVIEW]
    if len(counted) < N_REVIEW:
        return {'result': 'incomplete', 'counted': len(counted),
                'reason': f'fewer than {N_REVIEW} reviewable kits among the {len(items)} drawn'}
    errors = [it for it in counted if it['verdict'] == 'error']
    matches = N_REVIEW - len(errors)
    return {'result': 'pass' if not errors else 'fail', 'counted': N_REVIEW, 'errors': len(errors),
            'error_kinds': sorted({e['error_kind'] for e in errors}), 'accuracy': matches / N_REVIEW,
            'lower_bound_95': lower_bound(matches, N_REVIEW),
            'not_reviewable_used': sum(1 for it in items if it['verdict'] == 'not_reviewable')}
