"""Metadata closure for the auxiliary signal-route measurement only.

A managed Unix socket can be rebuilt by startup. Its old inode and all ctimes
are not restorable. Every other recorded inode, file type, byte hash and
ownership field must still match before timestamps are restored.
"""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
import stat


def digest(path: Path) -> str:
    fd = os.open(path, os.O_RDONLY | os.O_NOATIME)
    with os.fdopen(fd, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def capture(paths) -> dict:
    result = {}
    for path in sorted(map(Path, paths)):
        value = path.stat()
        link_value = os.readlink(path) if path.is_symlink() else None
        link = path.lstat()
        row = dict(mode=stat.S_IMODE(value.st_mode), file_type=stat.S_IFMT(value.st_mode),
                   uid=value.st_uid, gid=value.st_gid, atime_ns=value.st_atime_ns,
                   mtime_ns=value.st_mtime_ns, ctime_ns=value.st_ctime_ns,
                   device=value.st_dev, inode=value.st_ino, size=value.st_size,
                   xattrs={key: base64.b64encode(os.getxattr(path, key)).decode()
                           for key in os.listxattr(path)},
                   symlink=link_value,
                   symlink_file_type=stat.S_IFMT(link.st_mode), symlink_inode=link.st_ino,
                   symlink_atime_ns=link.st_atime_ns, symlink_mtime_ns=link.st_mtime_ns)
        if stat.S_ISREG(value.st_mode):
            row['sha256'] = digest(path)
        result[str(path)] = row
    return result


def restore(metadata: dict, managed_socket: Path) -> dict:
    """Validate all entries, then restore saved timestamps; report rebuilt socket."""
    observed = capture(metadata)
    rebuilt = []
    for name, expected in metadata.items():
        actual = observed[name]
        for key in ('file_type', 'mode', 'uid', 'gid', 'xattrs', 'symlink',
                    'symlink_file_type', 'sha256'):
            if actual.get(key) != expected.get(key):
                raise ValueError(f'{name}: changed {key}')
        same_inode = (actual['device'], actual['inode']) == (expected['device'], expected['inode'])
        if not same_inode:
            if Path(name) != managed_socket or actual['file_type'] != stat.S_IFSOCK or actual['symlink'] is not None:
                raise ValueError(f'{name}: changed inode')
            rebuilt.append(dict(path=name, entry_device=expected['device'], entry_inode=expected['inode'],
                                actual_device=actual['device'], actual_inode=actual['inode'],
                                original_inode_restored=False))
        elif actual['symlink_inode'] != expected['symlink_inode']:
            raise ValueError(f'{name}: changed symlink inode')
    for name, expected in metadata.items():
        path = Path(name)
        os.utime(path, ns=(expected['atime_ns'], expected['mtime_ns']))
        value = path.stat()
        if (value.st_atime_ns, value.st_mtime_ns) != (expected['atime_ns'], expected['mtime_ns']):
            raise ValueError(f'{name}: target timestamp restoration failed')
    # Following or reading a symlink may update its atime. Restore links last,
    # and use lstat alone for their final independent timestamp verification.
    for name, expected in metadata.items():
        if expected['symlink'] is not None:
            os.utime(name, ns=(expected['symlink_atime_ns'], expected['symlink_mtime_ns']), follow_symlinks=False)
    for name, expected in metadata.items():
        if expected['symlink'] is not None:
            value = Path(name).lstat()
            if (value.st_atime_ns, value.st_mtime_ns) != (expected['symlink_atime_ns'], expected['symlink_mtime_ns']):
                raise ValueError(f'{name}: symlink timestamp restoration failed')
    return dict(entries=len(metadata), all_saved_restorable_fields_restored=True,
                rebuilt_inodes=rebuilt, ctime_restorable=False, rows_before=observed)
