"""Read-only accessx memory decoding and receipts for generated store data.

XNU bsd/sys/unistd.h:132-138 and bsd/vfs/vfs_syscalls.c:7043-7105
define descriptor extents and zero-offset reuse. No helper calls an inferior.
"""
import hashlib
import os
from pathlib import Path
import stat
import struct
from contextlib import contextmanager


def exact(read, address, size):
    if address <= 0 or not 0 < size <= 16384:
        raise ValueError('invalid memory extent')
    data = bytes(read(address, size))
    if len(data) != size:
        raise ValueError('truncated memory read')
    return data


def uint32(read, address):
    return struct.unpack('<I', exact(read, address, 4))[0]


def signed(value, bits=64):
    if bits not in (32, 64):
        raise ValueError('unsupported integer width')
    value &= (1 << bits)-1
    return value-(1 << bits) if value & (1 << (bits-1)) else value


def cstring(read, address, limit=4096):
    if not 1 <= limit <= 4096:
        raise ValueError('invalid string extent')
    data = bytearray()
    for i in range(limit):
        byte = exact(read, address+i, 1)
        if byte == b'\0':
            return data.decode('utf-8', errors='surrogateescape')
        data.extend(byte)
    raise ValueError('unterminated bounded pathname')


def decode_access(data):
    data = bytes(data)
    if not 18 <= len(data) <= 16384:
        raise ValueError('invalid accessx table extent')
    maximum = (len(data)-2)//16
    count = maximum
    entries = []
    i = 0
    previous = None
    while i < count:
        offset, flags, pad0, pad1 = struct.unpack_from('<IiII', data, i*16)
        j = offset//16
        if j > maximum or (j != 0 and j <= i) or offset >= len(data):
            raise ValueError('bad descriptor offset')
        if j == 0:
            if i == 0:
                raise ValueError('first descriptor cannot reuse a pathname')
            effective = previous
        else:
            count = min(count, j)
            effective = offset
        end = data.find(b'\0', effective)
        if end < 0 or end == effective:
            raise ValueError('missing or empty access pathname')
        entries.append(dict(offset=offset, effective_offset=effective, flags=flags,
                            padding=[pad0, pad1], path_bytes=data[effective:end].hex(),
                            path=os.fsdecode(data[effective:end])))
        previous = effective
        i += 1
    if not 1 <= count <= 100 or len(entries) != count:
        raise ValueError('access descriptor count outside 1..100')
    if any(e['effective_offset'] < count*16 for e in entries):
        raise ValueError('pathname overlaps descriptors')
    return dict(size=len(data), bytes=data.hex(), count=count, entries=entries)


def results(read, address, count):
    if not 1 <= count <= 100:
        raise ValueError('invalid result count')
    data = exact(read, address, count*4)
    return dict(address=address, bytes=data.hex(), values=list(struct.unpack('<'+'i'*count, data)))


def access_request(read, entries, size, output, uid):
    decoded = decode_access(exact(read, entries, size))
    return dict(decoded, address=entries, results_address=output, uid_argument=uid & 0xffffffff,
                results_before=results(read, output, decoded['count']))


def credential_result(read, frame, value):
    count = signed(value)
    result = dict(count=count, uid=uint32(read, frame-0x58), gid=uint32(read, frame-0x4c),
                  groups=None, groups_bytes=None)
    if 1 <= count <= 16:
        data = exact(read, frame-0xd0, count*4)
        result.update(groups=list(struct.unpack('<'+'I'*count, data)), groups_bytes=data.hex(),
                      state='observed')
    else:
        result['state'] = 'typed-error' if count < 0 else 'invalid-count'
    return result


def header_result(read, source, size, copied, returned):
    valid = source != 0 and size == 192
    data = exact(read, copied, 192)
    return header_evidence(source, size, exact(read, source, 192).hex() if valid else None, data.hex(), returned)


