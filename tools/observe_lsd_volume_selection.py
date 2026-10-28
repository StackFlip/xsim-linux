"""Read-only observer-side filesystem association, never inferior syscalls."""
import ctypes
import os
from pathlib import Path


def fd_identity(pid, descriptor):
    root = Path('/proc')/str(pid)
    result = dict(pid=pid, descriptor=descriptor, method='observer opens proc fd; no inferior call')
    try:
        result['path'] = os.readlink(root/'fd'/str(descriptor))
        result['fdinfo'] = (root/'fdinfo'/str(descriptor)).read_text()
        result['mountinfo'] = (root/'mountinfo').read_text()
        fd = os.open(root/'fd'/str(descriptor), os.O_PATH | os.O_CLOEXEC)
        try:
            st = os.fstat(fd)
            result['stat'] = dict(device=st.st_dev, inode=st.st_ino, mode=st.st_mode)
            raw = ctypes.create_string_buffer(120)
            libc = ctypes.CDLL(None, use_errno=True)
            code = libc.fstatfs(fd, raw)
            result['fstatfs'] = dict(result=code, errno=ctypes.get_errno() if code else 0,
                                     bytes=raw.raw.hex(), size=120)
        finally:
            os.close(fd)
    except OSError as error:
        result['unavailable'] = repr(error)
    return result


def path_identity(pid, path):
    """Resolve as an absolute path under the observed process root."""
    result = dict(path=path)
    try:
        fd = os.open(Path('/proc')/str(pid)/'root'/path.lstrip('/'), os.O_PATH | os.O_CLOEXEC)
        try:
            result['object'] = fd_identity(os.getpid(), fd)
        finally:
            os.close(fd)
    except OSError as error:
        result['unavailable'] = repr(error)
    return result


def table_identity(pid, table):
    import struct
    raw = bytes.fromhex(table.get('bytes', ''))
    rows = []
    for offset in range(0, len(raw)-2167, 2168):
        entry = raw[offset:offset+2168]
        path = entry[88:1112].split(b'\0')[0].decode(errors='replace')
        if any(part in path for part in ('runtime26-mount', 'ios-mount-root', 'b54p')):
            rows.append(dict(index=offset//2168, bytes=entry.hex(), path=path,
                             fsid=struct.unpack_from('<ii', entry, 48),
                             reopened=path_identity(pid, path)))
    return rows
