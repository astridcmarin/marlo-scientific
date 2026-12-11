"""Full DailyMed prescription release: manifest and label tables from the release's part files (decision 0009).

DailyMed publishes the human prescription release as several part files. Each part is a zip that holds one zip
per label, the same per-label zip the pilot used. A browser may unzip a part on download into a folder of those
per-label zips; a folder is read the same way. This module reads the parts in a fixed order (parts by name,
members by name), so the same files always give the same manifest and the same tables.

A zipped part is identified by the SHA-256 of its file. A folder part is identified by the SHA-256 of its listing:
one line "member<TAB>sha256 of the member" per label zip, in member order (method folder-listing-v1).

Two passes, as decision 0009 requires:
1. release_manifest reads every label once and writes the manifest: each part's checksum, and per label its
   set ID, version, marketing data, ingredients, the member it came from and the checksums of its zip and XML.
   A member that cannot be read, is not a human prescription label, or repeats a label version already listed
   is recorded under 'refused' with its reason, never dropped silently.
2. build_from_release builds the tables from the manifest, checking each part's checksum before reading it and
   each label's zip and XML checksums before inserting it.
"""
import hashlib
import json
import sqlite3
import zipfile
from pathlib import Path

from .label_store import MANIFEST_SCHEMA, create, insert_label, sha256_file
from .spl_labels import RX_DOCUMENT_CODE, SplError, read_label, xml_from_zip

RELEASE_MANIFEST_SCHEMA = 'dailymed-release-manifest-v1'

# The ingested release (10 December 2026). The build report is pinned here; the manifest and the database are on the
# owner's MarloData drive (decision 0009, amended) and are identified by the checksums the report records.
CURRENT_BUILD_REPORT = Path(__file__).parent / 'data' / 'dailymed_rx_release_2026-12-10_build_report_v1.json'
CURRENT_BUILD_REPORT_SHA256 = 'faf32fa6796872d0808da7516b4c06a7e4eccc59893dd396e8db244763f0af8b'
CURRENT_MANIFEST_SHA256 = 'de0bbe3fb8a91c0b1e3129a161296bf6501d942de3d06c2d188a574988adbe30'


def load_build_report(path=CURRENT_BUILD_REPORT, expected=CURRENT_BUILD_REPORT_SHA256):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('The label release build report is missing or changed.')
    report = json.loads(raw)
    if report['manifest']['sha256'] != CURRENT_MANIFEST_SHA256:
        raise ValueError('The build report names a different manifest.')
    return report


def check_manifest_file(path):
    """True if a manifest file on the drive is the one the pinned build report names."""
    return sha256_file(path) == CURRENT_MANIFEST_SHA256


FOLDER_DIGEST_METHOD = 'folder-listing-v1'


def label_members(part_path):
    """Names of the per-label zips inside a release part (a zip, or a folder it was unzipped into), in name order."""
    part_path = Path(part_path)
    if part_path.is_dir():
        return sorted(p.name for p in part_path.iterdir() if p.is_file() and p.name.lower().endswith('.zip'))
    with zipfile.ZipFile(part_path) as z:
        return sorted(n for n in z.namelist() if n.lower().endswith('.zip') and not n.endswith('/'))


class _Part:
    """Read access to one part, zipped or unzipped."""

    def __init__(self, path):
        self.path = Path(path)
        self.is_dir = self.path.is_dir()
        self._zip = None if self.is_dir else zipfile.ZipFile(self.path)

    def read(self, member):
        return (self.path / member).read_bytes() if self.is_dir else self._zip.read(member)

    def close(self):
        if self._zip:
            self._zip.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _listing_digest(lines):
    return hashlib.sha256(''.join(f'{m}\t{h}\n' for m, h in lines).encode('utf-8')).hexdigest()


def _part_size(path):
    path = Path(path)
    return sum(p.stat().st_size for p in path.iterdir() if p.is_file()) if path.is_dir() else path.stat().st_size


