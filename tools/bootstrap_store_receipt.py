"""Read-only accessx memory decoding and receipts for generated store data.

XNU bsd/sys/unistd.h:132-138 and bsd/vfs/vfs_syscalls.c:7043-7105
define descriptor extents and zero-offset reuse. No helper calls an inferior.
"""
import hashlib
import errno
import os
from pathlib import Path
import stat
import struct
from contextlib import contextmanager, ExitStack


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


def bounded_text(path, limit=1 << 20):
    with Path(path).open('rb') as stream:
        data = stream.read(limit+1)
    if len(data) > limit:
        raise ValueError('metadata extent exceeded')
    return data.decode('utf-8', errors='surrogateescape')


def posix_acl(data):
    """Linux UAPI posix_acl_xattr.h, not Darwin ordered deny/allow ACEs."""
    if not 28 <= len(data) <= 8196 or (len(data)-4) % 8 or uint_version(data) != 2:
        raise ValueError('unrecognized Linux POSIX ACL')
    entries = [dict(tag=t, perm=p, id=i) for t, p, i in struct.iter_unpack('<HHI', data[4:])]
    order = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4, 32: 5}
    keys = []
    for e in entries:
        if e['tag'] not in order or e['perm'] & ~7:
            raise ValueError('unrecognized ACL tag or permissions')
        named = e['tag'] in (2, 8)
        if named == (e['id'] == 0xffffffff):
            raise ValueError('invalid ACL identity')
        keys.append((order[e['tag']], e['id']))
    tags = [e['tag'] for e in entries]
    if keys != sorted(set(keys)) or any(tags.count(t) != 1 for t in (1, 4, 32)) or tags.count(16) > 1:
        raise ValueError('noncanonical ACL entries')
    if any(t in tags for t in (2, 8)) and 16 not in tags:
        raise ValueError('named ACL lacks mask')
    return entries


def uint_version(data):
    return struct.unpack_from('<I', data)[0]


def metadata_acl(fd):
    """Read only ACL/policy xattrs through an O_PATH inode, never store bytes.

    ENODATA is checked absence; EOPNOTSUPP/EPERM are unknown. Linux transport
    absence does not establish XNU va_acl absence (vfs_subr.c:9698-9754).
    """
    path = '/proc/self/fd/%d' % fd
    result = dict(state='unknown', raw={}, darwin=dict(state='unknown',
        reason='Linux xattrs do not establish Darwin ordered deny/allow policy'))
    try:
        names = os.listxattr(path)
        if len(names) > 256 or sum(len(os.fsencode(n))+1 for n in names) > 65536:
            raise ValueError('xattr inventory extent exceeded')
        result['names'] = sorted(names)
        relevant = set(n for n in names if any(s in n.lower() for s in ('acl', 'security', 'selinux', 'apparmor', 'smack', 'overlay')))
        relevant.add('system.posix_acl_access')
        if stat.S_ISDIR(os.fstat(fd).st_mode): relevant.add('system.posix_acl_default')
        for name in sorted(relevant):
            try:
                value = os.getxattr(path, name)
                if len(value) > 8196: raise ValueError('ACL extent exceeded')
                result['raw'][name] = dict(state='present', bytes=value.hex())
            except OSError as error:
                if error.errno != errno.ENODATA: raise
                result['raw'][name] = dict(state='checked-absent', errno=error.errno)
        unknown = relevant - {'system.posix_acl_access', 'system.posix_acl_default'}
        if unknown: raise ValueError('unrecognized or Darwin policy xattrs: '+repr(sorted(unknown)))
        for name, row in result['raw'].items():
            if row['state'] == 'present': row['entries'] = posix_acl(bytes.fromhex(row['bytes']))
        result['state'] = 'observed'
    except (OSError, ValueError) as error:
        result['error'] = repr(error)
    return result


