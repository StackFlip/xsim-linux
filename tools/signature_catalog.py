"""Prepare immutable signature evidence. No crypto or mutable trust lookup at boot.

Reuses the established v2 page, CMS and pinned Apple-chain predicates. External
bundle metadata is raw, descriptor-read input, never a plist reserialization.
At-load only: no continuous memory integrity or AMFI authorization is claimed.
"""
import argparse
import base64
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import time
from tools import validate_apple_software_signing_v2 as v

POLICY = 'xsim-catalog-at-load-v1'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_regular(path, limit=512*1024*1024):
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError('unsupported file type or size')
        data = stream.read(limit+1)
        after = os.fstat(stream.fileno())
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('input changed during read')
        return data


def executable(path):
    """Inventory MH_EXECUTE even if its format later proves unsupported."""
    with path.open('rb') as f:
        head = f.read(4096)
        if head[:4] == b'\xca\xfe\xba\xbe' and len(head) >= 8:
            count = struct.unpack_from('>I', head, 4)[0]
            if not 0 < count <= 32 or 8+20*count > len(head):
                return False
            for i in range(count):
                cpu, _, offset, _, _ = struct.unpack_from('>5I', head, 8+20*i)
                if cpu == 0x1000007:
                    f.seek(offset)
                    head = f.read(16)
                    break
        return len(head) >= 16 and head[:4] == b'\xcf\xfa\xed\xfe' and struct.unpack_from('<I', head, 12)[0] == 2


def components(path, root):
    """Only adjacent unambiguous flat Simulator bundle layouts are supported."""
    parent = path.parent
    if parent.suffix not in ('.app', '.xpc', '.appex', '.bundle'):
        return None
    result = {}
    for slot, relative in ((1, 'Info.plist'), (3, '_CodeSignature/CodeResources')):
        p = parent / relative
        if p.exists():
            if not p.resolve().is_relative_to(root.resolve()):
                raise ValueError('bundle component escapes runtime')
            result[slot] = read_regular(p, 16*1024*1024)
    return result or None


def verify(image, root_der, bundle=None):
    checks = {}
    try:
        v.require(all(v.dependencies()[k] == value for k, value in v.POLICY['dependencies'].items()), 'unpinned_crypto_dependencies', True)
        v.require(sha(root_der) == v.ROOT_SHA256, 'official_root_pin')
        cd, cms = v.image_components(image, checks, bundle_components=bundle)
        chain = v.cms_components(cms, cd, root_der, checks)
        checks['revocation'] = v.revocation(chain, (), dt.datetime(2026,10,20,tzinfo=dt.timezone.utc))
        v.require(checks['revocation']['state'] != 'REVOKED', 'authenticated_revocation')
        for source in checks.get('metadata_sources', []):
            source['cms_authenticated'] = True
        ident, team = struct.unpack_from('>I', cd, 20)[0], struct.unpack_from('>I', cd, 48)[0]
        def string(at):
            if not at:
                return None
            value = cd[at:cd.index(b'\0', at)].decode('utf-8')
            v.require(bool(value) and all(ord(c) >= 32 and c not in '\t\r\n' for c in value), 'unsupported_identity_encoding', True)
            return value
        return dict(verdict='ACCEPT', checks=checks, identifier=string(ident), team=string(team), cdhash=sha(cd)[:40], status=0x20000001)
    except v.VerificationError as e:
        return dict(verdict=e.verdict, reason=e.code, checks=checks)
    except (ValueError, TypeError, IndexError, KeyError, struct.error, UnicodeError) as e:
        return dict(verdict='REJECT', reason='malformed_input', detail=str(e), checks=checks)


def prepare(root, root_cert, output):
    started = time.monotonic()
    root = root.resolve()
    if not os.statvfs(root).f_flag & os.ST_RDONLY:
        raise ValueError('runtime must be mounted read-only')
    output.mkdir(parents=True, exist_ok=False)
    root_der = read_regular(root_cert)
    rows, errors, seen = [], [], set()
    for directory, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            path = Path(directory)/name
            try:
                if path.is_symlink() or not executable(path):
                    continue
                st = path.stat()
                key = (st.st_dev, st.st_ino)
                if key in seen:
                    continue
                seen.add(key)
                image = read_regular(path)
                row = dict(path=str(path.relative_to(root)), image_sha256=sha(image), file_size=len(image))
                row.update(verify(image, root_der, components(path, root)))
                rows.append(row)
            except (OSError, ValueError) as e:
                errors.append(dict(path=str(path.relative_to(root)), reason=str(e)))
    counts = Counter(r['verdict'] for r in rows)
    catalog = dict(schema=1, policy=POLICY, guarantee='AT_LOAD', root_sha256=sha(root_der),
                   validator_sha256=sha(Path(v.__file__).read_bytes()), generator_sha256=sha(Path(__file__).read_bytes()),
                   dependencies=v.dependencies(), runtime=str(root), records=rows, inventory_errors=errors,
                   counts=dict(counts), elapsed_seconds=time.monotonic()-started)
    payload = json.dumps(catalog, sort_keys=True, indent=2).encode()+b'\n'
    (output/'catalog.json').write_bytes(payload)
    # Compact, bounded server input. JSON remains the complete phase-two evidence.
    lines = ['XSIM_CATALOG_V1\t'+sha(payload)]
    for r in rows:
        if r['verdict'] != 'ACCEPT':
            continue
        c = r['checks']; sl = c['slice']
        fields = [r['image_sha256'], sl['sha256'], str(r['file_size']), str(sl['offset']), str(sl['size']),
                  str(c['codedirectory']['code_limit']), r['cdhash'], r['identifier'], r['team'] or '-',
                  sha(v.canonical(r)), sha(v.canonical(v.POLICY)), catalog['validator_sha256']]
        lines.append('\t'.join(fields))
    (output/'server.tsv').write_text('\n'.join(lines)+'\n')
    manifest = dict(schema=1, files={p.name:sha(p.read_bytes()) for p in output.iterdir()})
    (output/'snapshot.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
    for p in output.iterdir():
        p.chmod(0o444)
    output.chmod(0o555)
    return {k:catalog[k] for k in ('counts','elapsed_seconds','inventory_errors')}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('runtime',type=Path); p.add_argument('root',type=Path); p.add_argument('output',type=Path)
    a = p.parse_args()
    print(json.dumps(prepare(a.runtime,a.root,a.output),indent=2))
