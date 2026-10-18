"""Attach the system-logger reader observer to an original simulator process.

The observer answers, from measured original state only, why no process
drains the simulator system-logger socket:

* original launchd_sim (sbin/launchd_sim) binds
  ``<launchd_name>/syslogsock`` (AF_UNIX, SOCK_DGRAM), calls setenv with
  ``IOS_SIMULATOR_SYSLOG_SOCKET`` and stores the descriptor in its global;
* original logd (usr/libexec/logd) receives that descriptor through
  launch_activate_socket("BSDSystemLogger"), applies SO_RCVBUF, switches the
  descriptor to O_NONBLOCK and arms a DISPATCH_SOURCE_TYPE_READ source whose
  event handler reads the datagrams.

Both targets' sites and globals are read-only: breakpoints record register
state, no inferior call is made and no memory is written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import Recorder, container_python

# Original x86_64 slice sites, from the read-only disassembly of the staged
# images. Virtual addresses are relative to __TEXT at 0x100000000.
LOGD_SITES = {
    'activate_call': [['vm', 0x10000c316], ['str-rdi']],
    'activate_return': [['vm', 0x10000c31b]],
    'activate_fail': [['vm', 0x10000c33a]],
    'empty_fail': [['vm', 0x10000c382]],
    'fd_load': [['vm', 0x10000c3d4], ['deref-int-rdi']],
    'invalid_fd': [['vm', 0x10000c4e3]],
    'setsockopt_return': [['vm', 0x10000c40a]],
    'fcntl_return': [['vm', 0x10000c426]],
    'source_create': [['vm', 0x10000c450]],
    'source_resume': [['vm', 0x10000c4d2]],
    'handler_entry': [['vm', 0x10000c5cf]],
}
# Original libxpc (usr/lib/system/libxpc.dylib, x86_64 slice at fat offset
# 16384, __TEXT vmaddr 0) fileport sites from the read-only disassembly:
# __xpc_fileport_makeport returns from its _fileport_makeport stub at 0x21143
# (raw syscall result in eax); _xpc_fd_create tests the translated error at
# 0x18930 with the new port name at -0xc(%rbp); _xpc_fd_dup tail-calls
# __xpc_fileport_makefd at 0x2115e with the received port name in edi.
LIBXPC = '/RuntimeRoot/usr/lib/system/libxpc.dylib'
LIBXPC_SHA256 = 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'
LOGD_SITES['xpc_fileport_makefd_entry'] = [['image', LIBXPC, 0x2115e, 0, 16384]]
LOGD_GLOBALS = {
    'setup_flag': [['vm', 0x10003bb5c, 'byte']],
    'source': [['vm', 0x10003bb80, 'qword']],
    'queue': [['vm', 0x10003bb90, 'qword']],
}
LAUNCHD_SITES = {
    'bind_call': [['vm', 0x100038271], ['sockaddr-rsi']],
    'bind_return': [['vm', 0x100038276]],
    'setenv_return': [['vm', 0x100038322]],
    'fd_store': [['vm', 0x100038378]],
    'claim_socket': [['vm', 0x100013ea4]],
    'already_claimed': [['vm', 0x10001437e]],
    'not_opened': [['vm', 0x10001440c]],
    'xpc_fileport_makeport_return': [['image', LIBXPC, 0x21143, 0, 16384]],
    'xpc_fd_create_result': [['image', LIBXPC, 0x18930, 0, 16384], ['deref-int-rbp-0xc']],
}
LAUNCHD_GLOBALS = {
    'system_logger_fd': [['vm', 0x10005ec00, 'int']],
    'system_logger_ready': [['vm', 0x10005f8b0, 'byte']],
}
TARGETS = {
    'logd': dict(original_path='/mnt/DATA/xsim-linux-cache/bootstrap-ui-replay-v44-r2-overlay/usr/libexec/logd',
                 original_sha256='42b4733840e9a397e4e3a78283d6adc08e60a0d7ab6b322547fc5045eaecddbb',
                 text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
                 map_suffix='/RuntimeRoot/usr/libexec/logd', sites=LOGD_SITES, globals=LOGD_GLOBALS),
    'launchd': dict(original_path='/mnt/DATA/xsim-linux-cache/bootstrap-ui-replay-v44-r2-overlay/sbin/launchd_sim',
                    original_sha256='8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3',
                    text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
                    map_suffix='/RuntimeRoot/sbin/launchd_sim', sites=LAUNCHD_SITES, globals=LAUNCHD_GLOBALS),
}

SCAN_TEMPLATE = r'''
import json,pathlib
suffix = %r
out=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  maps=(p/'maps').read_text()
  if not any(l.endswith(suffix) for l in maps.splitlines()):continue
  if not any(l.endswith('/usr/lib/system/libsystem_kernel.dylib') and 'r-xp' in l for l in maps.splitlines()):continue
  s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split()
  status=(p/'status').read_text()
  if next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))!='0':continue
  out.append(dict(pid=int(p.name),starttime=f[19],state=f[0],maps=maps,status=status))
 except OSError:pass
print(json.dumps(out))
'''


def render_script(path, sites, globals_table, target):
    template = Path(__file__).with_name('bootstrap_logger_observer.gdb.in').read_bytes()
    tokens = {'SITES_JSON': sites, 'GLOBALS_JSON': globals_table, 'TARGET_JSON': target}
    text = template.decode()
    for token, value in tokens.items():
        assert "r'''" + token + "'''" in text, token
        # Embed the JSON document as a Python string literal so json.loads()
        # in the script parses it.
        text = text.replace("r'''" + token + "'''", repr(json.dumps(value)))
    Path(path).write_text(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--target', choices=sorted(TARGETS), required=True)
    parser.add_argument('--bound-seconds', type=int, default=220)
    args = parser.parse_args()
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT / '.cache/evidence' and not evidence.exists()
    storage = BASE / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage, target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    target = TARGETS[args.target]
    report = dict(runtime_apple_files_modified=False, breakpoints_used=True, target_name=args.target,
                  provider_snapshot_sha256=hashlib.sha256((args.provider_snapshot / 'snapshot.json').read_bytes()).hexdigest(),
                  original_sha256=target['original_sha256'], sites=target['sites'], globals_table=target['globals'])
    try:
        scan = SCAN_TEMPLATE % target['map_suffix']
        found = None
        while time.monotonic() - started < 150:
            rows = container_python(recorder, 'find-original-' + args.target, scan)
            if rows:
                found = rows[0]
                break
            time.sleep(.25)
        assert found, 'No untraced original %s within 150 seconds' % args.target
        report['target'] = found
        script = evidence / 'observe.gdb'
        identity = dict(original_path=target['original_path'], original_sha256=target['original_sha256'],
                        text_vm=target['text_vm'], text_file_offset=target['text_file_offset'],
                        fat_offset=target['fat_offset'], map_suffix=target['map_suffix'],
                        image_sha256={LIBXPC: LIBXPC_SHA256})
        render_script(script, target['sites'], target['globals'], identity)
        guard = "python import pathlib; p=pathlib.Path('/proc/%d/stat'); s=p.read_text(); assert s[s.rindex(')')+2:].split()[19] == %r" % (found['pid'], found['starttime'])
        result = recorder.run('original-' + args.target + '-logger-observer', [
            'docker', 'exec', '--user', 'root', 'xsim-bootstrap',
            'timeout', '--signal=INT', '--kill-after=10', str(args.bound_seconds),
            'gdb', '-q', '-nx', '-batch', '-iex', 'set non-stop off',
            '-p', str(found['pid']), '-ex', guard, '-x', str(script.resolve())], timeout=args.bound_seconds + 60)
        report['observer_exit_code'] = result['exit_code']
        records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in result['stdout'].splitlines()
                   if line.startswith('XSIM_LOGGER_RESULT ')]
        if records:
            report['observation'] = records[-1]
        else:
            report['observation'] = dict(outcome='incomplete', reason='missing-result')
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report.get('observation', {}).get('outcome') in ('fault-observed', 'stall-observed') else 1


if __name__ == '__main__':
    sys.exit(main())