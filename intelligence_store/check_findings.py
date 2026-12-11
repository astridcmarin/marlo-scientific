"""What the checks found: every locked check on the platform in one line, failures included.

Reads the pinned findings file (one line per check report, written from the reports and scorecard summaries) and joins
the dataset ledger, which says whether each check was blind. Nothing is computed. The view refuses to build if a
findings line points at a report that has changed, or if the ledger lists a report with no findings line.
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

from .dataset_ledger import BLIND_ROLES, LEDGER_SHA256, load_ledger
from .patient_state import digest

ROOT = Path(__file__).resolve().parent.parent
FINDINGS_PATH = Path(__file__).parent / 'data' / 'check_findings_v16.json'
FINDINGS_SHA256 = 'd8bee3f90f9aea0f76371be27cd0aa70c1f5fc966dcec8e0420d2b4abdf700a1'
# Superseded, kept unchanged: check_findings_v15.json (v16 adds the kit ingredient check)
FINDINGS_V15_SHA256 = '63853d80d3dfd6688c2aa1bf82a625cb9b0a7a9ee2e19760078abf71d32f846c'
# Superseded, kept unchanged: check_findings_v14.json (v15 adds the label ingestion pilot result)
FINDINGS_V14_SHA256 = '20447d34f9494d3a3e4b39b702a3bbcea76dbc9846a4a648b2ad71f6000795b1'
# Superseded, kept unchanged: check_findings_v13.json (v14 adds the blind NCT01801436 bortezomib result)
FINDINGS_V13_SHA256 = 'aa67fd3147abf2957f1f856662a3aa57603af855e6fb2b66d321bd9d7a9c27b9'
# Superseded, kept unchanged: check_findings_v12.json (v13 adds the carfilzomib label-consistency result)
FINDINGS_V12_SHA256 = '9cb588dff823fbe10ef0206d287b9479e4ba0d386c86f4bfa0db9a46f012fca9'
# Superseded, kept unchanged: check_findings_v11.json (v12 adds the eligibility second-annotation round two result)
FINDINGS_V11_SHA256 = '1329a0d242379ae1e851cfd74942173790c324c1963b4f379b85593f9a92328b'
# Superseded, kept unchanged: check_findings_v10.json (v11 adds acceptance rule v2 for Gupta and Luo)
FINDINGS_V10_SHA256 = 'b104c8680c8d851ffc593600da528cbbe3c0dcd4d6b245248970b727d52b4d23'
# Superseded, kept unchanged: check_findings_v9.json (v10 adds the adjudication result)
FINDINGS_V9_SHA256 = 'e4bf64999e6840aa70ed5010c78c64f715d755224450f0d32e0a3f4311cb8fc3'
# Superseded, kept unchanged: check_findings_v8.json (v9 adds the second-annotation agreement result)
FINDINGS_V8_SHA256 = 'cbc396f1947ef1ae75317388c8bf6ec92429c5bfad14f955000d597db6f98c5a'
# Superseded, kept unchanged: check_findings_v7.json (v8 adds the reference re-reading result)
FINDINGS_V7_SHA256 = '6df8c7fd8c773f04828b3cd2bbdd6d966c7922dcc2b4c50a575dc7a2bf527e6e'
# Superseded, kept unchanged: check_findings_v6.json (v7 rewords the Track C headline after the outside review)
FINDINGS_V6_SHA256 = '52a4ba422c41cebf05abdce970d9614ad4c4aee7322799c4039846c101c19a61'
# Superseded, kept unchanged: check_findings_v5.json (v6 adds the blind Track C check)
FINDINGS_V5_SHA256 = '9079dd3890caf2af72c9255891c7e47a520090f58aa4194ab5b0009fd9f49ab6'
# Superseded, kept unchanged: check_findings_v4.json (v5 adds the blind v2 eligibility check)
FINDINGS_V4_SHA256 = 'ce0478a3c7c6bb43e69ffa09cb14a768706be11467edb1a84572ad6896b9ebd5'
# Superseded, kept unchanged: check_findings_v3.json (v4 adds acceptance rule v2 and a rule line for every check)
FINDINGS_V3_SHA256 = '39cda90c1ebb6afa80d9dbb47a66ddb98acb20dac2f3e5bcf4f4a05ea3f40332'
# Superseded, kept unchanged: check_findings_v2.json (v3 adds 2.0e)
FINDINGS_V2_SHA256 = 'b9beb8a6f1b9d50837fcfae4a96850fa8e006cfed12563d9a43236cdc7f3919b'
# Superseded, kept unchanged for traceability: check_findings_v1.json (two headlines corrected in v2)
FINDINGS_V1_SHA256 = '6f7ecdbfa2991d94a87588711f4eb029dd50d6573a5fd07968738d7014f7b0b8'
TONE = {'consistent': 'ok', 'passed': 'ok', 'mixed': 'warn', 'not_adopted': 'warn', 'inconclusive': 'neutral',
        'disagrees': 'gap', 'failed': 'gap'}
BLINDNESS_LABEL = {'checked_blind': 'Blind', 'checked_blind_with_deviation': 'Prespecified, with a recorded deviation; outcome largely known beforehand',
                   'checked_not_blind': 'Not blind: data seen before the plan', 'tuned_on': 'Not blind: data seen before the plan',
                   'built_from': 'Not blind: data seen before the plan',
                   'reproduction': "Reproduction: the model's own source data", 'compared_model_to_model': 'Model to model'}
BLINDNESS_ORDER = ('checked_blind', 'checked_blind_with_deviation', 'compared_model_to_model', 'reproduction',
                   'checked_not_blind', 'tuned_on', 'built_from')


class FindingsError(ValueError):
    pass


def load_findings():
    raw = FINDINGS_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FINDINGS_SHA256:
        raise FindingsError('The findings file is missing or changed; a change needs a new version.')
    return json.loads(raw)


def _blindness(report, ledger):
    roles = {u['role'] for u in ledger['uses'] if u['report'] == report}
    role = next((r for r in BLINDNESS_ORDER if r in roles), None)
    if role is None:
        raise FindingsError(f'{report} is not in the dataset ledger.')
    return role


def subject_drug_matches(subject, drug_id):
    """Whether a findings subject (a model or tool id) belongs to a drug: its id starts with the drug's, or it is
    that drug's label-based curve."""
    return subject.startswith(drug_id + '_') or subject == 'label_exposure_' + drug_id


