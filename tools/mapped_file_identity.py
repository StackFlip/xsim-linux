"""Resolve a mapping by identity in its process namespace, never by host spelling."""
import hashlib
import os
from pathlib import Path


def mapped_file_identity(proc, fields):
    address, permissions, offset, device, inode, path = fields
    major, minor = (int(n, 16) for n in device.split(':'))
    expected = (os.makedev(major, minor), int(inode))
    path = path.removesuffix(' (deleted)')
    result = dict(mapped_device=expected[0], mapped_inode=expected[1])
    try:
        stat = Path(path).stat()
        result['host_identity'] = dict(device=stat.st_dev, inode=stat.st_ino)
        result['alias'] = (stat.st_dev, stat.st_ino) != expected
    except OSError:
        result['host_identity'] = None
        result['alias'] = True
    # map_files handles replaced/unlinked files; root handles ordinary bind aliases.
    for candidate in (Path(proc)/'map_files'/address, Path(proc)/'root'/path.lstrip('/')):
        try:
            with candidate.open('rb') as stream:
                stat = os.fstat(stream.fileno())
                if (stat.st_dev, stat.st_ino) != expected:
                    continue
                result.update(sha256=hashlib.file_digest(stream, 'sha256').hexdigest(),
                              size=stat.st_size, identity_source=str(candidate))
                return result
        except OSError:
            pass
    result['identity_error'] = 'mapping unavailable in process view; host path not substituted'
    return result
