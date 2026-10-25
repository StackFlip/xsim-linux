#!/usr/bin/env python3
"""Bootstrap r48 receiving helpers and fresh mapdb selection.

No backend changes. Owner-specific execution is recorded in the r48 evidence;
these helpers verify frozen input and construct the startup observation plan.
"""
import hashlib
import json
from pathlib import Path
import stat
import struct
import tarfile

R4_SHA = '7d2c4fec2bf2034ff74cc488f52925a3104b0f3a4ae01baf8c85b92fa913e301'
BASE_SHA = '85fc6aadb85defd8987eae3d30b4f4270d73c9acb2d2a1bca243701cadcc2bf2'
SERVER_SHA = '82a7f8e81b052b9ad186859950eeac6bd790f48b16ced0078c61fee447691105'
CLIENT_SHA = 'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'
PARENT_SHA = '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'
PREFERENCES_SHA = '3503b3e6d657e1ec13ca823921106121cdeefc05e5b3f597d6a2ddbffaea6786'
SELECTOR = b'getServerStoreNonBlockingWithCompletionHandler:\0'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_frozen(path, expected):
    path = Path(path)
    if sha(path / 'snapshot.json') != expected:
        raise ValueError('snapshot digest mismatch')
    manifest = json.loads((path / 'snapshot.json').read_text())
    files = manifest['files']
    actual = set()
    for p in [path, *path.rglob('*')]:
        if p.is_symlink() or p.stat().st_mode & 0o222:
            raise ValueError('frozen input must be read-only without symlinks')
        if p.is_file():
            actual.add(str(p.relative_to(path)))
    if actual != set(files) | {'snapshot.json'}:
        raise ValueError('nonexhaustive snapshot inventory')
    for name, digest in files.items():
        p = path / name
        if not p.resolve().is_relative_to(path.resolve()) or sha(p) != digest:
            raise ValueError('payload digest/path mismatch: ' + name)
    return manifest


def verify_server_tar(path, digest):
    with tarfile.open(path) as archive:
        members = archive.getmembers()
        if len(members) != 1:
            raise ValueError('server-only archive required')
        member = members[0]
        if (member.name, member.uid, member.gid, member.mode, member.isfile()) != (
                'usr/bin/darlingserver', 0, 0, 0o755, True):
            raise ValueError('server archive path/metadata mismatch')
        if hashlib.sha256(archive.extractfile(member).read()).hexdigest() != digest:
            raise ValueError('server archive digest mismatch')


def current_request(row):
    if row.get('stage') != 'copied-user-header' or row.get('role') != 'request':
        return False
    try:
        wire = bytes.fromhex(row['wire_hex'])
        bits, size, _, _, _, message_id = struct.unpack_from('<6I', wire)
    except (KeyError, ValueError, struct.error):
        return False
    return len(wire) == size == 300 and bits == 0x131513 and message_id == 0x40000000 and SELECTOR in wire


def observer_sites():
    # Exact c0639e7f client and unchanged 9812f758 simulator provider.
    # recv site follows Linux recvmsg while rbp-24 retains its msghdr pointer.
    return [dict(name=name, image=image, vm_address=address) for name, image, address in (
        ('rpc-send', 'kernel', 0x6a830), ('rpc-recv', 'kernel', 0x6a8dc),
        ('kevent-entry', 'provider', 0x1d5c0), ('kevent-return', 'provider', 0x1dc4a))]


def original_identity(pid, start):
    """Passive same-birth mapped-main witness, called inside the owned container."""
    root = Path('/proc', str(pid))
    before = (root / 'stat').read_text()
    fields = before[before.rindex(')') + 2:].split()
    if fields[19] != str(start) or fields[0] == 'Z':
        raise ValueError('original identity is not current')
    maps = (root / 'maps').read_text()
    rows = []
    for line in maps.splitlines():
        cols = line.split(maxsplit=5)
        if len(cols) != 6 or 'x' not in cols[1]:
            continue
        expected = next((h for suffix, h in [('/RuntimeRoot/sbin/launchd_sim', PARENT_SHA),
                          ('/RuntimeRoot/Applications/Preferences.app/Preferences', PREFERENCES_SHA)]
                         if cols[5].endswith(suffix)), None)
        if expected is None:
            continue
        mapped, canonical = root / 'map_files' / cols[0], Path(cols[5])
        a, b = mapped.stat(), canonical.stat()
        digest = sha(mapped)
        if digest != expected or (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
            raise ValueError('original main backing/hash mismatch')
        rows.append(dict(mapping=line, path=cols[5], sha256=digest,
                         device=a.st_dev, inode=a.st_ino, canonical_device=b.st_dev,
                         canonical_inode=b.st_ino, map_files_verified=True))
    if not rows:
        raise ValueError('no original parent/Preferences main')
    after = (root / 'stat').read_text()
    if after[after.rindex(')') + 2:].split()[19] != str(start):
        raise ValueError('original birth changed during witness')
    return dict(pid=int(pid), start_ticks=str(start), raw_stat=after,
                status=(root / 'status').read_text(), argv=(root / 'cmdline').read_bytes().decode().split('\0'),
                maps=maps, main_images=rows, monotonic_ns=__import__('time').monotonic_ns())