def posix_decision(info, policy, uid, gid, bit, membership=None):
    """A DAC-only verdict, never an access(2) answer or membership initializer.

    membership is an explicit per-GID authoritative witness supplied by a
    caller/test, not an observed list treated as exhaustive. The capture passes
    none. Positive real GID equality is sufficient; other groups stay unknown.
    XNU vfs_subr.c:9366-9431 also requires exclusion groups to be respected.
    """
    result = dict(verdict='unknown', unresolved_gids=[], scope='Linux POSIX DAC only')
    try:
        if bit not in (1, 2) or type(uid) is not int or type(gid) is not int or not 0 <= uid < 0xffffffff or not 0 <= gid < 0xffffffff:
            raise ValueError('unrepresented identity or access right')
        if uid == 0: raise ValueError('privileged identity policy unrepresented')
        if policy['state'] != 'observed': raise ValueError('ACL unavailable or unrecognized')
        row = policy['raw']['system.posix_acl_access']
        mode = info['mode']
        if row['state'] == 'checked-absent':
            owner, other, mask = (mode >> 6) & 7, mode & 7, 7
            named = []
            groups = [(info['gid'], (mode >> 3) & 7)]
        elif row['state'] == 'present':
            entries = posix_acl(bytes.fromhex(row['bytes']))
            perms = {e['tag']: e['perm'] for e in entries if e['tag'] not in (2, 8)}
            owner, other, mask = perms[1], perms[32], perms.get(16, 7)
            if ((mode >> 6) & 7, (mode >> 3) & 7, mode & 7) != (owner, perms.get(16, perms[4]), other):
                raise ValueError('ACL/mode mismatch')
            named = [e for e in entries if e['tag'] == 2 and e['id'] == uid]
            groups = [(info['gid'], perms[4])]+[(e['id'], e['perm']) for e in entries if e['tag'] == 8]
        else: raise ValueError('unchecked ACL absence')
        if uid == info['uid']:
            outcomes = {bool(owner & bit)}; reason = 'exact owner'
        elif named:
            outcomes = {bool(named[0]['perm'] & mask & bit)}; reason = 'Linux named-user ACL and mask'
        else:
            members, unknown = [], []
            for group, perm in groups:
                fact = True if group == gid else (membership or {}).get(group)
                if fact is not None and type(fact) is not bool: raise ValueError('invalid membership witness')
                if fact is True: members.append(perm & mask)
                if fact is None: unknown.append((group, perm & mask))
            outcomes = {any(p & bit for p in members)} if members else {bool(other & bit)}
            if members:
                if not any(p & bit for p in members) and any(p & bit for _, p in unknown): outcomes.add(True)
            else: outcomes.update(bool(p & bit) for _, p in unknown)
            reason = 'group/world and explicit membership facts'
            if len(outcomes) != 1: result['unresolved_gids'] = sorted(set(g for g, _ in unknown))
        result.update(verdict=('allow' if outcomes == {True} else 'deny' if outcomes == {False} else 'unknown'), reason=reason)
    except (KeyError, OSError, ValueError) as error:
        result['reason'] = str(error)
    return result


def mount_table(proc):
    raw = bounded_text(proc/'mountinfo')
    rows = {}
    def unescape(value):
        for code, char in (('040', ' '), ('011', '\t'), ('012', '\n'), ('134', '\\')):
            value = value.replace('\\'+code, char)
        return value
    for line in raw.splitlines():
        left, right = line.split(' - ', 1); a, b = left.split(), right.split()
        row = dict(id=int(a[0]), parent=int(a[1]), device=a[2], root=unescape(a[3]),
                   point=unescape(a[4]), flags=a[5].split(','), optional=a[6:],
                   filesystem=b[0], source=unescape(b[1]), super_flags=b[2].split(','))
        if row['id'] in rows: raise ValueError('ambiguous mount identity')
        rows[row['id']] = row
    return dict(sha256=hashlib.sha256(os.fsencode(raw)).hexdigest(), rows=rows)


def metadata_component(fd, path, mounts):
    before = stat_fields(os.fstat(fd))
    fields = bounded_text(Path('/proc/self/fdinfo')/str(fd), 65536)
    ids = [int(l.split(':', 1)[1]) for l in fields.splitlines() if l.startswith('mnt_id:')]
    if len(ids) != 1 or ids[0] not in mounts['rows']: raise ValueError('unrepresented mount ID')
    mount = mounts['rows'][ids[0]]
    device = '%d:%d' % (os.major(before['dev']), os.minor(before['dev']))
    # Btrfs subvolumes can report a different st_dev from mountinfo. Retain
    # both facts; do not invent a device equivalence or discard the path facts.
    mount = dict(mount, stat_device=device, device_matches_stat=mount['device'] == device)
    result = dict(path=path, stat=before, type=stat.S_IFMT(before['mode']), mount=mount)
    if stat.S_ISLNK(before['mode']):
        result['symlink'] = os.readlink('', dir_fd=fd)
        result['acl'] = dict(state='unknown', reason='symlink FOLLOW equivalence unproved')
    else: result['acl'] = metadata_acl(fd)
    if before != stat_fields(os.fstat(fd)): raise ValueError('component changed during metadata read')
    return result


