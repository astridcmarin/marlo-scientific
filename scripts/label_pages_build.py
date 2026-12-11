"""Build the drug pages index from the label release: ingredient pass, gates and page index (docs/DRUG_PAGES_PLAN.md).

Run from the repository root on the iMac, with the MarloData drive connected:

    export MARLO_DATA_DIR=/Volumes/MarloData/marlo
    mkdir -p "$MARLO_DATA_DIR/label-pages"
    .venv/bin/python scripts/label_pages_build.py

It reads the pinned release manifest from manifests/, checks it against the checksum pinned in the repository, opens
the label database in label-db/ read-only, re-reads every label zip from dailymed/full-rx/ (checksums first) and writes
label-pages/pages_<manifest>_v1.sqlite and its build report. Nothing is overwritten and the label database is not
changed. It stops, with the reason, if any gate fails:
- a label that is not a kit gives different ingredient substances than spl-text-v1, or a kit loses one;
- a 1% sample of labels, read again into a separate database, gives different rows.
"""
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from intelligence_store import data_paths, label_pages as lp, label_release as lr  # noqa: E402

MANIFEST = 'dailymed_rx_release_2026-12-10_v1.json'


def log(msg):
    print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)


def main():
    mpath = data_paths.subfolder('manifests') / MANIFEST
    raw = mpath.read_bytes()
    msha = hashlib.sha256(raw).hexdigest()
    if msha != lr.CURRENT_MANIFEST_SHA256:
        sys.exit(f'{mpath.name} does not match the manifest pinned in the repository; stop.')
    label_db = data_paths.subfolder('label_db') / f'labels_{msha[:12]}.sqlite'
    out = data_paths.subfolder('label_pages')
    db = out / f'pages_{msha[:12]}_v1.sqlite'
    sdb = out / f'pages_{msha[:12]}_v1_sample_rebuild.sqlite'
    rpath = out / f'pages_{msha[:12]}_v1_build_report.json'
    for p in (db, sdb, rpath):
        if p.exists():
            sys.exit(f'{p} exists; nothing is overwritten.')
    man = json.loads(raw)
    parts = data_paths.subfolder('full_rx')
    log(f'ingredient pass over {len(man["labels"])} labels')
    con = lp.ingredient_pass(db, raw, parts, progress=log)
    failures = lp.v1_equality_failures(con, label_db)
    log(f'equality gate: {len(failures)} labels differ from spl-text-v1')
    keys = lr.sample_keys(man)
    scon = lp.ingredient_pass(sdb, raw, parts, only=keys)
    same = lp.ingredient_digest(con, keys) == lp.ingredient_digest(scon, keys)
    scon.close()
    log(f'sample rebuild of {len(keys)} labels identical: {same}')
    digest = lp.build_index(con, label_db) if not failures and same else None
    report = {'schema_version': 'drug-pages-build-report-v1', 'built_on': date.today().isoformat(),
              'method_version': lp.METHOD_VERSION, 'index_version': lp.INDEX_VERSION,
              'manifest': {'file': mpath.name, 'sha256': msha}, 'label_database': label_db.name,
              'database': {'file': db.name, 'bytes': db.stat().st_size},
              'gates': {'v1_equality_failures': len(failures), 'v1_equality_examples': failures[:20],
                        'sample_rebuild': {'labels': len(keys), 'identical': same}},
              'summary': lp.report(con), 'index_digest': digest}
    con.close()
    rpath.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
    print(json.dumps({k: report[k] for k in ('gates', 'summary', 'index_digest')}, indent=2, ensure_ascii=False))
    if digest is None:
        sys.exit('A gate failed; the page index was not built. Send the build report back.')
    log(f'done; send {rpath.name} back')


if __name__ == '__main__':
    main()