def findings_for_drug(drug_id, view=None):
    """The findings rows whose subjects belong to one drug, in the order the findings page shows them."""
    view = view or findings_view()
    return [r for area in view['areas'] for r in area['rows']
            if any(subject_drug_matches(s, drug_id) for s in r['subjects'])]


def findings_view():
    doc, ledger = load_findings(), load_ledger()
    listed = {f['report'] for f in doc['findings']}
    missing = {u['report'] for u in ledger['uses'] if u['report']} - listed
    if missing:
        raise FindingsError(f'Checks in the dataset ledger without a findings line: {sorted(missing)}')
    rows = []
    for f in doc['findings']:
        path = ROOT / f['report']
        intact = path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == f['report_file_sha256']
        if not intact:
            raise FindingsError(f"{f['report']} is missing or changed since its findings line was written.")
        role = _blindness(f['report'], ledger)
        rows.append(dict(f, tone=TONE[f['outcome']], outcome_label=doc['outcomes'][f['outcome']], blindness=role,
                         blindness_label=BLINDNESS_LABEL[role], blind=role in BLIND_ROLES, report_name=Path(f['report']).name))
    areas = []
    for area in dict.fromkeys(r['area'] for r in rows):
        items = sorted((r for r in rows if r['area'] == area), key=lambda r: r['date'])
        areas.append({'area': area, 'rows': items})
    counts = Counter(r['tone'] for r in rows)
    view = {'schema_version': 'check-findings-view-v1', 'findings_version': doc['findings_version'], 'findings_sha256': FINDINGS_SHA256,
            'ledger_sha256': LEDGER_SHA256, 'purpose': doc['purpose'], 'total': len(rows),
            'counts': {'ok': counts['ok'], 'warn': counts['warn'], 'gap': counts['gap'], 'neutral': counts['neutral']},
            'blind': sum(r['blind'] for r in rows), 'areas': areas, 'outcomes': doc['outcomes']}
    view['view_sha256'] = digest(view)
    return view
