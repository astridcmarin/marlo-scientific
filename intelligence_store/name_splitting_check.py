"""Check of combination-name splitting (decision 0010): draw matched parts, write the review sheet, apply the locked rule.

The plan (intelligence_store/data/trial_name_splitting_check_plan_v1.json) fixes the cohort, the seed, the sample size
and the pass rule before the method is run on the cohort. The draw is deterministic: the same report and seed give the
same parts.
"""
import hashlib
import json
from pathlib import Path

from .label_pilot import lower_bound
from .name_splitting import SPLIT_MATCHED, draw_parts

PLAN_FILE = 'trial_name_splitting_check_plan_v1.json'
PLAN_PATH = Path(__file__).parent / 'data' / PLAN_FILE
PLAN_SHA256 = '40105368404da68c45abcc6c4caf39cc0b3d58f06c1d66e2455941484fbabb7d'  # locked 15 December 2026
SEED = 20261215
N_REVIEW = 80
N_SPARE = 10
MAX_ERRORS = 2
VERDICTS = ('match', 'error', 'not_reviewable')
ERROR_KINDS = ('wrong_drug', 'split_broke_a_name', 'combination_page_wrong', 'other')


def load_plan(path=PLAN_PATH, expected=None):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != (expected or PLAN_SHA256):
        raise ValueError('The name splitting check plan is missing or changed.')
    return json.loads(raw)


def _target_text(part, page_titles):
    t = part['target']
    if t['kind'] in ('catalog', 'reviewed'):
        return {'kind': t['kind'], 'drug': t['name'], 'entity_id': t['entity_id']}
    return {'kind': 'label', 'pages': [page_titles.get(k, k) for k in t['pages']]}


def review_sheet(report, page_titles, seed=SEED, n=N_REVIEW + N_SPARE):
    by_key = {x['key']: x for x in report['names'] if x['status'] == SPLIT_MATCHED}
    items = []
    for i, (key, idx) in enumerate(draw_parts(report, seed, n), start=1):
        name = by_key[key]
        part = name['parts'][idx]
        items.append({'draw': i, 'name_key': key, 'part_index': idx, 'trial_name': name['label'],
                      'all_parts': [p['part'] for p in name['parts']], 'part': part['part'],
                      'linked_to': _target_text(part, page_titles),
                      'combination_pages': [page_titles.get(k, k) for k in name['combination_pages']],
                      'example_study': f'https://clinicaltrials.gov/study/{name["nct_ids"][0]}',
                      'studies': len(name['nct_ids']), 'verdict': None, 'error_kind': None, 'note': None})
    return items


def evaluate(items):
    """The locked rule: the first 80 items with a verdict other than not_reviewable are counted, in draw order; pass if
    at most 2 are errors (78 of 80 gives a Clopper-Pearson 95% lower bound of 0.913)."""
    for it in items:
        if it['verdict'] not in VERDICTS:
            raise ValueError(f'Draw {it["draw"]}: verdict {it["verdict"]!r} is not one of {VERDICTS}.')
        if it['verdict'] == 'error' and it['error_kind'] not in ERROR_KINDS:
            raise ValueError(f'Draw {it["draw"]}: an error needs one of {ERROR_KINDS}.')
    counted = [it for it in sorted(items, key=lambda x: x['draw']) if it['verdict'] != 'not_reviewable'][:N_REVIEW]
    if len(counted) < N_REVIEW:
        return {'result': 'incomplete', 'counted': len(counted),
                'reason': f'fewer than {N_REVIEW} reviewable parts among the {len(items)} drawn'}
    errors = [it for it in counted if it['verdict'] == 'error']
    matches = N_REVIEW - len(errors)
    return {'result': 'pass' if len(errors) <= MAX_ERRORS else 'fail', 'counted': N_REVIEW, 'errors': len(errors),
            'error_kinds': sorted({e['error_kind'] for e in errors}), 'accuracy': matches / N_REVIEW,
            'lower_bound_95': lower_bound(matches, N_REVIEW),
            'not_reviewable_used': sum(1 for it in items if it['verdict'] == 'not_reviewable')}
