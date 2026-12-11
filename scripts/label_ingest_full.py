"""Ingest the full DailyMed human prescription release into the label tables (docs/LABEL_INGEST_PLAN.md).

Reads the release parts (zip files, or the folders a browser unzipped them into) from $MARLO_DATA_DIR/dailymed/full-rx/, writes the manifest to manifests/ and the
database to label-db/, never into the repository. Run from the repository root:

    export MARLO_DATA_DIR=/Volumes/MarloData/marlo
    .venv/bin/python scripts/label_ingest_full.py check
    .venv/bin/python scripts/label_ingest_full.py all --release-note "DailyMed full release, parts last modified <date>"

Steps: check (open each part, count labels, sample document types); manifest (first pass); build (second pass,
from the manifest); verify (a 1% sample rebuilt separately must give identical rows). 'all' runs them in order and
stops at the first failure. Nothing is overwritten: each output file must not exist yet.
"""
import argparse
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from intelligence_store import data_paths, label_release as lr  # noqa: E402

MAX_UNREADABLE_SHARE = 0.01


def log(msg):
    print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)


def parts():
    ps = lr.list_parts(data_paths.subfolder('full_rx'))
    if not ps:
        sys.exit('No release parts (zip files or unzipped folders) in dailymed/full-rx/.')
    return ps


def write_new(path, data):
    if path.exists():
        sys.exit(f'{path} exists; nothing is overwritten.')
    path.write_bytes(data)


def cmd_check(_):
    rep = lr.check_release(parts())
    print(json.dumps(rep, indent=2))
    bad = [r for r in rep if 'error' in r]
    if bad:
        sys.exit(f'{len(bad)} part(s) cannot be opened.')
    return rep


def cmd_manifest(args):
    today = date.today().isoformat()
    man = lr.release_manifest(parts(), today, 'Full DailyMed human prescription release (decision 0007; plan docs/LABEL_INGEST_PLAN.md)',
                              args.release_note, progress=log)
    total = sum(p['label_zips'] for p in man['parts'])
    unreadable = sum(1 for r in man['refused'] if not r['reason'].startswith(('document type', 'repeats set')))
    raw = (json.dumps(man, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    path = data_paths.subfolder('manifests') / f'dailymed_rx_release_{today}_v1.json'
    write_new(path, raw)
    log(f'manifest {path.name}: {len(man["labels"])} labels, {len(man["refused"])} refused of {total}; '
        f'{len(raw) / 1e6:.1f} MB; sha256 {hashlib.sha256(raw).hexdigest()}')
    if total and unreadable / total > MAX_UNREADABLE_SHARE:
        sys.exit(f'{unreadable} of {total} label zips could not be read (more than {MAX_UNREADABLE_SHARE:.0%}); stop and investigate.')
    return path


def cmd_build(args, manifest_path=None):
    mpath = Path(manifest_path or args.manifest)
    raw = mpath.read_bytes()
    man = json.loads(raw)
    msha = hashlib.sha256(raw).hexdigest()
    db = data_paths.subfolder('label_db') / f'labels_{msha[:12]}.sqlite'
    con = lr.build_from_release(db, raw, data_paths.subfolder('full_rx'), progress=log)
    s = lr.summary(con, man)
    log(f'built {db.name}: {s["labels"]} labels, {s["sections"]} sections')
    keys = lr.sample_keys(man)
    sdb = data_paths.subfolder('label_db') / f'labels_{msha[:12]}_sample_rebuild.sqlite'
    scon = lr.build_from_release(sdb, raw, data_paths.subfolder('full_rx'), only=keys)
    same = lr.label_digest(con, keys) == lr.label_digest(scon, keys)
    con.commit()
    report = {'schema_version': 'label-ingest-build-report-v1', 'built_on': date.today().isoformat(),
              'manifest': {'file': mpath.name, 'sha256': msha, 'bytes': len(raw)},
              'parts': man['parts'], 'release_note': man.get('release_note'), 'database': {'file': db.name, 'bytes': db.stat().st_size},
              'summary': s, 'sample_rebuild': {'labels': len(keys), 'identical': same}}
    rpath = data_paths.subfolder('label_db') / f'labels_{msha[:12]}_build_report.json'
    write_new(rpath, (json.dumps(report, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(report, indent=2))
    if not same:
        sys.exit('The sample rebuild differs from the full build; stop and investigate.')
    log(f'done; send {rpath.name} back')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('check')
    m = sub.add_parser('manifest'); m.add_argument('--release-note', required=True)
    b = sub.add_parser('build'); b.add_argument('--manifest', required=True)
    a = sub.add_parser('all'); a.add_argument('--release-note', required=True)
    args = ap.parse_args()
    try:
        if args.cmd == 'check':
            cmd_check(args)
        elif args.cmd == 'manifest':
            cmd_manifest(args)
        elif args.cmd == 'build':
            cmd_build(args)
        else:
            cmd_check(args)
            cmd_build(args, cmd_manifest(args))
    except data_paths.DataDirError as exc:
        sys.exit(str(exc))


if __name__ == '__main__':
    main()
