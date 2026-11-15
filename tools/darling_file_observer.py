"""Passive file-use observer for one display lifetime (no ptrace).

Two independent sources, both run as root inside the owner's container:

* fanotify in notification mode (FAN_CLASS_NOTIF): FAN_OPEN and FAN_OPEN_EXEC on
  whole filesystems.  Notification events never block the opener; the queue is
  unlimited so events are not dropped (an overflow is still recorded).  Once a
  darlingserver mounts its prefix overlay, that overlay superblock is marked
  too, through /proc/<server>/root/<prefix>.
* /proc sampling at a fixed interval: exe, cmdline, file-backed maps and fd
  links of every process in the container's PID namespace.

Output is JSON Lines, first sighting per (process, path, kind) only, plus a
receipt.  `analyze` maps observed paths to the Darling installation and to the
stock package each path ships in.
"""
import ctypes
import gzip
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time

FAN_CLOEXEC = 0x1
FAN_CLASS_NOTIF = 0x0
FAN_UNLIMITED_QUEUE = 0x10
FAN_UNLIMITED_MARKS = 0x20
FAN_MARK_ADD = 0x1
FAN_MARK_FILESYSTEM = 0x100
FAN_OPEN = 0x20
FAN_OPEN_EXEC = 0x1000
FAN_Q_OVERFLOW = 0x4000
METADATA = struct.Struct('=IBBHQii')
DARLING_ROOT = '/usr/libexec/darling'


def parse_events(buf):
    """Yield (mask, fd, pid) from a fanotify read buffer."""
    offset = 0
    while offset + METADATA.size <= len(buf):
        event_len, _vers, _res, _mlen, mask, fd, pid = METADATA.unpack_from(buf, offset)
        if event_len < METADATA.size:
            break
        yield mask, fd, pid
        offset += event_len


def map_paths(text):
    """File-backed paths in a /proc/<pid>/maps text -> {path: executable?}."""
    out = {}
    for line in text.splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6 or not parts[5].startswith('/'):
            continue
        path = parts[5]
        if path.endswith(' (deleted)'):
            path = path[:-len(' (deleted)')]
        out[path] = out.get(path, False) or 'x' in parts[1]
    return out


class Fanotify:
    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.libc.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64,
                                            ctypes.c_int, ctypes.c_char_p]
        flags = FAN_CLOEXEC | FAN_CLASS_NOTIF | FAN_UNLIMITED_QUEUE | FAN_UNLIMITED_MARKS
        self.fd = self.libc.fanotify_init(flags, os.O_RDONLY | os.O_LARGEFILE | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), 'fanotify_init')

    def mark(self, path, mask=FAN_OPEN | FAN_OPEN_EXEC):
        rc = self.libc.fanotify_mark(self.fd, FAN_MARK_ADD | FAN_MARK_FILESYSTEM, mask,
                                     -100, str(path).encode())
        if rc != 0:
            raise OSError(ctypes.get_errno(), 'fanotify_mark ' + str(path))


class Writer:
    def __init__(self, path):
        self.f = open(path, 'a', buffering=1 << 16)
        self.lock = threading.Lock()

    def emit(self, row):
        with self.lock:
            self.f.write(json.dumps(row) + '\n')

    def flush(self):
        with self.lock:
            self.f.flush()


def proc_start(proc, pid):
    stat = (proc / str(pid) / 'stat').read_text()
    return stat.rsplit(')', 1)[1].split()[19]


