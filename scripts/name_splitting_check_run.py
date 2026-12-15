"""Run combination-name splitting on cohort 1 and draw the check's sample, under the locked plan.

    DATABASE_URL="sqlite:///file:$PWD/instance/intelligence.db?mode=ro&uri=true" \\
    MARLO_DATA_DIR=/Volumes/MarloData/marlo PYTHONPATH=. python3 scripts/name_splitting_check_run.py OUTPUT_FOLDER

Reads the frozen cohort read-only and the drug pages database read-only (index digest checked). Writes, in
OUTPUT_FOLDER, the method's report on the cohort and the review sheet of 90 drawn parts. Nothing is overwritten.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

COHORT_ID = 1


def main(out):
    from app.app import app
    from intelligence_store import label_pages_view as lpv
    from intelligence_store import name_splitting as ns
    from intelligence_store import name_splitting_check as nc
    from intelligence_store.drug_aliases import load_alias_catalog, load_formatting_group_mappings, reconcile_drug_aliases
    from intelligence_store.summaries import summarize_cohort

    plan = nc.load_plan()
    out = Path(out)
    report_path, sheet_path = out / 'trial_name_splitting_report_v1.json', out / 'trial_name_splitting_review_sheet_v1.json'
    for p in (report_path, sheet_path):
        if p.exists():
            sys.exit(f'{p} exists; nothing is overwritten.')
    with app.app_context():
        summary = summarize_cohort(COHORT_ID)
        aliases, formatting = load_alias_catalog(), load_formatting_group_mappings()
        reconciled = reconcile_drug_aliases(summary, aliases, formatting)
    pcon, lcon = lpv.connect()
    terms = ns.label_terms(pcon)
    titles = dict(pcon.execute('SELECT page_key, title FROM drug_page'))
    report = ns.split_matches(reconciled, ns.vocabulary(aliases, formatting, terms), terms, ns.combination_pages(pcon))
    pcon.close(), lcon.close()
    report.update({'cohort': {'id': COHORT_ID, 'condition': summary['cohort'].get('condition'),
                              'scope': summary['cohort'].get('scope')},
                   'formatting_group_count': reconciled['formatting_group_count'],
                   'plan_sha256': nc.PLAN_SHA256, 'page_titles': {k: titles[k] for x in report['names'] for p in x['parts']
                                                                  if p['target'] and p['target']['kind'] == 'label'
                                                                  for k in p['target']['pages']}})
    sheet = {'schema_version': 'trial-name-splitting-review-sheet-v1', 'plan_sha256': nc.PLAN_SHA256, 'seed': nc.SEED,
             'report_sha256': report['report_sha256'], 'frame_size': len(ns.part_frame(report)),
             'counted': 'the first 80 reviewable parts in draw order; draws 81 to 90 are spares',
             'items': nc.review_sheet(report, titles, n=nc.N_REVIEW + nc.N_SPARE)}
    out.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    sheet_path.write_text(json.dumps(sheet, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('names_split_matched', 'names_partly_matched', 'studies_unmatched_before',
                                             'studies_gained', 'studies_unmatched_after', 'combination_pages_linked')}))
    print(f'frame {sheet["frame_size"]} parts; 90 drawn; plan {plan["plan_version"]}')


if __name__ == '__main__':
    main(sys.argv[1])