def metadata_chain(rootfd, expanded, mounts, stack, observed=None):
    parts = Path(expanded).parts[1:]
    if not 1 <= len(parts) <= 128: raise ValueError('path component bound exceeded')
    fd = os.dup(rootfd); stack.callback(os.close, fd)
    held = [(fd, metadata_component(fd, '/', mounts))]
    if observed is not None: observed.append(held[-1][1])
    for part in parts:
        if not stat.S_ISDIR(held[-1][1]['stat']['mode']): raise ValueError('ancestor is not a directory')
        fd = os.open(part, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
        stack.callback(os.close, fd)
        row = metadata_component(fd, str(Path(held[-1][1]['path'])/part), mounts)
        held.append((fd, row))
        if observed is not None: observed.append(row)
        if row.get('symlink') is not None: break
    return held


def namespace_facts(caller, server):
    """Authenticate the actual calling thread's Linux namespace, not vchroot."""
    proc = Path('/proc')/str(caller['pid'])
    task = proc/'task'/str(caller['tid'])
    for path, expected in ((proc, caller['start']), (task, caller['thread_start'])):
        raw = bounded_text(path/'stat', 65536)
        if raw[raw.rindex(')')+2:].split()[19] != str(expected): raise ValueError('caller PID/thread birth changed')
    server_root = process_identity(server)
    result = dict(caller_root=stat_fields((task/'root').stat()), server_root=stat_fields(server_root.stat()))
    for name in ('mnt', 'user'):
        values = [os.readlink(p/'ns'/name) for p in (task, server_root.parent, Path('/proc/self'))]
        result[name] = values
        # Mount namespaces can differ from the observer: traversal is anchored
        # to the calling thread. Numeric UID/GID interpretation cannot differ.
        if values[0] != values[1] or (name == 'user' and len(set(values)) != 1):
            raise ValueError('caller/server namespace mismatch')
    if result['caller_root'] != result['server_root']: raise ValueError('caller/server root mismatch')
    return task, result


def authorization_witness(request, expanded, credentials, settings, caller):
    """Metadata only, called while the scoped original thread is stopped.

    Two path walks plus held-fd rechecks retain races as unknown. No content,
    faccessat/root-open authority, inferred empty groups or credential writes.
    Ancestors before the data root are included: data_descriptor is insufficient.
    """
    result = dict(state='unknown', stable=False, metadata_only=True, credentials=dict(credentials),
                  requested_path=None, expanded_path=str(expanded), components=[],
                  decision=dict(verdict='unknown', reason='incomplete path/policy witness'),
                  scope='stable metadata samples at scoped stopped-thread group return; not atomic against other writers')
    try:
        if request['count'] != 1 or len(request['entries']) != 1 or request['entries'][0]['flags'] != 0x400:
            raise ValueError('only one exact WRITE_OK descriptor is supported')
        requested = request['entries'][0]['path']; result['requested_path'] = requested
        if requested not in (str(expanded), '/Volumes/SystemRoot'+str(expanded)):
            raise ValueError('unproved adapter pathname alias')
        data_path(expanded, settings['roots'])
        if len(os.fsencode(expanded)) > 4096: raise ValueError('pathname bound exceeded')
        task, before = namespace_facts(caller, settings['server']); result['namespace_before'] = before
        mounts = mount_table(task); result['mountinfo_before_sha256'] = mounts['sha256']
        with ExitStack() as stack:
            fd = os.open(task/'root', os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
            stack.callback(os.close, fd)
            if stat_fields(os.fstat(fd)) != before['caller_root']: raise ValueError('namespace root changed')
            held = metadata_chain(fd, expanded, mounts, stack, result['components'])
            again = [r for _, r in metadata_chain(fd, expanded, mounts, stack)]
            final = [metadata_component(f, r['path'], mounts) for f, r in held]
            _, after = namespace_facts(caller, settings['server'])
            after_mounts = mount_table(task)
            result.update(namespace_after=after, mountinfo_after_sha256=after_mounts['sha256'],
                          stable=before == after and mounts == after_mounts and result['components'] == again == final)
            if not result['stable']: raise ValueError('namespace/path/ACL/mount metadata raced')
        if result['components'][-1]['path'] != str(expanded) or any('symlink' in r for r in result['components']):
            raise ValueError('symlink FOLLOW equivalence unproved')
        if not stat.S_ISREG(result['components'][-1]['stat']['mode']): raise ValueError('destination is not regular data')
        linux = []
        for i, row in enumerate(result['components']):
            decision = posix_decision(row['stat'], row['acl'], credentials['uid'], credentials['gid'],
                                      2 if i == len(result['components'])-1 else 1)
            row['posix_dac'] = decision
            mount = row['mount']
            if (not mount['device_matches_stat'] or mount['filesystem'] not in ('ext2', 'ext3', 'ext4', 'btrfs', 'tmpfs', 'xfs') or
                    any(v.startswith(('idmapped', 'uidmap', 'gidmap')) for v in mount['optional']+mount['super_flags'])):
                decision = dict(verdict='unknown', reason='opaque or unrecognized mount policy',
                                unresolved_gids=decision['unresolved_gids'])
            elif i == len(result['components'])-1 and 'ro' in mount['flags']:
                decision = dict(verdict='deny', reason='Linux read-only mount', unresolved_gids=[])
            row['linux_posix'] = decision; linux.append(decision['verdict'])
        result.update(state='observed', linux_posix=dict(
            verdict='unknown' if 'unknown' in linux else 'deny' if 'deny' in linux else 'allow',
            unresolved_gids=sorted({g for r in result['components'] for g in r['linux_posix']['unresolved_gids']}),
            scope='Linux DAC/search and mount facts only; inode flags, LSM and Darwin policy not established'))
        result['decision'] = dict(verdict='unknown', reason='Darwin ACL/search and Linux-to-guest policy equivalence unrepresented; preserve per-entry 45')
    except (KeyError, OSError, ValueError, IndexError, TypeError) as error:
        result['error'] = repr(error)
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