class ProcSampler:
    """New exe/map/fd paths per (pid, start ticks); start and exit sightings."""
    def __init__(self, writer, proc=Path('/proc'), skip=()):
        self.w = writer
        self.proc = proc
        self.skip = set(skip)
        self.live = {}
        self.scans = 0
        self.scan_seconds = []
        self.hash_cache = {}

    def scan(self):
        t0 = time.time()
        present = set()
        for p in self.proc.iterdir():
            if not p.name.isdigit() or int(p.name) in self.skip:
                continue
            pid = int(p.name)
            try:
                key = (pid, proc_start(self.proc, pid))
            except (OSError, IndexError):
                continue
            present.add(key)
            state = self.live.get(key)
            if state is None:
                try:
                    argv = [a.decode(errors='replace') for a in (p / 'cmdline').read_bytes().split(b'\0') if a]
                except OSError:
                    argv = None
                state = self.live[key] = dict(seen=set(), first=t0, argv=argv)
                try:
                    ppid = int((p / 'stat').read_text().rsplit(')', 1)[1].split()[1])
                    cgroup = (p / 'cgroup').read_text()
                except (OSError, IndexError, ValueError):
                    ppid, cgroup = None, None
                self.w.emit(dict(src='proc', ev='ancestry', t=t0, pid=pid, start=key[1], ppid=ppid, cgroup=cgroup))
                self.w.emit(dict(src='proc', ev='start', t=t0, pid=pid, start=key[1], argv=argv))
            state['last'] = t0
            found = []
            try:
                found.append(('exe', os.readlink(p / 'exe')))
            except OSError:
                pass
            try:
                for path, x in map_paths((p / 'maps').read_text()).items():
                    found.append(('mapx' if x else 'map', path))
            except OSError:
                pass
            try:
                for fd in os.listdir(p / 'fd'):
                    try:
                        target = os.readlink(p / 'fd' / fd)
                    except OSError:
                        continue
                    if target.startswith('/'):
                        found.append(('fd', target[:-len(' (deleted)')] if target.endswith(' (deleted)') else target))
            except OSError:
                pass
            for kind, path in found:
                if (kind, path) in state['seen']:
                    continue
                state['seen'].add((kind, path))
                identity = {}
                if kind in ('map', 'mapx') and os.environ.get('XSIM_FILE_IDENTITIES') == '1':
                    from tools.mapped_file_identity import mapped_file_identity
                    try:
                        fields = next(line.split(maxsplit=5) for line in (p/'maps').read_text().splitlines() if len(line.split(maxsplit=5))==6 and line.split(maxsplit=5)[5].removesuffix(' (deleted)')==path)
                        cache_key=(key, fields[3],fields[4],path)
                        if cache_key not in self.hash_cache:
                            self.hash_cache[cache_key]=mapped_file_identity(p,fields)
                        identity=self.hash_cache[cache_key]
                    except (OSError,StopIteration):identity={'identity_error':'mapping vanished before hash'}
                self.w.emit(dict(src='proc', ev=kind, t=t0, pid=pid, start=key[1], path=path, **identity))
            # argv can change after exec without a new start time.
            try:
                argv = [a.decode(errors='replace') for a in (p / 'cmdline').read_bytes().split(b'\0') if a]
                if argv and argv != state['argv']:
                    state['argv'] = argv
                    self.w.emit(dict(src='proc', ev='argv', t=t0, pid=pid, start=key[1], argv=argv))
            except OSError:
                pass
        for key in set(self.live) - present:
            st = self.live.pop(key)
            self.w.emit(dict(src='proc', ev='exit', t=t0, pid=key[0], start=key[1],
                             last_seen=st['last'], first_seen=st['first']))
        self.scans += 1
        self.scan_seconds.append(time.time() - t0)


def fd_mount_id(fd):
    for line in open('/proc/self/fdinfo/%d' % fd):
        if line.startswith('mnt_id:'):
            return int(line.split()[1])
    return None


def mount_table(proc_self=Path('/proc/self')):
    """{mount id: (mount point, root, fstype, st_dev major:minor)} visible to us."""
    out = {}
    for line in (proc_self / 'mountinfo').read_text().splitlines():
        left, _, right = line.partition(' - ')
        f = left.split()
        out[int(f[0])] = dict(root=f[3], mount_point=f[4], devno=f[2], fstype=right.split()[0])
    return out