def header_evidence(source, size, source_bytes, copied_bytes, returned):
    valid = source != 0 and size == 192 and source_bytes is not None and len(bytes.fromhex(source_bytes)) == 192
    data = bytes.fromhex(copied_bytes)
    if len(data) != 192: raise ValueError('truncated logical header copy')
    return dict(source=source, size=size, source_valid=valid, source_bytes=source_bytes,
                copied_bytes=copied_bytes, flags=data[0x28], complete=returned & 255,
                passes=valid and source_bytes == copied_bytes and not data[0x28] & 2 and returned & 255 == 1)


def store_paths(request, expanded, from_path, to_path, roots):
    """Join one actual descriptor to its pinned adapter's expanded pathname.

    This proves a specific Darling alias from observed memory, without assuming
    that /proc/PID/root implements vchroot. A sibling temp is accepted only in
    that very same directory and within the received device-data root.
    """
    if request['count'] != 1:
        raise ValueError('store namespace join requires one observed descriptor')
    requested = Path(request['entries'][0]['path']); expanded = Path(expanded)
    if any(not p.is_absolute() or '..' in p.parts for p in (requested, expanded, Path(from_path), Path(to_path))):
        raise ValueError('noncanonical captured store pathname')
    if str(requested) not in (str(expanded), '/Volumes/SystemRoot'+str(expanded)):
        raise ValueError('expanded path does not prove the exact SystemRoot alias')
    if not any(expanded.is_relative_to(r) and expanded != Path(r) for r in roots):
        raise ValueError('expanded store outside received data')
    def convert(value):
        value = Path(value)
        if value.parent == requested.parent: return expanded.parent/value.name
        if value.parent == expanded.parent: return value
        raise ValueError('temporary pathname is not a proven sibling')
    left, right = convert(from_path), convert(to_path)
    if (left == expanded) == (right == expanded):
        raise ValueError('swap must contain exactly the accessed destination')
    return dict(destination_path=str(expanded), temporary_path=str(right if left == expanded else left),
                requested_path=str(requested), expanded_path=str(expanded),
                from_expanded=str(left), to_expanded=str(right),
                proof='actual descriptor joined to authenticated adapter expansion; exact alias and owned sibling containment')


def process_identity(identity):
    """Recheck an explicitly authenticated surviving namespace owner."""
    proc = Path('/proc')/str(identity['pid'])
    raw = (proc/'stat').read_text()
    if raw[raw.rindex(')')+2:].split()[19] != str(identity['start']):
        raise ValueError('namespace owner PID/start changed')
    if hashlib.sha256((proc/'exe').read_bytes()).hexdigest() != identity['sha256']:
        raise ValueError('namespace owner executable changed')
    return proc/'root'


def data_path(path, roots, namespace=Path('/'), aliases=()):
    """Accept expanded paths; aliases require an inode equality proof in namespace.

    /proc/PID/root supplies a Linux namespace, never an assumed Darling vchroot.
    Only explicit received data roots may be read, including through aliases.
    """
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('noncanonical data path')
    namespace = Path(namespace)
    for alias, canonical in aliases:
        alias, canonical = Path(alias), Path(canonical)
        if path.is_relative_to(alias):
            a = (namespace/str(alias).lstrip('/')).stat()
            b = (namespace/str(canonical).lstrip('/')).stat()
            if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
                raise ValueError('unproved namespace alias')
            path = canonical/path.relative_to(alias)
            break
    roots = [Path(r) for r in roots]
    if not roots or not any(path.is_relative_to(r) and path != r for r in roots):
        raise ValueError('path outside received data roots')
    return namespace/str(path).lstrip('/'), str(path)


@contextmanager
def data_descriptor(expanded, roots, namespace):
    """Anchor traversal to a received root fd and refuse every descendant symlink.

    Do not realpath /proc/PID/root: its '/' link belongs to the target namespace.
    A renamed parent cannot redirect a relative open to a different directory.
    """
    path = Path(expanded)
    root = max((Path(r) for r in roots if path.is_relative_to(r)), key=lambda r:len(r.parts))
    directory = os.open(Path(namespace)/str(root).lstrip('/'), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parts = path.relative_to(root).parts
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory); directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            yield fd, directory, parts[-1]
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def stat_fields(st):
    return dict(dev=st.st_dev, inode=st.st_ino, mode=st.st_mode, uid=st.st_uid, gid=st.st_gid,
                size=st.st_size, mtime_ns=st.st_mtime_ns, ctime_ns=st.st_ctime_ns)


