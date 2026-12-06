"""Container-side child ownership. This module never invokes Darling by itself."""
from __future__ import annotations
import ctypes
from dataclasses import dataclass
import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def identity(pid):
    p = Path('/proc') / str(pid)
    f = (p / 'stat').read_text().rsplit(')', 1)[1].split()
    return dict(pid=pid, birth=f[19], ppid=int(f[1]), state=f[0],
                argv_hex=(p / 'cmdline').read_bytes().hex())


def enable_subreaper():
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0):
        raise OSError(ctypes.get_errno(), 'PR_SET_CHILD_SUBREAPER')
    value = ctypes.c_int()
    if libc.prctl(37, ctypes.byref(value), 0, 0, 0) or value.value != 1:
        raise RuntimeError('subreaper flag not established')
    return identity(os.getpid())


@dataclass(frozen=True)
class Command:
    name: str
    argv: tuple[str, ...]
    timeout: float = 5.0
    executable: str | None = None


class OwnedTree:
    """One wait owner; no Popen.poll/wait/communicate may consume child status.

    All commands run after this ancestor becomes a subreaper. A missed cleanup
    deadline is recorded, but the ancestor keeps ownership until ECHILD rather
    than abandoning an uninterruptible descendant.
    """
    def __init__(self, output, term_grace=.2, kill_grace=2., parent_guard=False, idle_scan_interval=0.0):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.owner = enable_subreaper()
        self.term_grace, self.kill_grace = term_grace, kill_grace
        self.idle_scan_interval = float(idle_scan_interval)
        self._last_scan = None
        self._last_saved_payload = None
        self._last_report = None
        self._last_saved_key = None
        self._dirty = True
        self.children, self.known, self.waits, self.signals = {}, {}, [], []
        self.stop_signal = None
        self.parent_changed = False
        self.initial_parent = os.getppid()
        self.handlers = {}
        self.deadline_missed = False
        self.echild = False
        self.started = time.time()
        if parent_guard:
            # Set handlers before PDEATHSIG and close the prctl parent race.
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                self.handlers[sig] = signal.getsignal(sig)
                signal.signal(sig, self._stopped)
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(1, signal.SIGTERM, 0, 0, 0):
                raise OSError(ctypes.get_errno(), 'PR_SET_PDEATHSIG')
            if os.getppid() != self.initial_parent:
                self.parent_changed = True
                self.stop_signal = signal.SIGTERM
        self.save()

    def _stopped(self, sig, _frame):
        self.stop_signal = sig
        self.parent_changed |= os.getppid() != self.initial_parent
        self._dirty = True

    def _state_key(self):
        return (
            self.echild,
            self.deadline_missed,
            self.stop_signal,
            self.parent_changed,
            len(self.waits),
            len(self.signals),
            len(self.known),
        )

    def save(self):
        key = self._state_key()
        if not self._dirty and self._last_report is not None and key == self._last_saved_key:
            return self._last_report
        report = dict(owner=self.owner, started_unix=self.started,
                      waits=self.waits, signals=self.signals,
                      known=list(self.known.values()), echild=self.echild,
                      cleanup_deadline_missed=self.deadline_missed,
                      stop_signal=self.stop_signal,
                      parent_changed=self.parent_changed,
                      initial_parent=self.initial_parent)
        payload = json.dumps(report, indent=2) + '\n'
        if payload != self._last_saved_payload:
            p = self.output / 'ownership.json'
            temp = p.with_suffix('.tmp')
            temp.write_text(payload)
            temp.replace(p)
            self._last_saved_payload = payload
        self._last_report = report
        self._last_saved_key = key
        self._dirty = False
        return report

    def descendants(self):
        rows = {}
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():
                continue
            try:
                rows[int(p.name)] = identity(int(p.name))
            except (FileNotFoundError, ProcessLookupError):
                pass
        selected = {self.owner['pid']}
        while True:
            new = {pid for pid, r in rows.items() if r['ppid'] in selected}
            previous = len(selected)
            selected |= new
            if len(selected) == previous:
                break
        result = [rows[pid] for pid in selected if pid != self.owner['pid'] and pid in rows]
        for row in result:
            key = (row['pid'], row['birth'])
            if self.known.get(key) != row:
                self.known[key] = row
                self._dirty = True
        self._last_scan = time.monotonic()
        return result

    def _scan_if_due(self, force=False):
        if (
            force
            or self.idle_scan_interval <= 0
            or self._last_scan is None
            or (time.monotonic() - self._last_scan) >= self.idle_scan_interval
        ):
            return self.descendants()
        return None

    def drain(self):
        """WNOWAIT permits a birth snapshot before the sole consuming waitpid."""
        self._scan_if_due()
        while True:
            try:
                event = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                if not self.echild:
                    self.echild = True
                    self._dirty = True
                self.save()
                return True
            except InterruptedError:
                continue
            if event is None:
                if self.echild:
                    self.echild = False
                    self._dirty = True
                self.save()
                return False
            self._scan_if_due(force=True)
            try:
                row = identity(event.si_pid)
            except (FileNotFoundError, ProcessLookupError):
                row = dict(pid=event.si_pid, birth=None, identity_missing=True)
            while True:
                try:
                    pid, status = os.waitpid(event.si_pid, 0)
                    break
                except InterruptedError:
                    continue
            assert pid == event.si_pid
            code = os.waitstatus_to_exitcode(status)
            self.waits.append(dict(pid=pid, birth=row.get('birth'),
                                   raw_wait_status=status, decoded_exit=code,
                                   unix_time=time.time(), identity_before_wait=row,
                                   cleanup_signals=[a for a in self.signals
                                                    if a['pid'] == pid and a['birth'] == row.get('birth')]))
            if pid in self.children:
                # Prevent Popen.__del__ from attempting its own consuming wait.
                self.children[pid]['popen'].returncode = code
            self.echild = False
            self._dirty = True
            self.save()

    def spawn(self, command, cleanup_phase=False):
        assert cleanup_phase or self.stop_signal is None, 'owner stopping before spawn'
        assert command.argv and command.timeout > 0
        if 'darling' in command.argv:
            for check in ('disk_floor.py',):
                with (self.output / (command.name + '.' + check + '.stdout')).open('xb') as out, (self.output / (command.name + '.' + check + '.stderr')).open('xb') as err:
                    subprocess.run([sys.executable, str(Path(__file__).with_name(check))], stdout=out, stderr=err, check=True)
        stdout = (self.output / (command.name + '.stdout')).open('xb')
        stderr = (self.output / (command.name + '.stderr')).open('xb')
        try:
            # Only the stable interpreter is spawned here. Arbitrary helper exec
            # failure occurs in this same owned PID and exits127 through the relay,
            # so Popen cannot silently consume that helper's failed-exec wait.
            relay = Path(__file__).resolve()
            child = subprocess.Popen([sys.executable, '-B', str(relay), '--relay',
                                      command.executable or command.argv[0],
                                      json.dumps(list(command.argv))],
                                     stdout=stdout, stderr=stderr, start_new_session=True)
        finally:
            stdout.close()
            stderr.close()
        self.children[child.pid] = dict(popen=child, command=command,
                                       started_monotonic=time.monotonic(), started_unix=time.time(),
                                       birth=identity(child.pid)['birth'])
        self.echild = False
        self._dirty = True
        self.descendants()
        self.save()
        return child.pid

    def signal_descendants(self, signo):
        for row in sorted(self.descendants(), key=lambda r: r['pid'], reverse=True):
            if row['state'] == 'Z':
                continue
            try:
                fd = os.pidfd_open(row['pid'])
                try:
                    now = identity(row['pid'])
                    if now['birth'] != row['birth']:
                        raise RuntimeError('PID reused before signal')
                    signal.pidfd_send_signal(fd, signo)
                    self.signals.append(dict(pid=row['pid'], birth=row['birth'],
                                             signal=signal.Signals(signo).name,
                                             unix_time=time.time(), owned_cleanup=True))
                    self._dirty = True
                finally:
                    os.close(fd)
            except (FileNotFoundError, ProcessLookupError):
                pass
        self.save()

    def close(self):
        if self.drain():
            return self.save()
        self.signal_descendants(signal.SIGTERM)
        deadline = time.monotonic() + self.term_grace
        while not self.drain() and time.monotonic() < deadline:
            time.sleep(.005)
        if not self.echild:
            self.signal_descendants(signal.SIGKILL)
            deadline = time.monotonic() + self.kill_grace
            while not self.drain():
                if time.monotonic() >= deadline and not self.deadline_missed:
                    self.deadline_missed = True
                    self._dirty = True
                    self.save()
                # Retain the ancestor until ECHILD even after a cleanup failure.
                time.sleep(.005)
        assert self.echild and not self.descendants()
        return self.save()

    def finish(self):
        final = self.close()
        for sig, handler in self.handlers.items():
            signal.signal(sig, handler)
        self.handlers.clear()
        return final

    def run(self, command, abort=None, drain_after_primary=.03, cleanup_phase=False):
        pid = self.spawn(command, cleanup_phase=cleanup_phase)
        entry = self.children[pid]
        reason = None
        while not any(w['pid'] == pid and w['birth'] == entry['birth'] for w in self.waits):
            self.drain()
            if any(w['pid'] == pid and w['birth'] == entry['birth'] for w in self.waits):
                break
            if self.stop_signal is not None and not cleanup_phase:
                reason = 'owner-signal'
                break
            if abort is not None and abort():
                reason = 'controller-stop'
                break
            if time.monotonic() - entry['started_monotonic'] >= command.timeout:
                reason = 'timeout'
                break
            time.sleep(.005)
        if reason is None:
            deadline = time.monotonic() + drain_after_primary
            while not self.drain() and time.monotonic() < deadline:
                time.sleep(.005)
        final = self.close()
        result = next(w for w in self.waits if w['pid'] == pid and w['birth'] == entry['birth'])
        out = dict(name=command.name, argv=list(command.argv), executable=command.executable,
                   primary_pid=pid, primary_exit=result['decoded_exit'], reason=reason,
                   successful=reason is None and result['decoded_exit'] == 0 and not self.deadline_missed,
                   echild=final['echild'], raw_waits=list(self.waits),
                   started_unix=entry['started_unix'], finished_unix=time.time())
        (self.output / 'command-result.json').write_text(json.dumps(out, indent=2) + '\n')
        return out