class FanotifyReader:
    def __init__(self, fan, writer, own_pid):
        self.fan = fan
        self.w = writer
        self.own = own_pid
        self.seen = set()
        self.mounts = {}
        self.counts = dict(events=0, overflow=0, nofd=0, readlink_errors=0, own=0)
        self.stop = False
        self.actors = set()

    def resolve_mount(self, mnt, pid, now):
        """Find a mount id in the opener's namespace (or any namespace); a mount
        found nowhere is an overlay's private layer clone."""
        if mnt is None or mnt in self.mounts:
            return
        info = None
        candidates = [str(pid)] + [p for p in os.listdir('/proc') if p.isdigit() and p != str(pid)]
        for c in candidates:
            try:
                info = mount_table(Path('/proc') / c).get(mnt)
            except (OSError, IndexError, ValueError):
                continue
            if info:
                info = dict(info, found_in_pid=int(c))
                break
        self.mounts[mnt] = info or dict(internal=True)
        self.w.emit(dict(src='fan', ev='mount', t=now, mnt=mnt, opener=pid, info=self.mounts[mnt]))

    def run(self):
        while not self.stop:
            try:
                buf = os.read(self.fan.fd, 1 << 20)
            except InterruptedError:
                continue
            except OSError as e:
                self.w.emit(dict(src='fan', ev='read-error', t=time.time(), error=str(e)))
                time.sleep(0.05)
                continue
            now = time.time()
            for mask, fd, pid in parse_events(buf):
                self.counts['events'] += 1
                if mask & FAN_Q_OVERFLOW:
                    self.counts['overflow'] += 1
                    self.w.emit(dict(src='fan', ev='overflow', t=now))
                if fd < 0:
                    self.counts['nofd'] += 1
                    continue
                mnt = dev = None
                try:
                    path = os.readlink('/proc/self/fd/%d' % fd)
                    mnt = fd_mount_id(fd)
                    dev = os.fstat(fd).st_dev
                except OSError:
                    path = None
                    self.counts['readlink_errors'] += 1
                finally:
                    os.close(fd)
                if pid == self.own:
                    self.counts['own'] += 1
                    continue
                if pid not in self.actors:
                    self.actors.add(pid)
                    try:
                        actor = Path('/proc') / str(pid)
                        argv = actor.joinpath('cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
                        ppid = int(actor.joinpath('stat').read_text().rsplit(')', 1)[1].split()[1])
                        self.w.emit(dict(src='fan', ev='actor', t=now, pid=pid, ppid=ppid, argv=argv, cgroup=actor.joinpath('cgroup').read_text()))
                    except (OSError, IndexError, ValueError):
                        self.w.emit(dict(src='fan', ev='actor-unavailable', t=now, pid=pid))
                kind = 'exec' if mask & FAN_OPEN_EXEC else 'open'
                key = (pid, kind, path, mnt)
                if key in self.seen:
                    continue
                self.seen.add(key)
                self.resolve_mount(mnt, pid, now)
                self.w.emit(dict(src='fan', ev=kind, t=now, pid=pid, path=path, mask=mask, mnt=mnt, dev=dev))


def overlay_mounts(proc, pid):
    """Mount points of overlay filesystems in a process's mount namespace."""
    out = []
    for line in (proc / str(pid) / 'mountinfo').read_text().splitlines():
        left, _, right = line.partition(' - ')
        if right.split()[:1] == ['overlay']:
            out.append(dict(mount_point=left.split()[4], super_options=right.split(maxsplit=2)[2]))
    return out


def watch_overlays(fan, writer, prefix, stop, proc=Path('/proc'), interval=0.05, comm='darlingserver'):
    """Mark each darlingserver's prefix overlay superblock as soon as it appears."""
    marked = set()
    if not comm:
        return
    while not stop.is_set():
        for p in proc.iterdir():
            if not p.name.isdigit():
                continue
            try:
                if (p / 'comm').read_text().strip() != comm:
                    continue
                key = (p.name, proc_start(proc, int(p.name)))
                if key in marked:
                    continue
                mounts = [m for m in overlay_mounts(proc, int(p.name)) if m['mount_point'] == prefix]
                if not mounts:
                    continue
                path = p / 'root' / prefix.lstrip('/')
                try:
                    fan.mark(path)
                    writer.emit(dict(src='mark', ev='overlay', t=time.time(), pid=int(p.name), path=str(path), mount=mounts))
                except OSError as e:
                    writer.emit(dict(src='mark', ev='overlay-failed', t=time.time(), pid=int(p.name), path=str(path), error=str(e)))
                marked.add(key)
            except (OSError, IndexError):
                continue
        stop.wait(interval)


def observe(outdir, prefix, marks, interval, stop_file, comm='darlingserver'):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    w = Writer(out / 'events.jsonl')
    receipt = dict(started_unix=time.time(), pid=os.getpid(), prefix=prefix, marks={}, interval=interval, overlay_comm=comm)
    fan = Fanotify()
    for m in marks:
        try:
            fan.mark(m)
            receipt['marks'][m] = 'ok'
        except OSError as e:
            receipt['marks'][m] = str(e)
    receipt['root_dev'] = os.stat('/').st_dev
    receipt['mount_table_start'] = mount_table()
    reader = FanotifyReader(fan, w, os.getpid())
    threading.Thread(target=reader.run, daemon=True).start()
    stop = threading.Event()
    threading.Thread(target=watch_overlays, args=(fan, w, prefix, stop), kwargs=dict(comm=comm), daemon=True).start()
    sampler = ProcSampler(w, skip={os.getpid()})
    (out / 'observer-ready').write_text(json.dumps(receipt))
    while not Path(stop_file).exists():
        sampler.scan()
        time.sleep(interval)
    sampler.scan()
    stop.set()
    time.sleep(1.0)  # drain queued fanotify events
    reader.stop = True
    w.flush()
    s = sorted(sampler.scan_seconds)
    receipt['mount_table_stop'] = mount_table()
    receipt.update(stopped_unix=time.time(), scans=sampler.scans, fanotify=reader.counts,
                   scan_seconds=dict(p50=s[len(s) // 2] if s else None, max=s[-1] if s else None,
                                     p99=s[int(len(s) * .99)] if s else None))
    (out / 'observer-receipt.json').write_text(json.dumps(receipt, indent=2))


# ------------------------------------------------------------- calibration

def calibrate(workdir, rel_file, rel_exec, comm, uid=1000, settle=1.5, hold=2.0):
    """Reach Darling files the way a prefix process does: through an overlay whose
    lower layer is the Darling root, mounted with darlingserver's options in a
    private mount namespace.  Opens and maps one file, executes another."""
    import ctypes
    import mmap
    import subprocess
    work = Path(workdir)
    prefix = work / 'prefix'
    prefix.mkdir(parents=True, exist_ok=True)
    (work / 'prefix.workdir').mkdir(exist_ok=True)
    receipt = dict(started_unix=time.time(), workdir=str(work), rel_file=rel_file, rel_exec=rel_exec)
    os.unshare(os.CLONE_NEWNS)
    subprocess.run(['mount', '--make-rslave', '/'], check=True)
    opts = 'lowerdir=%s,upperdir=%s,workdir=%s.workdir,index=off' % (DARLING_ROOT, prefix, prefix)
    subprocess.run(['mount', '-t', 'overlay', 'overlay', '-o', opts, str(prefix)], check=True)
    receipt['mount_options'] = opts
    receipt['mountinfo'] = [l for l in Path('/proc/self/mountinfo').read_text().splitlines() if str(prefix) in l]
    ctypes.CDLL(None).prctl(15, comm.encode(), 0, 0, 0)  # PR_SET_NAME
    time.sleep(settle)
    target = prefix / rel_file.lstrip('/')
    ready = work / 'mapped'
    pid = os.fork()
    if pid == 0:
        try:
            note = open(ready, 'w')
            os.setgid(uid)
            os.setuid(uid)
            f = open(target, 'rb')
            m = mmap.mmap(f.fileno(), 0, flags=mmap.MAP_PRIVATE, prot=mmap.PROT_READ | mmap.PROT_EXEC)
            note.write(str(os.getpid()))
            note.close()
            time.sleep(hold)
            m.close()
            f.close()
            os._exit(0)
        except BaseException:
            os._exit(1)
    _, status = os.waitpid(pid, 0)
    receipt.update(map_pid=pid, map_status=status, map_target=str(target), map_unix=float(os.path.getmtime(ready)) if ready.exists() else None)
    exe = prefix / rel_exec.lstrip('/')
    r = subprocess.run(['setpriv', '--reuid=%d' % uid, '--regid=%d' % uid, '--clear-groups', str(exe)],
                       capture_output=True, text=True, timeout=20)
    receipt.update(exec_target=str(exe), exec_exit=r.returncode, exec_stdout=r.stdout[-2000:], exec_stderr=r.stderr[-2000:])
    time.sleep(1.0)
    # A filesystem mark on the overlay can keep it busy; detach lazily.
    receipt['umount_exit'] = subprocess.run(['umount', '-l', str(prefix)]).returncode
    receipt['finished_unix'] = time.time()
    (work / 'calibration-receipt.json').write_text(json.dumps(receipt, indent=2))
    return receipt


# ---------------------------------------------------------------- analysis

def package_index(stock):
    """'/abs/path' -> [package, ...] from extracted stock packages."""
    index = {}
    shipped = {}
    for pkg in sorted(Path(stock).iterdir()):
        n = 0
        for dirpath, dirnames, filenames in os.walk(pkg):
            for name in filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]:
                full = os.path.join(dirpath, name)
                rel = '/' + os.path.relpath(full, pkg)
                if rel.startswith('/DEBIAN/'):
                    continue
                index.setdefault(rel, []).append(pkg.name)
                n += 1
        shipped[pkg.name] = n
    return index, shipped


def stage_paths(stage):
    out = set()
    for dirpath, dirnames, filenames in os.walk(stage):
        for name in filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]:
            out.add('/' + os.path.relpath(os.path.join(dirpath, name), stage))
    return out


