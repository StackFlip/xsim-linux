"""Read-only replay of the token issuer's path walk, reporting each component.

The server's authorizePath (native/sandbox_token_path.hpp) opens every
component with O_NOFOLLOW below a root descriptor and refuses with Darwin
EOPNOTSUPP (45) when flistxattr reports any attribute, when a component is
not a regular file or directory, or when openat fails with an errno its
error() table does not list (ELOOP, ENOTDIR, ...). This probe repeats the
same walk and records, per component, what each of those checks sees, so a
measured 45 can be attributed to one component and one cause. It changes
nothing and opens nothing for writing.
"""
import json
import os
import stat
import sys

ESCAPE = '/Volumes/SystemRoot/'


def host_path(path, vroot=''):
    if path.startswith(ESCAPE):
        return path[len(ESCAPE) - 1:]
    if path.startswith('/'):
        return vroot + path
    raise ValueError('relative path')


def describe(fd):
    st = os.fstat(fd)
    row = dict(mode=oct(st.st_mode), uid=st.st_uid, gid=st.st_gid, dev=st.st_dev,
               kind='dir' if stat.S_ISDIR(st.st_mode) else 'reg' if stat.S_ISREG(st.st_mode) else 'other')
    try:
        row['xattrs'] = sorted(os.listxattr(fd))
    except OSError as error:
        row['xattr_error'] = error.errno
        row['xattr_error_name'] = os.strerror(error.errno)
    try:
        row['statfs_type'] = hex(os.statvfs(fd).f_fsid)
    except OSError:
        pass
    return row


def walk(root, path, vroot=''):
    rows = []
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        name = '/'
        for part in [p for p in host_path(path, vroot).split('/') if p and p != '.']:
            rows.append(dict(component=name, **describe(fd)))
            if part == '..':
                rows.append(dict(component=part, refused='dotdot'))
                return rows
            try:
                nxt = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=fd)
            except OSError as error:
                rows.append(dict(component=part, open_error=error.errno, open_error_name=os.strerror(error.errno)))
                return rows
            os.close(fd)
            fd, name = nxt, part
        rows.append(dict(component=name, final=True, **describe(fd)))
        return rows
    finally:
        os.close(fd)


def first_refusal(rows):
    """Return (component, cause) for the first check authorizePath would fail."""
    for row in rows:
        if 'open_error' in row:
            return row['component'], 'open errno %d' % row['open_error']
        if row.get('refused'):
            return row['component'], row['refused']
        if 'xattr_error' in row:
            return row['component'], 'flistxattr errno %d' % row['xattr_error']
        if row.get('xattrs'):
            return row['component'], 'xattrs ' + ','.join(row['xattrs'])
        if row.get('final') and row.get('kind') == 'other':
            return row['component'], 'not file or directory'
    return None


if __name__ == '__main__':
    result = walk(sys.argv[1], sys.argv[2])
    print(json.dumps(dict(root=sys.argv[1], path=sys.argv[2], euid=os.geteuid(),
                          rows=result, first_refusal=first_refusal(result)), indent=1))