def list_parts(folder):
    """The release parts in a folder: zip files and subfolders, by name."""
    return sorted(p for p in Path(folder).iterdir() if (p.is_dir() or p.suffix.lower() == '.zip') and not p.name.startswith('.'))


def check_release(part_paths, sample=50):
    """A quick look before the long passes: each part opens as a zip, how many label zips it holds, and whether
    its first few labels read as human prescription labels. Reads at most `sample` labels per part."""
    report = []
    for p in sorted(Path(x) for x in part_paths):
        entry = {'part': p.name, 'kind': 'folder' if p.is_dir() else 'zip', 'bytes': _part_size(p)}
        try:
            names = label_members(p)
        except zipfile.BadZipFile as exc:
            entry['error'] = f'not a readable zip: {exc}'
            report.append(entry)
            continue
        entry['label_zips'] = len(names)
        if not names:
            entry['error'] = 'no label zips'
        types = {}
        with _Part(p) as z:
            for n in names[:sample]:
                try:
                    _, xml = xml_from_zip(z.read(n))
                    code = read_label(xml)['document_type_code']
                except (SplError, ValueError) as exc:
                    code = f'unreadable ({type(exc).__name__})'
                types[code] = types.get(code, 0) + 1
        entry['sampled_document_types'] = types
        report.append(entry)
    return report


def release_manifest(part_paths, created_on, purpose, release_note, progress=None):
    parts, labels, refused, seen = [], [], [], set()
    for p in sorted(Path(x) for x in part_paths):
        names = label_members(p)
        listing = []
        with _Part(p) as z:
            for i, n in enumerate(names):
                raw = z.read(n)
                zsha = hashlib.sha256(raw).hexdigest()
                listing.append((n, zsha))
                base = {'part_name': p.name, 'member': n, 'zip_sha256': zsha}
                try:
                    member, xml = xml_from_zip(raw)
                    lab = read_label(xml)
                except (SplError, ValueError) as exc:
                    refused.append({**base, 'reason': str(exc)})
                    continue
                if lab['document_type_code'] != RX_DOCUMENT_CODE:
                    refused.append({**base, 'reason': f'document type {lab["document_type_code"]}, not {RX_DOCUMENT_CODE}'})
                    continue
                key = (lab['set_id'], lab['version'])
                if key in seen:
                    refused.append({**base, 'reason': f'repeats set {key[0]} version {key[1]}, already listed'})
                    continue
                seen.add(key)
                labels.append({'set_id': lab['set_id'], 'version': lab['version'], 'effective_time': lab['effective_time'],
                               'title': lab['title'], 'marketing_categories': lab['marketing_categories'],
                               'category_class': lab['category_class'], 'application_numbers': lab['application_numbers'],
                               'ingredients': lab['ingredients'], 'part_name': p.name, 'member': n, 'zip_sha256': zsha,
                               'xml_member': member, 'xml_sha256': lab['xml_sha256'], 'method_version': lab['method_version']})
                if progress and (i + 1) % 1000 == 0:
                    progress(f'{p.name}: {i + 1} of {len(names)}')
        if p.is_dir():
            parts.append({'part_name': p.name, 'kind': 'folder', 'part_sha256': _listing_digest(listing),
                          'digest_method': FOLDER_DIGEST_METHOD, 'bytes': _part_size(p), 'label_zips': len(names)})
        else:
            parts.append({'part_name': p.name, 'kind': 'zip', 'part_sha256': sha256_file(p), 'bytes': _part_size(p),
                          'label_zips': len(names)})
    return {'schema_version': RELEASE_MANIFEST_SCHEMA, 'label_schema': MANIFEST_SCHEMA, 'created_on': created_on,
            'purpose': purpose, 'source': 'DailyMed full release, human prescription labels', 'release_note': release_note,
            'parts': parts, 'labels': sorted(labels, key=lambda l: (l['set_id'], l['version'])), 'refused': refused}