def classify(path, prefix, index, upper_exists=os.path.lexists, lower_exists=os.path.lexists):
    """Observed path -> (origin, installation path).

    origin: 'darling' (a path the stock packages ship), 'prefix-upper' (file in the
    prefix's own upper layer), 'other'.  A path under the prefix that the upper
    layer lacks comes from the overlay's lower layer, the Darling root.
    """
    if path is None:
        return 'other', None
    if prefix and (path == prefix or path.startswith(prefix.rstrip('/') + '/')):
        rel = path[len(prefix.rstrip('/')):] or '/'
        if upper_exists(prefix.rstrip('/') + rel):
            return 'prefix-upper', path
        path = DARLING_ROOT + rel
        if path in index:
            return 'darling', path
        # Neither layer holds it now: another mount below the prefix (procfs),
        # or a file the run created in the upper layer and removed again.
        return ('darling-unpackaged', path) if lower_exists(path) else ('prefix-transient', path)
    if path in index:
        return 'darling', path
    if path.startswith(DARLING_ROOT + '/') or path == DARLING_ROOT:
        return 'darling-unpackaged', path
    return 'other', path


def sha256(path):
    try:
        with open(path, 'rb') as f:
            return hashlib.file_digest(f, 'sha256').hexdigest()
    except OSError:
        return None


