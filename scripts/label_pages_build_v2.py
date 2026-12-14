"""Build the drug pages index v2: one page per active ingredient as coded (owner's choice, 14 December 2026).

    MARLO_DATA_DIR=/Volumes/MarloData/marlo python3 scripts/label_pages_build_v2.py

Reads the v1 pages database (pinned by its index digest) and the label database, both read-only. Copies the
ingredient pass's rows unchanged into label-pages/pages_<manifest>_v2.sqlite, checks that the copy is identical to the
source, builds the substance index and writes the build report beside it. No label is read again and nothing is
overwritten. Takes seconds.
"""
import hashlib
import json
import sqlite3
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from intelligence_store import data_paths, label_pages as lp, label_release as lr  # noqa: E402


def main():
    v1 = json.loads(lp.V1_BUILD_REPORT.read_bytes())
    if hashlib.sha256(lp.V1_BUILD_REPORT.read_bytes()).hexdigest() != lp.V1_BUILD_REPORT_SHA256:
        sys.exit('The v1 build report in the repository has changed; stop.')
    msha = v1['manifest']['sha256']
    if msha != lr.CURRENT_MANIFEST_SHA256:
        sys.exit('The v1 build names a different release manifest; stop.')
    out = data_paths.subfolder('label_pages')
    source = out / v1['database']['file']
    label_db = data_paths.subfolder('label_db') / v1['label_database']
    db = out / f'pages_{msha[:12]}_v2.sqlite'
    rpath = out / f'pages_{msha[:12]}_v2_build_report.json'
    for p in (db, rpath):
        if p.exists():
            sys.exit(f'{p} exists; nothing is overwritten.')
    src = sqlite3.connect(f'file:{source}?mode=ro', uri=True)
    if lp.index_digest(src) != v1['index_digest']:
        sys.exit(f'{source.name} does not match the v1 build; stop.')
    t = time.time()
    con = lp.copy_ingredients(source, db)
    keys = [tuple(r) for r in src.execute('SELECT set_id, version FROM label_labeller')]
    same = lp.ingredient_digest(con, keys) == lp.ingredient_digest(src, keys)
    src.close()
    digest = lp.build_index(con, label_db, unit='substance') if same else None
    report = {'schema_version': 'drug-pages-build-report-v1', 'built_on': date.today().isoformat(),
              'method_version': lp.METHOD_VERSION, 'index_version': lp.INDEX_VERSION_V2,
              'decision': 'One page per active ingredient as coded on the label, chosen by the owner on 14 December 2026 '
                          'because labels state the active moiety inconsistently (docs/DRUG_PAGES_PLAN.md).',
              'manifest': {'file': v1['manifest']['file'], 'sha256': msha}, 'label_database': label_db.name,
              'source_pages_database': {'file': source.name, 'index_digest': v1['index_digest']},
              'database': {'file': db.name, 'bytes': db.stat().st_size},
              'gates': {'v1_equality_failures': v1['gates']['v1_equality_failures'],
                        'sample_rebuild': v1['gates']['sample_rebuild'],
                        'ingredient_rows_copied_identical': {'labels': len(keys), 'identical': same}},
              'summary': lp.report(con), 'index_digest': digest, 'seconds': round(time.time() - t, 1)}
    con.close()
    rpath.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
    print(json.dumps({k: report[k] for k in ('gates', 'summary', 'index_digest')}, indent=2, ensure_ascii=False))
    if digest is None:
        sys.exit('The copied ingredient rows differ from the source; the index was not built.')


if __name__ == '__main__':
    main()