def build_from_release(db_path, manifest_raw, part_dir, only=None, progress=None):
    """Build the tables from a release manifest (its exact bytes) and the parts it names. `only`, a set of
    (set_id, version), limits the build to those labels: used for the sample rebuild."""
    if Path(db_path).exists():
        raise FileExistsError(f'{db_path} exists; a build never writes into an existing database.')
    manifest = json.loads(manifest_raw)
    if manifest.get('schema_version') != RELEASE_MANIFEST_SCHEMA:
        raise ValueError('Unknown release manifest schema.')
    msha = hashlib.sha256(manifest_raw).hexdigest()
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
            names = label_members(path)
            with _Part(path) as z:
                listing = [(n, hashlib.sha256(z.read(n)).hexdigest()) for n in names]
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
                lab = read_label(xml)
                if lab['xml_sha256'] != e['xml_sha256'] or (lab['set_id'], lab['version']) != (e['set_id'], e['version']):
                    raise ValueError(f'{part_name}/{e["member"]}: XML does not match the manifest.')
                insert_label(con, lab, msha)
                done += 1
                if progress and done % 1000 == 0:
                    progress(f'built {done} labels')
    return con


def label_digest(con, keys):
    """SHA-256 over the rows of the given labels, excluding the manifest checksum column, so a sample rebuild
    can be compared with the full build."""
    h = hashlib.sha256()
    for set_id, version in sorted(keys):
        for table, order in (('label_document', 'method_version'), ('label_section', 'method_version, ord'),
                             ('label_ingredient', 'method_version, unii')):
            rows = con.execute(f'SELECT * FROM {table} WHERE set_id=? AND version=? ORDER BY {order}', (set_id, version))
            for row in rows:
                row = list(row)
                if table == 'label_document':
                    row[2] = None
                h.update(json.dumps([table, row], ensure_ascii=False).encode('utf-8'))
    return h.hexdigest()


def sample_keys(manifest, fraction=0.01, minimum=50):
    """A deterministic sample of label versions for the rebuild check: every label whose set ID's SHA-256 falls in
    the lowest `fraction` of the range, topped up to `minimum` in set ID order."""
    labels = manifest['labels']
    picked = [l for l in labels if int(hashlib.sha256(l['set_id'].encode()).hexdigest()[:8], 16) < fraction * 0x100000000]
    if len(picked) < minimum:
        rest = [l for l in labels if l not in picked]
        picked += rest[:minimum - len(picked)]
    return {(l['set_id'], l['version']) for l in picked}


def summary(con, manifest):
    n = lambda q: con.execute(q).fetchone()[0]
    return {'parts': len(manifest['parts']), 'label_zips': sum(p['label_zips'] for p in manifest['parts']),
            'labels': n('SELECT COUNT(*) FROM label_document'), 'refused': len(manifest['refused']),
            'refused_by_reason': _reasons(manifest['refused']),
            'sections': n('SELECT COUNT(*) FROM label_section'),
            'sections_without_text': n("SELECT COUNT(*) FROM label_section WHERE text = ''"),
            'labels_without_any_text': n("SELECT COUNT(*) FROM label_document d WHERE NOT EXISTS (SELECT 1 FROM label_section s "
                                         "WHERE s.set_id = d.set_id AND s.version = d.version AND s.text != '')"),
            'brand': n("SELECT COUNT(*) FROM label_document WHERE category_class = 'brand'"),
            'generic': n("SELECT COUNT(*) FROM label_document WHERE category_class = 'generic'"),
            'other': n("SELECT COUNT(*) FROM label_document WHERE category_class = 'other'"),
            'ingredients': n('SELECT COUNT(DISTINCT unii) FROM label_ingredient')}


def _reasons(refused):
    out = {}
    for r in refused:
        k = r['reason'].split(':')[0].split(',')[0][:60]
        out[k] = out.get(k, 0) + 1
    return out