def fingerprint(path):
    """('link', target) | ('dir',) | ('file', sha256) | None, without following links."""
    try:
        if os.path.islink(path):
            return ('link', os.readlink(path))
        if os.path.isdir(path):
            return ('dir',)
        return ('file', sha256(path)) if os.path.isfile(path) else None
    except OSError:
        return None


def load_events(path):
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt') as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def symlink_aliases(index, stock, used):
    """Shipped symlinks (any depth of chaining) whose target is a used path.
    Path lookups through a symlink are invisible to the observer, so these are
    candidates only: some process may have reached the used file through them."""
    out = {}
    for path, pkgs in index.items():
        ref = os.path.join(stock, pkgs[0], path.lstrip('/'))
        if not os.path.islink(ref):
            continue
        cur, seen = path, set()
        while cur not in used and cur not in seen:
            seen.add(cur)
            pk = index.get(cur)
            if not pk:
                break
            r = os.path.join(stock, pk[0], cur.lstrip('/'))
            if not os.path.islink(r):
                break
            target = os.readlink(r)
            if target.startswith('/'):
                inside = cur.startswith(DARLING_ROOT + '/')
                cur = os.path.normpath((DARLING_ROOT + target) if inside else target)
            else:
                cur = os.path.normpath(os.path.join(os.path.dirname(cur), target))
        if cur in used and cur != path:
            out[path] = dict(packages=pkgs, target=cur)
    return out


def other_areas(paths):
    """Coarse count of non-Darling paths by where they live."""
    out = {}
    for p in paths:
        if isinstance(p, tuple):
            area = 'overlay-internal-non-darling'
        elif p is None:
            area = 'unresolved'
        elif p.startswith('/ios-mount-root/') or '.simruntime/' in p or '/runtime26-mount/' in p:
            area = 'apple-runtime-image'
        elif p.startswith('/mnt/DATA/xsim-linux-cache/'):
            area = 'cache-disk (sim overlay, device data, outputs)'
        else:
            area = 'container-linux'
        out[area] = out.get(area, 0) + 1
    return out