def file_receipt(path, roots, namespace=Path('/'), aliases=(), retain=None):
    """Full digest with fd/path stat pairs. Optional immutable generated-data copy."""
    result = dict(requested_path=str(path), namespace_root=str(namespace), roots=[str(r) for r in roots], available=False)
    output = None
    try:
        _, expanded = data_path(path, roots, namespace, aliases)
        result['expanded_path'] = expanded
        with data_descriptor(expanded, roots, namespace) as (fd, directory, name), os.fdopen(os.dup(fd), 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError('store is not a regular generated data file')
            result['before'] = stat_fields(before)
            if retain is not None:
                retained = Path(retain)
                if not retained.resolve().is_relative_to(Path('/mnt/DATA/xsim-linux-cache').resolve()):
                    raise ValueError('generated bytes must be retained under large cache')
                output = retained.open('xb')
            digest = hashlib.sha256(); length = 0
            while chunk := stream.read(1024*1024):
                digest.update(chunk); length += len(chunk)
                if output: output.write(chunk)
            after = stat_fields(os.fstat(stream.fileno()))
            path_after = stat_fields(os.stat(name, dir_fd=directory, follow_symlinks=False))
            with data_descriptor(expanded, roots, namespace) as (fresh, _, _):
                namespace_path_after = stat_fields(os.fstat(fresh))
            stable = result['before'] == after == path_after == namespace_path_after and length == before.st_size
            result.update(after=after, path_after=path_after, namespace_path_after=namespace_path_after, stable=stable, length=length,
                          sha256=digest.hexdigest(), available=stable)
            if output:
                output.close(); output = None; retained.chmod(0o444)
                result['retained'] = str(retained)
                with retained.open('rb') as copy:
                    copy_before = stat_fields(os.fstat(copy.fileno()))
                    retained_digest = hashlib.file_digest(copy, 'sha256').hexdigest()
                    copy_after = stat_fields(os.fstat(copy.fileno()))
                result.update(retained_sha256=retained_digest, retained_length=copy_after['size'],
                              retained_before=copy_before, retained_after=copy_after)
                if copy_before != copy_after or retained_digest != result['sha256'] or copy_after['size'] != length:
                    result.update(available=False, error='retained generated bytes changed')
    except (OSError, ValueError) as error:
        result.update(available=False, error=repr(error))
    finally:
        if output: output.close()
    return result


def server_file_receipt(path, settings, retain=None):
    result = dict(requested_path=str(path), available=False, server=settings.get('server'))
    try:
        namespace = process_identity(settings['server'])
        result.update(file_receipt(path, settings['roots'], namespace, settings.get('aliases', ()), retain))
        process_identity(settings['server'])
    except (KeyError, OSError, ValueError) as error:
        result.update(available=False, error=repr(error))
    return result


def persistence(temporary, swapped, written, unloaded, *, flags, rename, replacement, write, seeded, clean_unload):
    receipts = [temporary, swapped, written, unloaded]
    stable = all(r.get('available') and r.get('stable') for r in receipts)
    byte_equal = stable and len({(r['sha256'], r['length']) for r in receipts}) == 1
    inode_equal = stable and len({(r['before']['dev'], r['before']['inode']) for r in receipts}) == 1
    retained_equal = bool(temporary.get('retained') and temporary.get('retained_sha256') == temporary.get('sha256') and
                          temporary.get('retained_length') == temporary.get('length'))
    return dict(passes=bool(stable and byte_equal and inode_equal and retained_equal and
                           flags == 2 and rename == 0 and replacement == 1 and write == 1 and
                           seeded and clean_unload),
                stable=stable, byte_equal=byte_equal, inode_equal=inode_equal, retained_equal=retained_equal,
                flags=flags, rename=rename, replacement=replacement, write=write,
                seeded=seeded, clean_unload=clean_unload,
                scope='observed bytes survive clean unload; no power-loss durability claim')