def audit(report):
    import hashlib,stat,base64
    B=Path('/mnt/DATA/xsim-linux-cache');E=B/'evidence/display-semaphore-panic-20261026-r9';report=Path(report);v=json.loads(report.read_text());overlay=Path(v['overlay']);names={'darlingserver':'/usr/bin/darlingserver','dyld':'/usr/libexec/darling/usr/lib/dyld','mldr':'/usr/libexec/darling/usr/libexec/darling/mldr','host-launchd':'/usr/libexec/darling/sbin/launchd',**{n:'/usr/libexec/darling/usr/lib/system/'+n for n in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']},'libxsim_kernel_sim.dylib':str(overlay/'usr/lib/system/libxsim_kernel.dylib'),'libsystem_sim_kernel.dylib':str(overlay/'usr/lib/system/libsystem_sim_kernel.dylib')}
    def file(p):
     p=Path(p);fd=os.open(p,os.O_RDONLY|os.O_NOATIME);s=os.fstat(fd)
     with os.fdopen(fd,'rb')as f:h=hashlib.file_digest(f,'sha256').hexdigest()
     return dict(sha256=h,inode=s.st_ino,device=s.st_dev,mode=stat.S_IMODE(s.st_mode),uid=s.st_uid,gid=s.st_gid,atime_ns=s.st_atime_ns,mtime_ns=s.st_mtime_ns,ctime_ns=s.st_ctime_ns,xattrs={k:base64.b64encode(os.getxattr(p,k)).decode()for k in os.listxattr(p)})
    files={p:file(p)for p in names.values()};assert all(files[p]['sha256']==v['files'][n]['sha256']for n,p in names.items()),files
    rows=[]
    for p in Path('/proc').iterdir():
     if not p.name.isdigit()or int(p.name)==os.getpid():continue
     try:
      fields=(p/'stat').read_text().rsplit(')',1)[1].split();argv=(p/'cmdline').read_bytes();maps=(p/'maps').read_text();row=dict(pid=int(p.name),starttime=fields[19],ppid=int(fields[1]),state=fields[0],raw_exit_code=int(fields[49]),argv=argv.replace(b'\0',b' ').decode(errors='replace'),argv_hex=argv.hex(),pid_namespace=os.readlink(p/'ns/pid'),maps=maps,task_tracers={t.name:int(next(l.split()[1]for l in(t/'status').read_text().splitlines()if l.startswith('TracerPid:')))for t in(p/'task').iterdir()});assert not any(row['task_tracers'].values()),row
      if row['argv'].startswith('darlingserver '):row.update(exe=file(p/'exe'),exe_path=os.readlink(p/'exe'),status=(p/'status').read_text(),environment=(p/'environ').read_bytes().decode().split('\0'))
      rows.append(row)
     except (FileNotFoundError,ProcessLookupError):pass
    print(json.dumps(dict(unix_time=time.time(),report=str(report),report_sha256=file(report)['sha256'],prefix=v['prefix'],files=files,inventory=rows,server=[r for r in rows if r['argv'].startswith('darlingserver ')],originals=[r for r in rows if '/RuntimeRoot/'in r['maps']],zombies=[dict(pid=r['pid'],starttime=r['starttime'],raw_exit_code=r['raw_exit_code'])for r in rows if r['state']=='Z'],boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),mountinfo=Path('/proc/self/mountinfo').read_text()),indent=2))

def prepare_validation_directory(output):
    """Create the controller-owned output directory before any server exists."""
    import stat
    directory = Path(output) / 'validation'
    directory.mkdir(mode=0o700)
    st = directory.stat()
    receipt = dict(path=str(directory), uid=st.st_uid, gid=st.st_gid,
                   mode=stat.S_IMODE(st.st_mode), inode=st.st_ino, device=st.st_dev,
                   pid_namespace=os.readlink('/proc/self/ns/pid'),
                   mount_namespace=os.readlink('/proc/self/ns/mnt'), unix=time.time())
    (Path(output) / 'validation-directory.json').write_text(json.dumps(receipt, indent=2))
    return receipt


DEFAULT_RLIMIT_NOFILE_SOFT = 16384


def _raise_nofile_soft_limit(target_soft=DEFAULT_RLIMIT_NOFILE_SOFT):
    import resource
    cur, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if hard == resource.RLIM_INFINITY:
        new_soft = max(cur, target_soft)
    else:
        new_soft = min(hard, max(cur, target_soft))
    if new_soft != cur:
        resource.setrlimit(resource.RLIMIT_NOFILE, (new_soft, hard))
    return (new_soft, hard)


def serve(output,label,prefix):
    import resource
    E=Path(output);label,prefix=label,prefix;out=E/label;out.mkdir()
    level_file = E/'server-log-level'
    level = level_file.read_text().strip() if level_file.exists() else 'debug'
    if level not in ('debug', 'warning'): raise ValueError('unsupported server log level')
    os.environ.update(DPREFIX=prefix,DSERVER_LOG_LEVEL=level,XSIM_IOKIT_POWER_BRIDGE='/mnt/DATA/xsim-linux-cache/evidence/display-semaphore-panic-20261026-r26-r9/power/power.sock')
    # Reuse the freshly authenticated real bridge, never a new listener.
    os.environ['XSIM_IOKIT_POWER_BRIDGE']=str(E/'power.sock')
    os.environ.update(XSIM_LSD_RUNTIME_ROOT='/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot',XSIM_LSD_VALIDATION_DIRECTORY=str(E/'validation'))
    if label == 'candidate': prepare_validation_directory(E)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));resource.setrlimit(resource.RLIMIT_RTPRIO,(63,63))
    _raise_nofile_soft_limit()
    cap='-all,+chown,+dac_override,+fowner,+fsetid,+kill,+setgid,+setuid,+setpcap,+net_bind_service,+net_raw,+sys_chroot,+sys_ptrace,+sys_admin,+mknod,+audit_write,+setfcap'
    stats_file = E / 'dserver-call-stats-path'
    stats_path = stats_file.read_text().strip() if stats_file.is_file() else ''
    if stats_path:
        os.environ['XSIM_DSERVER_CALL_STATS'] = stats_path
    else:
        os.environ.pop('XSIM_DSERVER_CALL_STATS', None)
    tree=OwnedTree(out/'ownership',idle_scan_interval=1.0);cmd=Command('server-start',('setpriv','--bounding-set='+cap,'timeout','--kill-after=5','40','darling','shell','/usr/bin/true'),50);pid=tree.spawn(cmd)
    (out/'supervisor.json').write_text(json.dumps(tree.owner,indent=2)+'\n')
    startup_completed = False
    while not(out/'stop').exists():
     tree.drain()
     if not startup_completed and any(w['pid']==pid for w in tree.waits):
      (out/'startup-completed').touch()
      startup_completed = True
     time.sleep(.02)
    (out/'final.json').write_text(json.dumps(tree.finish(),indent=2)+'\n')