def analyze(events, prefix, stock, stage, provider_paths, root='/', root_dev=None):
    """root_dev: st_dev of the container root filesystem.  A fanotify event on a
    mount found in no namespace with that st_dev is an overlay lower-layer open;
    its path is relative to the overlay's lower directory, the Darling root."""
    events = list(events)
    mounts = {e['mnt']: e['info'] for e in events if e.get('src') == 'fan' and e.get('ev') == 'mount'}
    internal_counts = dict(lower=0, other=0)
    # Other mount points of the prefix overlay superblock (e.g. a short alias)
    # name the same files.
    devnos = {i['devno'] for i in mounts.values() if i and i.get('fstype') == 'overlay' and i.get('mount_point') == prefix}
    aliases = sorted({i['mount_point'] for i in mounts.values() if i and i.get('devno') in devnos
                      and i.get('root') == '/' and i.get('mount_point') != prefix})
    index, shipped = package_index(stock)
    staged = stage_paths(stage)
    USE = dict(exec='executed', exe='executed', mapx='mapped', map='mapped', open='opened', fd='opened')
    procs = {}
    files = {}
    other = set()
    upper = set()
    transient = set()
    exes = {}
    for e in events:
        if e.get('ev') in ('exe', 'exec') and e.get('path') and e.get('pid'):
            exes.setdefault(e['pid'], set()).add(e['path'])

    def pclass(pid):
        paths = exes.get(pid, set())
        if not paths:
            return 'unknown'
        names = {os.path.basename(x) for x in paths}
        return 'darling' if names & {'mldr', 'mldr32', 'darlingserver', 'darling'} else 'linux-tool'
    for e in events:
        if e.get('src') == 'proc' and e['ev'] in ('start', 'argv'):
            procs.setdefault(e['pid'], e.get('argv'))
            if e['ev'] == 'argv':
                procs[e['pid']] = e.get('argv')
        if e.get('ev') not in USE:
            continue
        if e.get('src') == 'fan' and not e.get('pid'):
            # pid 0: an opener outside the container's PID namespace (host side
            # of the shared cache filesystem), not a container process.
            internal_counts['host_pid0'] = internal_counts.get('host_pid0', 0) + 1
            continue
        if e.get('src') == 'fan' and (mounts.get(e.get('mnt')) or {}).get('internal'):
            if root_dev is not None and e.get('dev') == root_dev and e.get('path'):
                internal_counts['lower'] += 1
                e = dict(e, path=DARLING_ROOT + e['path'], src='fan-lower')
            else:
                internal_counts['other'] += 1
                other.add(('internal', e.get('dev'), e.get('path')))
                continue
        for alias in aliases:
            if e.get('path') and (e['path'] == alias or e['path'].startswith(alias + '/')):
                e = dict(e, path=prefix + e['path'][len(alias):])
                break
        origin, ipath = classify(e.get('path'), prefix, index,
                                 upper_exists=lambda p: os.path.lexists(os.path.join(root, p.lstrip('/'))),
                                 lower_exists=lambda p: os.path.lexists(os.path.join(root, p.lstrip('/'))))
        if origin == 'other':
            other.add(e.get('path'))
            continue
        if origin == 'prefix-transient':
            transient.add(ipath)
            continue
        if origin == 'prefix-upper':
            upper.add(ipath)
            continue
        row = files.setdefault(ipath, dict(packages=index.get(ipath, []), uses={}, pids=set(), sources=set()))
        row['uses'].setdefault(USE[e['ev']], set()).add(e['src'] + ':' + e['ev'])
        row['pids'].add(e['pid'])
        row.setdefault('classes', set()).add(pclass(e['pid']))
        if pclass(e['pid']) == 'darling':
            row.setdefault('uses_darling', set()).add(USE[e['ev']])
        row['sources'].add(e['src'])
    provider = set(provider_paths)
    darling, ours = {}, {}
    for ipath, row in files.items():
        live_fp = fingerprint(os.path.join(root, ipath.lstrip('/')))
        stock_fps = [fingerprint(os.path.join(stock, pkg, ipath.lstrip('/'))) for pkg in row['packages']]
        live_hash = live_fp[1] if live_fp and live_fp[0] != 'dir' else None
        names = sorted({os.path.basename((procs.get(p) or ['?'])[0]) for p in row['pids']})
        out = dict(packages=row['packages'], uses=sorted(row['uses']),
                   seen_by=sorted(row['sources']), processes=names[:12], process_count=len(names),
                   matches_stock=live_fp is not None and live_fp in stock_fps,
                   kind=live_fp[0] if live_fp else None,
                   process_classes=sorted(row['classes']),
                   uses_by_darling_processes=sorted(row.get('uses_darling', ())),
                   in_core_stage=ipath in staged, live_sha256=live_hash)
        if ipath in provider or not row['packages'] or not out['matches_stock']:
            out['why_ours'] = ('provider-installed' if ipath in provider else
                               'not shipped by any stock package' if not row['packages'] else
                               'bytes differ from the stock package')
            ours[ipath] = out
        else:
            darling[ipath] = out
    per_package = {}
    for pkg, n in shipped.items():
        used = sorted(p for p, r in darling.items() if pkg in r['packages'])
        per_package[pkg] = dict(used=len(used), shipped=n)
    aliases_of = symlink_aliases(index, stock, set(darling) | set(ours))
    return dict(
        darling_files=darling, ours=ours, per_package=per_package,
        symlinks_to_used_files=aliases_of,
        not_in_darling_core=sorted(p for p, r in darling.items() if 'darling-core' not in r['packages']),
        not_in_core_stage=sorted(p for p, r in darling.items() if not r['in_core_stage']),
        prefix_upper_files=len(upper), other_files=len(other), internal_mount_events=internal_counts,
        prefix_transient=sorted(transient),
        other_by_area=other_areas(other),
        prefix_aliases=aliases,
        fan_only_pids=sorted({e['pid'] for e in events if e.get('src') == 'fan' and 'pid' in e} -
                             {e['pid'] for e in events if e.get('src') == 'proc' and 'pid' in e}))


