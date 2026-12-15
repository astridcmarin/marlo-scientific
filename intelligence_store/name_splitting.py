"""Trial-to-drug matching by splitting combination names (decision 0010), method drug-aliases-split-v1.

A new method beside drug-aliases-v1.2, not an edit of it. It is applied only to names that drug-aliases-v1.2 leaves
unmatched, so every match made today stays exactly as it is (tests/test_alias_matching_regression.py).

Rules, approved by the owner on 15 December 2026 and fixed in the locked plan
(intelligence_store/data/trial_name_splitting_check_plan_v1.json):
- A name is split on these separators only: comma, semicolon, "+", "&", "/", and the words "and", "plus", "with".
- Every part must match exactly, after case and spacing are normalised as today (intervention_names.name_key), one of:
  a catalogue alias, an owner-reviewed formatting-group name, or a label term (the ingredient name or the stated active
  moiety of a single-ingredient drug page). No spelling correction, no fuzzy matching, no pharmacology.
- If every part matches, the name is "split-matched" and its studies are linked to each part's drug. If only some parts
  match, the name is "partly matched": shown, not linked.
- Fixed-combination products: when one label-page candidate per part together form a combination drug page, that page
  is linked as well.
"""
import hashlib
import itertools
import json
import re
from collections import defaultdict

from .intervention_names import name_key

METHOD_VERSION = 'drug-aliases-split-v1'
SEPARATORS = (',', ';', '+', '&', '/', 'and', 'plus', 'with')
_SPLIT = re.compile(r'\s*(?:,|;|\+|&|/|\band\b|\bplus\b|\bwith\b)\s*', re.IGNORECASE)
SPLIT_MATCHED, PARTLY_MATCHED = 'split-matched', 'partly-matched'


def split_name(label):
    """The parts of a name, split on the fixed separators; empty parts dropped. One part means no split."""
    return [p.strip() for p in _SPLIT.split(label or '') if p and p.strip()]


def label_terms(pages_con):
    """Label vocabulary from the drug pages database: name_key of each single-ingredient page's ingredient names and
    stated moiety names, to the page keys they occur on."""
    terms = defaultdict(set)
    for name, moiety, key in pages_con.execute(
            'SELECT i.name, i.moiety_name, l.page_key FROM label_ingredient_v2 i JOIN drug_page_label l '
            'ON l.set_id = i.set_id AND l.version = i.version JOIN drug_page d ON d.page_key = l.page_key '
            'WHERE d.n_moieties = 1'):
        for n in (name, moiety):
            k = name_key(n or '')
            if k:
                terms[k].add(key)
    return {k: sorted(v) for k, v in terms.items()}


def combination_pages(pages_con):
    return {k for k, in pages_con.execute('SELECT page_key FROM drug_page WHERE n_moieties > 1')}


def vocabulary(alias_catalog, formatting_catalog, terms):
    """name_key -> target. Catalogue aliases first, then reviewed names, then label terms (the same precedence as today)."""
    vocab = {}
    for k, e in alias_catalog['alias_index'].items():
        vocab[k] = {'kind': 'catalog', 'entity_id': e['id'], 'name': e['canonical_name']}
    for k, e in formatting_catalog['mapping_index'].items():
        vocab.setdefault(k, {'kind': 'reviewed', 'entity_id': e['entity_id'], 'name': e['canonical_name']})
    for k, pages in terms.items():
        vocab.setdefault(k, {'kind': 'label', 'pages': pages})
    return vocab


def match_part(part, vocab, terms):
    k = name_key(part)
    target = vocab.get(k)
    return {'part': part, 'key': k, 'target': target, 'label_pages': terms.get(k, [])}


def split_matches(reconciled, vocab, terms, combos):
    """Apply the method to the names drug-aliases-v1.2 left unmatched. Returns a report; nothing already matched changes."""
    already = {n for g in reconciled['groups'] if g['mapping_status'] != 'unmapped' for n in g['nct_ids']}
    names = []
    for g in reconciled['groups']:
        if g['mapping_status'] != 'unmapped':
            continue
        parts = split_name(g['label'])
        if len(parts) < 2:
            continue
        matched = [match_part(p, vocab, terms) for p in parts]
        status = SPLIT_MATCHED if all(m['target'] for m in matched) else (
            PARTLY_MATCHED if any(m['target'] for m in matched) else None)
        if status is None:
            continue
        linked_combos = []
        if status == SPLIT_MATCHED and all(m['label_pages'] for m in matched):
            for choice in itertools.product(*[m['label_pages'] for m in matched]):
                key = '+'.join(sorted(set(choice)))
                if key in combos and key not in linked_combos:
                    linked_combos.append(key)
        names.append({'key': g['key'], 'label': g['label'], 'status': status, 'nct_ids': g['nct_ids'],
                      'parts': matched, 'combination_pages': sorted(linked_combos)})
    gained = {n for x in names if x['status'] == SPLIT_MATCHED for n in x['nct_ids']} - already
    unmatched_before = {n for g in reconciled['groups'] for n in g['nct_ids']} - already
    report = {'method_version': METHOD_VERSION, 'separators': list(SEPARATORS),
              'names_split_matched': sum(x['status'] == SPLIT_MATCHED for x in names),
              'names_partly_matched': sum(x['status'] == PARTLY_MATCHED for x in names),
              'studies_unmatched_before': len(unmatched_before), 'studies_gained': len(gained),
              'studies_unmatched_after': len(unmatched_before - gained),
              'combination_pages_linked': sum(len(x['combination_pages']) for x in names),
              'names': names}
    report['report_sha256'] = hashlib.sha256(json.dumps(report, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return report


def part_frame(report):
    """The sampling frame of the check: every part of every split-matched name, in a fixed order."""
    return [(x['key'], i) for x in sorted(report['names'], key=lambda x: x['key'])
            if x['status'] == SPLIT_MATCHED for i in range(len(x['parts']))]


def draw_parts(report, seed, n):
    import random
    frame = part_frame(report)
    if len(frame) < n:
        raise ValueError(f'Only {len(frame)} matched parts; the plan draws {n}.')
    return random.Random(seed).sample(frame, n)