SOURCE_ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get('XSIM_FILESYSTEM_ROOT', '/mnt/DATA/xsim-linux-cache'))
OUTPUT = BASE/'display-ls-client-init-scope-20261028-r1'
PRIOR = BASE/'display-liblaunch-spawn-contract-20261027-r1'
def record(name, argv, timeout=90):
    start=time.time(); tick=time.monotonic()
    r=subprocess.run([str(x) for x in argv],capture_output=True,timeout=timeout)
    (OUTPUT/(name+'.stdout')).write_bytes(r.stdout);(OUTPUT/(name+'.stderr')).write_bytes(r.stderr)
    (OUTPUT/(name+'.json')).write_text(json.dumps(dict(command=[str(x) for x in argv],exit_code=r.returncode,elapsed_seconds=time.monotonic()-tick,started_unix=start,finished_unix=time.time()),indent=2))
    if r.returncode: raise RuntimeError((name,r.returncode,r.stderr[-2000:]))
    return r.stdout

def host_prepare(reuse=False):
    import hashlib,shutil
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    entry=json.loads(record('entry',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json']))
    assert not entry['server'] and not entry['originals']
    for prefix in ['display-l10-prefix','display-ofd-r7-prefix']:
        record(prefix+'-stale-init',D+['python3','-c',"from pathlib import Path;import sys;p=Path(sys.argv[1]);p.rename(sys.argv[2]) if p.exists() else None",BASE/prefix/'.init.pid',OUTPUT/(prefix+'-stale-init')])
    for name,dest in {'darlingserver':'/usr/bin/darlingserver','libsystem_kernel.dylib':'/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib','libxsim_kernel.dylib':'/usr/libexec/darling/usr/lib/system/libxsim_kernel.dylib'}.items():
        record('install-'+name,['docker','cp',BASE/'display-lsd-r10/capsule'/name,'xsim-display:'+dest])
        mode=entry['files'][dest]['mode'];record('mode-'+name,D+['chmod',oct(mode)[2:],dest])
    if not reuse:
        host_start_bridge()
    record('start-candidate',['docker','exec','--privileged','--user','root','-d','xsim-display','python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'serve',OUTPUT,'candidate',BASE/'display-l10-prefix'])
    for _ in range(550):
        if (OUTPUT/'candidate/startup-completed').exists():break
        time.sleep(.1)
    a=json.loads(record('candidate-live',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-lsd-r10/provider/snapshot.json']))
    assert len(a['server'])==1 and not a['originals'];(OUTPUT/'candidate-identity.json').write_text(json.dumps(a['server'][0],indent=2))
    if reuse: return
    host_build_clients()
    host_witness()

def host_start_bridge():
    bridge=Path(os.environ['XSIM_BUILD_OUTPUT'])/'display/power/iokit_power_bridge' if os.environ.get('XSIM_BUILD_OUTPUT') else BASE/'evidence/display-post-getter-20261026-r6/power/iokit_power_bridge'
    proc=subprocess.Popen([str(bridge),'--socket',str(OUTPUT/'power.sock'),'--log',str(OUTPUT/'bridge.jsonl'),'--owner','display'],stdout=(OUTPUT/'bridge.stdout').open('wb'),stderr=(OUTPUT/'bridge.stderr').open('wb'),start_new_session=True)
    (OUTPUT/'bridge-identity.json').write_text(json.dumps(identity(proc.pid),indent=2))
    for _ in range(100):
        if (OUTPUT/'power.sock').is_socket():break
        time.sleep(.1)
    assert (OUTPUT/'power.sock').is_socket()

def host_build_clients():
    # Framework calls and Preferences remain the retained original inputs.
    tbd=(PRIOR/'client-libSystem.tbd').read_text().replace('_getpid,','_getpid, _getuid, _geteuid,')
    (OUTPUT/'client-libSystem.tbd').write_text(tbd)
    for control in [True,False]:
        name='witness-control' if control else 'ls-client-logged-sim'
        args=['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-DWITNESS_PATH="/Volumes/SystemRoot'+str(OUTPUT/'client-main.log')+'"']
        if control:args+=['-DWITNESS_CONTROL=1']
        record(name+'-compile',args+['-c',str(SOURCE_ROOT/'tools/display_ls_client.c'),'-o',OUTPUT/(name+'.o')])
        record(name+'-link',['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5','-o',OUTPUT/name,OUTPUT/(name+'.o'),OUTPUT/'client-libSystem.tbd'])
        (OUTPUT/name).chmod(0o555)

def host_witness():
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    import shutil
    out=OUTPUT/'witness-run';out.mkdir()
    shutil.copy2(OUTPUT/'candidate-identity.json',out/'candidate-identity.json')
    record('same-darwin-witness-r3',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_ls_client.py'),'control',out],430)
    assert b'darwin_uid=1000 euid=1000' in record('witness-log-read',D+['cat',OUTPUT/'client-main.log'])
    (OUTPUT/'client-main.log').rename(OUTPUT/'witness-control.log')


def host_restore():
    import hashlib,base64
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    if not (OUTPUT/'accepted-stop.json').exists() and not (OUTPUT/'entry.stdout').exists():
        # Preparation refused before the accepted owner was asked to stop.
        return
    if (OUTPUT/'candidate').exists():
        record('candidate-stop',D+['touch',OUTPUT/'candidate/stop'])
        deadline=time.monotonic()+60
        while not (OUTPUT/'candidate/final.json').exists():
            if time.monotonic()>deadline and not (OUTPUT/'candidate-stop-deadline-missed.json').exists():
                (OUTPUT/'candidate-stop-deadline-missed.json').write_text(json.dumps(dict(unix=time.time(),deadline_seconds=60)))
            time.sleep(.1)
        final=json.loads((OUTPUT/'candidate/final.json').read_text());assert final['echild']
        a=json.loads(record('candidate-stopped',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-lsd-r10/provider/snapshot.json']));assert not a['server'] and not a['originals']
    elif not (OUTPUT/'entry.stdout').exists():
        import shutil
        shutil.copy2(OUTPUT/'accepted-entry.stdout',OUTPUT/'entry.stdout')
    record('restore-bytes',D+['python3','-c',"""from pathlib import Path
import json,os,base64,hashlib,sys
E=Path(sys.argv[1]);B=Path('/mnt/DATA/xsim-linux-cache');a=json.loads((E/'entry.stdout').read_text())
for n,d in {'darlingserver':'/usr/bin/darlingserver','libsystem_kernel.dylib':'/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib','libxsim_kernel.dylib':'/usr/libexec/darling/usr/lib/system/libxsim_kernel.dylib'}.items():
 v=a['files'][d];data=(B/'display-lsd-r10/rollback'/n).read_bytes();assert hashlib.sha256(data).hexdigest()==v['sha256'];p=Path(d);p.write_bytes(data);os.chown(p,v['uid'],v['gid']);os.chmod(p,v['mode'])
 for k in os.listxattr(p):
  if k not in v['xattrs']:os.removexattr(p,k)
 for k,val in v['xattrs'].items():os.setxattr(p,k,base64.b64decode(val))
 os.utime(p,ns=(v['atime_ns'],v['mtime_ns']))
""",OUTPUT])
    record('start-accepted',['docker','exec','--privileged','--user','root','-d','xsim-display','python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'serve',OUTPUT,'accepted-restored',BASE/'display-ofd-r7-prefix'])
    for _ in range(550):
        if (OUTPUT/'accepted-restored/startup-completed').exists():break
        time.sleep(.1)
    a=json.loads(record('restored',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json']))
    assert len(a['server'])==1 and not a['originals'];assert a['report_sha256']=='0fe34c85b9f9ad8b97a0604a361290a3aeef4ddfc6c2545bb711291d7746f983'
    assets=json.loads((BASE/'evidence/display-lsd-receiving-20261026-r10/retained-assets.json').read_text())
    for p,v in assets.items():
        if 'link' in v:assert os.readlink(p)==v['link']
        else:assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==v['sha256']
    bridge=json.loads((OUTPUT/'bridge-identity.json').read_text());assert identity(bridge['pid'])['birth']==bridge['birth']
    record('inhibitors',['systemd-inhibit','--list','--no-pager'])
    (OUTPUT/'restoration.json').write_text(json.dumps(dict(passed=True,composition='425701ebf9caae0d99d045fd3260bddb68a66e649c807eab55225620e10c21a9',assets=len(assets),provider_hashes=10,report=a['report_sha256'],server=a['server'][0],zombies=a['zombies'],bridge=bridge,subreaper=json.loads((OUTPUT/'accepted-restored/supervisor.json').read_text())),indent=2))

def host_path_control():
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    tbd=(OUTPUT/'client-libSystem.tbd').read_text().replace('x86_64-ios-simulator','x86_64-macos').replace('_getpid,','dyld_stub_binder, _getpid,')
    (OUTPUT/'host-libSystem.tbd').write_text(tbd)
    record('host-witness-compile-r2',['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-DWITNESS_CONTROL=1','-DWITNESS_PATH="/Volumes/SystemRoot'+str(OUTPUT/'client-main.log')+'"','-c',str(SOURCE_ROOT/'tools/display_ls_client.c'),'-o',OUTPUT/'host-witness.o'])
    record('host-witness-link-r2',['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-o',OUTPUT/'host-witness',OUTPUT/'host-witness.o',OUTPUT/'host-libSystem.tbd'])
    (OUTPUT/'host-witness').chmod(0o555)
    numeric='/Volumes/SystemRoot'+str(BASE/'bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-numeric-exec')
    record('same-identity-host-path',D+['env','DPREFIX='+str(BASE/'display-l10-prefix'),'darling','shell','env','-i',numeric,'/Volumes/SystemRoot'+str(OUTPUT/'host-witness')],40)
    assert b'darwin_uid=1000 euid=1000' in record('witness-log-read',D+['cat',OUTPUT/'client-main.log'])
    (OUTPUT/'client-main.log').rename(OUTPUT/'host-path-control.log')

def input_auth():
    import hashlib
    rt=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
    out={}
    for name,expected in json.loads((OUTPUT/'original-images.json').read_text()).items():
        with (rt/name).open('rb') as f: value=hashlib.file_digest(f,'sha256').hexdigest()
        assert value==expected;out[name]=value
    app=PRIOR/'device/data/Applications/Preferences.app'
    assert app.is_symlink() and str(app.resolve()).startswith(str(rt))
    out['Preferences']=hashlib.sha256((app/'Preferences').read_bytes()).hexdigest()
    assert out['Preferences']=='3503b3e6d657e1ec13ca823921106121cdeefc05e5b3f597d6a2ddbffaea6786'
    expected=json.loads((PRIOR/'account-applied.stdout').read_text())['files']
    for name,row in expected.items():
        path=BASE/'display-l10-prefix/private/etc'/name
        value=hashlib.sha256(path.read_bytes()).hexdigest();assert value==row['sha256'];out['account-'+name]=value
    print(json.dumps(out,indent=2))

def owned_command(output,timeout,argv):
    tree=OwnedTree(output)
    result=tree.run(Command('control',tuple(argv),float(timeout)))
    print(json.dumps(result,indent=2))
    if not result['successful']: raise SystemExit(1)

def stop_controller():
    row=json.loads((OUTPUT/'mainlog-controller/helper-ownership/ownership.json').read_text())['owner']
    assert identity(row['pid'])['birth']==row['birth']
    failed=OUTPUT/'exit-observer/stdout'
    if failed.exists() and 'Program terminated with signal SIGTRAP' in failed.read_text():
        observed=json.loads((OUTPUT/'exit-observer/before.json').read_text())
        try:
            live=identity(observed['pid'])
            assert live['birth']!=observed['birth'] or live['state']=='Z'
        except FileNotFoundError:pass
        print(json.dumps(dict(reason='observer-affected manager termination; failed capture cleanup',identity=row,unix=time.time())))
        os.kill(row['pid'],signal.SIGTERM)
        return
    result=json.loads((OUTPUT/'mainlog-command-result.json').read_text())
    assert result['primary_exit'] in (0,78) and result['finished_unix']<time.time()
    # Original wait completed before this explicit controller cleanup request.
    stdout=(OUTPUT/'mainlog-controller/helper-ownership/original-api-client.stdout').read_text()
    assert 'wait_status=19968' in stdout
    print(json.dumps(dict(reason='natural client wait completed; no progressing client',identity=row,unix=time.time())))
    os.kill(row['pid'],signal.SIGTERM)

def bridge_auth():
    import hashlib
    initial=json.loads((OUTPUT/'bridge-identity.json').read_text());row=identity(initial['pid']);assert row['birth']==initial['birth']
    proc=Path('/proc')/str(row['pid']);exe=proc/'exe';expected=BASE/'evidence/display-post-getter-20261026-r6/power/iokit_power_bridge'
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==hashlib.sha256(expected.read_bytes()).hexdigest()
    fds={p.name:os.readlink(p) for p in(proc/'fd').iterdir()}
    assert any('/run/systemd/inhibit/' in v for v in fds.values())
    assert (OUTPUT/'power.sock').is_socket()
    assert '--owner display' in bytes.fromhex(row['argv_hex']).replace(b'\0',b' ').decode()
    print(json.dumps(dict(identity=row,fds=fds,exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),socket=str(OUTPUT/'power.sock')),indent=2))

def wait_passive_ready(process, receipt, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('passive watcher exited before load')
        if Path(receipt).exists():
            return json.loads(Path(receipt).read_text())
        time.sleep(.02)
    raise RuntimeError('passive watcher did not arm before load')


def capture_backend_log(log, output, offset, cap_bytes=128*1024*1024, block=1024*1024):
    """Bounded, failure-preserving backend log capture from the round's offset.

    The retained prefix is kept and the index records truncation, so a capped
    copy is an explicit partial capture rather than a blocked whole-log copy.
    """
    retained = 0
    Path(output).mkdir(parents=True, exist_ok=True)
    with Path(log).open('rb') as source, (Path(output)/'backend-raw.log').open('wb') as sink:
        source.seek(offset)
        while retained < cap_bytes:
            chunk = source.read(min(block, cap_bytes - retained))
            if not chunk:
                break
            sink.write(chunk)
            retained += len(chunk)
        truncated = retained == cap_bytes and bool(source.read(1))
    (Path(output)/'backend-index.json').write_text(json.dumps(dict(
        path=str(log), offset=offset, end=Path(log).stat().st_size,
        retained_bytes=retained, truncated=truncated, cap_bytes=cap_bytes)))
    return retained, truncated


def host_measure(observe=False, environment=False, sequential=False, fault=False, memory=False, registration=False, notifyd=False, send=False, handshake=False, copyout=False, startup=False, container=False):
    if environment:
        from observe_display_client_exit import require_environment_capture
        require_environment_capture()
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    if os.environ.get('XSIM_DISPLAY_REGISTER_HOST'): D[2:2]=['--env','XSIM_DISPLAY_REGISTER_HOST=1']
    if os.environ.get('XSIM_DISPLAY_DIRECTORY_ERROR'): D[2:2]=['--env','XSIM_DISPLAY_DIRECTORY_ERROR=1']
    if os.environ.get('XSIM_DISPLAY_GETATTRLIST_BACKEND'): D[2:2]=['--env','XSIM_DISPLAY_GETATTRLIST_BACKEND=1']
    if os.environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP'): D[2:2]=['--env','XSIM_DISPLAY_DATABASE_BOOTSTRAP=1']
    if os.environ.get('XSIM_DISPLAY_POST_DIAGNOSTICD'): D[2:2]=['--env','XSIM_DISPLAY_POST_DIAGNOSTICD=1']
    if os.environ.get('XSIM_DISPLAY_SPRINGBOARD'): D[2:2]=['--env','XSIM_DISPLAY_SPRINGBOARD=1']
    observer=backend_observer=send_observer=notifyd_observer=handshake_observer=lsd_observer=container_observer=cfprefsd_observer=domain_observer=ui_observer=watch=None
    log=None; offset=None
    try:
        if os.environ.get('XSIM_DISPLAY_TRANSFORMER')=='1':
            ui_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_notifyd.py'),'--service','springboard','--container-error','--auth-records',str(OUTPUT/'passive-mainlog/summary.json'),'--output',str(OUTPUT/'ui-observer')],stdout=(OUTPUT/'ui-observer-launch.stdout').open('wb'),stderr=(OUTPUT/'ui-observer-launch.stderr').open('wb'))
            wait_passive_ready(ui_observer,OUTPUT/'ui-observer/ready.json')
        if os.environ.get("XSIM_DISPLAY_IDENTITY_BACKEND"):
            if send: raise ValueError("backend debugger requires exclusive server tracer ownership")
            server=json.loads((OUTPUT/"candidate-identity.json").read_text())
            backend_observer=subprocess.Popen(D+(["env","XSIM_DISPLAY_BOOTSTRAP_OWNER=1"] if os.environ.get("XSIM_DISPLAY_BOOTSTRAP_OWNER") else [])+["python3","-B",str(SOURCE_ROOT/"tools/observe_display_identity_backend.py"),"--pid",str(server["pid"]),"--birth",server["starttime"],"--output",str(OUTPUT/"identity-backend")],stdout=(OUTPUT/"backend-launch.stdout").open("wb"),stderr=(OUTPUT/"backend-launch.stderr").open("wb"))
            wait_passive_ready(backend_observer,OUTPUT/"identity-backend/ready.json")
        if os.environ.get("XSIM_DISPLAY_BOOTSTRAP_DOMAIN"):
            domain_observer=subprocess.Popen(D+['env','XSIM_DISPLAY_DOMAIN_TRIGGER='+str(OUTPUT/'cfprefsd-observer'),'python3','-B',str(SOURCE_ROOT/'tools/observe_display_notifyd.py'),'--service','bootstrap-domain','--container-error','--output',str(OUTPUT/'domain-observer')],stdout=(OUTPUT/'domain-launch.stdout').open('wb'),stderr=(OUTPUT/'domain-launch.stderr').open('wb'))
            wait_passive_ready(domain_observer, OUTPUT/'domain-observer/ready.json')
        if container:
            cfprefsd_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_notifyd.py'),'--service','cfprefsd','--container-error','--output',str(OUTPUT/'cfprefsd-observer')],stdout=(OUTPUT/'cfprefsd-launch.stdout').open('wb'),stderr=(OUTPUT/'cfprefsd-launch.stderr').open('wb'))
            wait_passive_ready(cfprefsd_observer, OUTPUT/'cfprefsd-observer/ready.json')
        if container:
            container_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_notifyd.py'),'--service','container-system','--container-error','--auth-records',str(OUTPUT/'passive-mainlog/summary.json'),'--output',str(OUTPUT/'container-observer')],stdout=(OUTPUT/'container-launch.stdout').open('wb'),stderr=(OUTPUT/'container-launch.stderr').open('wb'))
            wait_passive_ready(container_observer, OUTPUT/'container-observer/ready.json')
        if copyout:
            lsd_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_notifyd.py'),'--service','lsd','--container-error','--auth-records',str(OUTPUT/'mainlog-live-auth/capture.json'),'--output',str(OUTPUT/'lsd-observer')],stdout=(OUTPUT/'lsd-launch.stdout').open('wb'),stderr=(OUTPUT/'lsd-launch.stderr').open('wb'))
            wait_passive_ready(lsd_observer, OUTPUT/'lsd-observer/ready.json')
        if handshake:
            handshake_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_handshake.py'),
                '--target','/Volumes/SystemRoot'+str(BASE/'display-lsd-r10-overlay/sbin/launchd_sim'),
                '--output',str(OUTPUT/'handshake-observer'),'--arm-log',str(OUTPUT/'client-main.log')],
                stdout=(OUTPUT/'handshake-launch.stdout').open('wb'),stderr=(OUTPUT/'handshake-launch.stderr').open('wb'))
            wait_passive_ready(handshake_observer, OUTPUT/'handshake-observer/armed.json')
        if send:
            server=json.loads((OUTPUT/'candidate-identity.json').read_text())
            send_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_send.py'),
                '--pid',str(server['pid']),'--birth',server['starttime'],'--output',str(OUTPUT/'send-observer'),'--arm',str(OUTPUT/'request-observer')],
                stdout=(OUTPUT/'send-launch.stdout').open('wb'),stderr=(OUTPUT/'send-launch.stderr').open('wb'))
            wait_passive_ready(send_observer,OUTPUT/'send-observer.armed.json')
        if observe:
            observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/launch_qualified_observer.py'),'--contract','suite-v1','--qualify','--receipt',str(OUTPUT/'qualification.json'),'--observer',str(SOURCE_ROOT/'tools/observe_display_client_exit.py'),'--test','/workspace/tests/test_display_client_exit_observer.py','--','python3','-B',str(SOURCE_ROOT/'tools/observe_display_client_exit.py'),'--target','/Volumes/SystemRoot'+str(BASE/'display-lsd-r10-overlay/sbin/launchd_sim') if environment else '/Volumes/SystemRoot'+str(OUTPUT/'ls-client-logged-sim'),'--output',str(OUTPUT/'exit-observer')]+(['--environment'] if environment else []),stdout=(OUTPUT/'observer-launch.stdout').open('wb'),stderr=(OUTPUT/'observer-launch.stderr').open('wb'))
        if fault:
            observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_client_fault.py'),'--target','/Volumes/SystemRoot'+str(OUTPUT/'ls-client-logged-sim'),'--output',str(OUTPUT/'fault-observer')],stdout=(OUTPUT/'observer-launch.stdout').open('wb'),stderr=(OUTPUT/'observer-launch.stderr').open('wb'))
            wait_passive_ready(observer, OUTPUT/'fault-observer/ready.json')
        if notifyd:
            notifyd_observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_notifyd.py'),'--output',str(OUTPUT/'notifyd-observer')],stdout=(OUTPUT/'notifyd-launch.stdout').open('wb'),stderr=(OUTPUT/'notifyd-launch.stderr').open('wb'))
            wait_passive_ready(notifyd_observer, OUTPUT/'notifyd-observer/ready.json')
        if registration:
            observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_registration_request.py'),'--target','/Volumes/SystemRoot'+str(OUTPUT/'ls-client-logged-sim'),'--output',str(OUTPUT/'request-observer')],stdout=(OUTPUT/'observer-launch.stdout').open('wb'),stderr=(OUTPUT/'observer-launch.stderr').open('wb'))
            wait_passive_ready(observer, OUTPUT/'request-observer/ready.json')
        if memory:
            observer=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/observe_display_memory_warning.py'),'--target','/Volumes/SystemRoot'+str(OUTPUT/'ls-client-logged-sim'),'--output',str(OUTPUT/'memory-observer')],stdout=(OUTPUT/'observer-launch.stdout').open('wb'),stderr=(OUTPUT/'observer-launch.stderr').open('wb'))
            wait_passive_ready(observer, OUTPUT/'memory-observer/ready.json')
        watch=subprocess.Popen(D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_ls_client.py'),'watch',str(OUTPUT)],stdout=(OUTPUT/'watch.stdout').open('wb'),stderr=(OUTPUT/'watch.stderr').open('wb'))
        wait_passive_ready(watch, OUTPUT/'watch-ready.json')
        log=BASE/'display-l10-prefix/private/var/log/dserver.log'
        offset=log.stat().st_size
        record('original-run',D+(['env','XSIM_DISPLAY_REGISTER_HOST=1','python3','-B',str(SOURCE_ROOT/'tools/stage_display_host_endpoint.py'),'--container-original'] if os.environ.get('XSIM_DISPLAY_REGISTER_HOST') else ['python3','-B',str(SOURCE_ROOT/'tools/run_display_ls_client.py'),'container-startup' if container else 'startup' if startup else 'copyout' if copyout else 'sequential' if sequential else 'run'])+[OUTPUT],2050 if container else 800 if startup else 550 if copyout else 430)
    finally:
        # Signal every started controller before waiting. A failed readiness check
        # must not strand earlier observers, and one failed wait must not skip others.
        stops = [(ui_observer, OUTPUT/'ui-observer/stop',120),
                 (domain_observer, OUTPUT/'domain-observer/stop', 120),
                 (cfprefsd_observer, OUTPUT/'cfprefsd-observer/stop', 120),
                 (backend_observer, OUTPUT/'stop', 120),
                 (handshake_observer, OUTPUT/'handshake-observer/stop', 25),
                 (watch, OUTPUT/'watch-mainlog-stop', 15),
                 (observer, OUTPUT/('request-observer/stop' if registration else 'stop'), 20),
                 (notifyd_observer, OUTPUT/'notifyd-observer/stop', 120),
                 (lsd_observer, OUTPUT/'lsd-observer/stop', 120),
                 (container_observer, OUTPUT/'container-observer/stop', 120),
                 (send_observer, OUTPUT/'send-observer.stop', 25)]
        errors=[]
        for process, marker, timeout in stops:
            if process is not None:
                try:
                    marker.parent.mkdir(parents=True, exist_ok=True)
                    subprocess.run(D+['touch',str(marker)],check=True)
                except BaseException as error: errors.append(repr(error))
        for process, marker, timeout in stops:
            if process is not None:
                try:
                    if process.wait(timeout=timeout): errors.append(str(marker)+' failed')
                except BaseException as error: errors.append(repr(error))
        (OUTPUT/'observer-cleanup.json').write_text(json.dumps(dict(errors=errors)))
        if errors: raise RuntimeError('observer cleanup: '+repr(errors))
    capture_backend_log(log, OUTPUT, offset)
    from run_display_ls_client import compare_executed_environment
    summary=json.loads((OUTPUT/'passive-mainlog/summary.json').read_text())
    request=json.loads((OUTPUT/'mainlog-request.json').read_text())
    target='/Volumes/SystemRoot'+str(OUTPUT/'ls-client-logged-sim')
    rows=[compare_executed_environment(request,row) for row in summary['known'].values()
          if bytes.fromhex(row['argv_hex']).split(b'\0')[0].decode()==target]
    (OUTPUT/'executed-environment.json').write_text(json.dumps(rows,indent=2)+'\n')



def recover_observer_orphans():
    """Recover only display after a debugger namespace helper escaped its parent."""
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    record('before-orphan-recovery',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json'])
    record('accepted-stop-for-recovery',D+['touch',OUTPUT/'accepted-restored/stop'])
    for _ in range(600):
        if (OUTPUT/'accepted-restored/final.json').exists():break
        time.sleep(.1)
    assert json.loads((OUTPUT/'accepted-restored/final.json').read_text())['echild']
    record('restart-owned-display',['docker','restart','xsim-display'],90)
    record('remount-original-readonly',['docker','exec','--user','root','-d','xsim-display','env','LD_LIBRARY_PATH='+str(BASE/'display-root-runtime-environment-v5/fuse-lib'),BASE/'apfs-fuse/build/apfs-fuse','-o','ro,allow_other','/runtime-image.dmg','/ios-mount-root'])
    record('accepted-stale-init-after-restart',D+['python3','-c',"from pathlib import Path;import sys;p=Path(sys.argv[1]);p.rename(sys.argv[2]) if p.exists() else None",BASE/'display-ofd-r7-prefix/.init.pid',OUTPUT/'accepted-stale-init-after-restart'])
    record('start-recovered-accepted',['docker','exec','--privileged','--user','root','-d','xsim-display','python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'serve',OUTPUT,'accepted-recovered',BASE/'display-ofd-r7-prefix'])
    for _ in range(550):
        if (OUTPUT/'accepted-recovered/startup-completed').exists():break
        time.sleep(.1)
    record('recovered-input-auth',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'--output',OUTPUT,'input-auth'])
    record('recovered-census',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json'])


def environment_prepare(previous=None):
    import shutil
    old=Path(previous) if previous else BASE/'display-client-environment-20261028-r1'
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    a=json.loads(record('accepted-entry',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json']))
    accepted = 'accepted-recovered' if (old/'accepted-recovered/supervisor.json').exists() else 'accepted-restored'
    owner=json.loads((old/accepted/'supervisor.json').read_text())
    fresh=json.loads(record('accepted-owner',D+['python3','-c',"import sys,json;sys.path.insert(0,'"+str(SOURCE_ROOT/'tools')+"');from run_display_owned_server import identity;print(json.dumps(identity(int(sys.argv[1]))))",str(owner['pid'])]))
    assert (fresh['pid'],fresh['birth'],fresh['argv_hex'])==(owner['pid'],owner['birth'],owner['argv_hex'])
    assert len(a['server'])==1 and a['server'][0]['ppid']==owner['pid'] and not a['originals'] and not a['zombies']
    for name in ['bridge-identity.json','original-images.json']:
        shutil.copy2(old/name,OUTPUT/name)
    (OUTPUT/'power.sock').symlink_to(old/'power.sock')
    record('accepted-stop',D+['touch',old/accepted/'stop'])
    for _ in range(600):
        if (old/accepted/'final.json').exists():break
        time.sleep(.1)
    assert json.loads((old/accepted/'final.json').read_text())['echild']
    host_prepare(reuse=True)
    host_build_clients()
    record('input-auth',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'--output',OUTPUT,'input-auth'])


def host_container_round():
    """Reuse the owned prefix and reverse scoped transactions even on capture failure."""
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    configuration=BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration'
    previous=Path(os.environ.get('XSIM_DISPLAY_PREVIOUS',str(BASE/'display-manager-selector-20261028-r1')))
    if (OUTPUT/'accepted-stop.json').exists():
        import shutil
        assert json.loads((previous/'accepted-restored/final.json').read_text())['echild']
        a=json.loads(record('resume-accepted-audit',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json']))
        assert not a['server'] and not a['originals'] and not a['zombies']
        for name in ('bridge-identity.json','original-images.json'):shutil.copy2(previous/name,OUTPUT/name)
        (OUTPUT/'power.sock').symlink_to(previous/'power.sock')
        host_prepare(reuse=True);host_build_clients()
        record('input-auth',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'--output',OUTPUT,'input-auth'])
    else:
        environment_prepare(previous)
    staged=[]
    def transaction(name, restore=False):
        if name == 'child':
            return D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_ls_client.py'),'unstage' if restore else 'stage',OUTPUT]
        function='memory_warning_transaction' if name == 'memory' else 'notifyd_selector_transaction'
        source=BASE/'display-liblaunch-spawn-contract-20261027-r1/device/data' if name == 'memory' else configuration
        code="import sys;sys.path.insert(0,'"+str(SOURCE_ROOT/'tools')+"');from run_display_ls_client import "+function+";"+function+"(sys.argv[1],sys.argv[2],restore="+repr(restore)+( ",service="+repr(name) if name in ('notifyd','lsd','containermanagerd.system') else '')+")"
        return D+['python3','-B','-c',code,source,OUTPUT]
    try:
        for name in ('child','memory','notifyd','lsd','containermanagerd.system'):
            record('stage-'+name,transaction(name));staged.append(name)
        host_measure(registration=True,notifyd=True,send=not bool(os.environ.get("XSIM_DISPLAY_IDENTITY_BACKEND")),copyout=True,startup=True,container=True)
    finally:
        restoration_errors=[]
        try:
            for name in reversed(staged):
                try: record('unstage-'+name,transaction(name,True))
                except BaseException as error: restoration_errors.append(dict(transaction=name,error=repr(error)))
        finally:
            host_restore()
        if restoration_errors: raise RuntimeError(restoration_errors)


def exit78_prepare():
    import shutil
    old=BASE/'display-ls-client-init-scope-20261028-r1'
    D=['docker','exec','--workdir',str(SOURCE_ROOT),'--env','PYTHONPATH='+str(SOURCE_ROOT),'--user','root','xsim-display']
    a=json.loads(record('accepted-entry',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json']))
    owner=json.loads((old/'accepted-restored/supervisor.json').read_text())
    assert len(a['server'])==1 and a['server'][0]['ppid']==owner['pid'] and not a['originals']
    record('accepted-stop',D+['touch',old/'accepted-restored/stop'])
    for _ in range(600):
        if (old/'accepted-restored/final.json').exists():break
        time.sleep(.1)
    assert json.loads((old/'accepted-restored/final.json').read_text())['echild']
    for name in ['bridge-identity.json','original-images.json','ls-client-logged-sim']:
        shutil.copy2(old/name,OUTPUT/name)
    (OUTPUT/'power.sock').symlink_to(old/'power.sock')
    host_prepare(reuse=True)
    record('input-auth',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'--output',OUTPUT,'input-auth'])

def recover_failed_start():
    """Preserve a supervisor that exited before spawning any candidate child."""
    failed = OUTPUT/'candidate'
    receipt = json.loads((failed/'ownership/ownership.json').read_text())
    assert not receipt['known'] and not receipt['waits']
    D=['docker','exec','--user','root','xsim-display']
    code="import sys;from pathlib import Path;p=Path('/proc')/sys.argv[1];assert not p.exists()"
    record('failed-supervisor-absent',D+['python3','-c',code,str(receipt['owner']['pid'])])
    census=json.loads(record('failed-start-census',D+['python3','-B',str(SOURCE_ROOT/'tools/run_display_owned_server.py'),'audit',BASE/'display-lsd-r10/provider/snapshot.json']))
    assert not census['server'] and not census['originals'] and not census['zombies']
    failed.rename(OUTPUT/'candidate-start-refused')
    host_restore()

if __name__ == '__main__':
    if '--output' in sys.argv:
        at = sys.argv.index('--output'); OUTPUT = Path(sys.argv[at+1]); del sys.argv[at:at+2]
    if sys.argv[1] == 'recover-failed-start': recover_failed_start()
    elif sys.argv[1] == 'container-round': host_container_round()
    elif sys.argv[1] == 'startup-prepare': environment_prepare(BASE/'display-handshake-copyout-20261028-r1/attempt2')
    elif sys.argv[1] == 'startup-measure': host_measure(registration=True, notifyd=True, send=True, copyout=True, startup=True)
    elif sys.argv[1] == 'copyout-prepare': environment_prepare(BASE/'display-notifyd-reply-20261028-r1')
    elif sys.argv[1] == 'copyout-measure': host_measure(registration=True, notifyd=True, send=True, copyout=True)
    elif sys.argv[1] == 'notifyd-reply-prepare': environment_prepare(BASE/'display-handshake-receive-20261028-r1')
    elif sys.argv[1] == 'notifyd-reply-measure': host_measure(registration=True, notifyd=True, send=True)
    elif sys.argv[1] == 'handshake-prepare': environment_prepare(BASE/'display-registration-send-20261028-r1')
    elif sys.argv[1] == 'handshake-measure': host_measure(registration=True, send=True, handshake=True)
    elif sys.argv[1] == 'send-prepare': environment_prepare(BASE/'display-registration-next-request-20261028-r1')
    elif sys.argv[1] == 'send-measure': host_measure(registration=True, send=True)
    elif sys.argv[1] == 'next-request-prepare': environment_prepare(BASE/'display-notifyd-checkin-20261028-r1')
    elif sys.argv[1] == 'notifyd-prepare': environment_prepare(BASE/'display-registration-request-20261028-r1')
    elif sys.argv[1] == 'notifyd-measure': host_measure(sequential=True, notifyd=True)
    elif sys.argv[1] == 'registration-prepare': environment_prepare(BASE/'display-memory-warning-staging-20261028-r1')
    elif sys.argv[1] == 'registration-measure': host_measure(sequential=True, registration=True)
    elif sys.argv[1] == 'memory-prepare': environment_prepare(BASE/'display-client-sigill-20261028-r1')
    elif sys.argv[1] == 'memory-measure': host_measure(sequential=True, memory=True)
    elif sys.argv[1] == 'fault-prepare': environment_prepare(BASE/'display-child-selector-live-20261028-r1')
    elif sys.argv[1] == 'fault-measure': host_measure(sequential=True, fault=True)
    elif sys.argv[1] == 'child-prepare': environment_prepare(BASE/'display-client-environment-20261028-r2')
    elif sys.argv[1] == 'child-measure': host_measure(sequential=True)
    elif sys.argv[1] == 'environment-prepare': environment_prepare()
    elif sys.argv[1] == 'environment-measure': host_measure(observe=True,environment=True)
    elif sys.argv[1] == 'exit78-prepare': exit78_prepare()
    elif sys.argv[1] == 'bridge-auth': bridge_auth()
    elif sys.argv[1] == 'stop-controller': stop_controller()
    elif sys.argv[1] == 'input-auth': input_auth()
    elif sys.argv[1] == 'command': owned_command(sys.argv[2],sys.argv[3],sys.argv[4:])
    elif sys.argv[1] == 'path-control': host_path_control()
    elif sys.argv[1] == 'prepare': host_prepare()
    elif sys.argv[1] == 'witness': host_witness()
    elif sys.argv[1] == 'measure': host_measure()
    elif sys.argv[1] == 'observe': host_measure(observe=True)
    elif sys.argv[1] == 'restore': host_restore()
    elif sys.argv[1] == 'recover-observer-orphans': recover_observer_orphans()
    elif sys.argv[1] == '--relay':
        program, arguments = sys.argv[2], json.loads(sys.argv[3])
        try: os.execvpe(program, arguments, os.environ)
        except OSError as error:
            os.write(2, ('owned exec failed: %r\n' % error).encode()); os._exit(127)
    elif sys.argv[1] == 'audit': audit(sys.argv[2])
    elif sys.argv[1] == 'serve': serve(*sys.argv[2:])