def installation_diff(stock, root='/', darling_root=DARLING_ROOT):
    """Compare the live Darling installation with the stock packages.

    Returns paths that differ from every stock copy, paths no stock package
    ships, and shipped paths that are absent."""
    index, shipped = package_index(stock)
    differ, missing = {}, []
    for path, pkgs in sorted(index.items()):
        live = os.path.join(root, path.lstrip('/'))
        if not os.path.lexists(live):
            missing.append(path)
            continue
        same = False
        for pkg in pkgs:
            ref = os.path.join(stock, pkg, path.lstrip('/'))
            if os.path.islink(ref) or os.path.islink(live):
                same = same or (os.path.islink(ref) and os.path.islink(live) and os.readlink(ref) == os.readlink(live))
            elif os.path.isfile(ref) and os.path.isfile(live):
                same = same or sha256(ref) == sha256(live)
            else:
                same = same or os.path.isdir(ref) == os.path.isdir(live)
        if not same:
            differ[path] = dict(packages=pkgs, live_sha256=None if os.path.islink(live) else sha256(live))
    added = []
    base = os.path.join(root, darling_root.lstrip('/'))
    for dirpath, dirnames, filenames in os.walk(base):
        for name in filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]:
            path = '/' + os.path.relpath(os.path.join(dirpath, name), root)
            if path not in index:
                full = os.path.join(dirpath, name)
                added.append(dict(path=path, sha256=None if os.path.islink(full) else sha256(full),
                                  link=os.readlink(full) if os.path.islink(full) else None))
    return dict(differ=differ, added=added, missing_count=len(missing), shipped=shipped,
                missing_by_package={pkg: sum(1 for m in missing if pkg in index[m]) for pkg in shipped})


def main(argv):
    if argv[0] == 'observe':
        outdir, prefix, interval, stop_file = argv[1:5]
        comm = os.environ.get('XSIM_OBSERVER_OVERLAY_COMM', 'darlingserver')
        observe(outdir, prefix, argv[5:] or ['/'], float(interval), stop_file, comm=comm)
    elif argv[0] == 'calibrate':
        workdir, rel_file, rel_exec, comm = argv[1:5]
        print(json.dumps(calibrate(workdir, rel_file, rel_exec, comm)))
    elif argv[0] == 'analyze':
        events, prefix, stock, stage, provider_json, receipt, out = argv[1:8]
        provider = json.loads(Path(provider_json).read_text()) if provider_json != '-' else []
        root_dev = json.loads(Path(receipt).read_text())['root_dev']
        result = analyze(load_events(events), prefix, stock, stage, provider, root_dev=root_dev)
        Path(out).write_text(json.dumps(result, indent=2, sort_keys=True))
    elif argv[0] == 'install-diff':
        stock, out = argv[1:3]
        Path(out).write_text(json.dumps(installation_diff(stock), indent=2, sort_keys=True))
    else:
        raise SystemExit('usage: observe OUT PREFIX INTERVAL STOPFILE [MARK...] | analyze EVENTS PREFIX STOCK STAGE PROVIDER.json OUT')


if __name__ == '__main__':
    main(sys.argv[1:])
