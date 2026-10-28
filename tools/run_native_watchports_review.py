#!/usr/bin/env python3
"""Replay the retained authored five-watch fixture on aux without installing providers."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = Path('/mnt/DATA/xsim-linux-cache')
OUT = DATA / 'native-watchports-stale-20261028-r1'
if '--attempt-2' in sys.argv:
    OUT = OUT / 'attempt-2'
OLD = DATA / 'native-getattrlist-common-20261026-r1/revision-2'
PREFIX = DATA / 'gc2p'
RT = DATA / 'native-credentials-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
PROBE = DATA / 'bootstrap-watchports-public-probe-v1f/watchports_probe_sim'
PYTHON = DATA / 'python/cpython-3.12.13-linux-x86_64-gnu/bin/python3'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(name, value):
    (OUT / (name + '.json')).write_text(json.dumps(value, indent=2) + '\n')


def run(name, command, timeout=120):
    started = time.monotonic()
    with (OUT / (name + '.stdout')).open('wb') as stdout, (OUT / (name + '.stderr')).open('wb') as stderr:
        try:
            result = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
    receipt = dict(command=[str(x) for x in command], exit_code=code,
                   elapsed_seconds=time.monotonic() - started,
                   stdout_sha256=sha(OUT / (name + '.stdout')),
                   stderr_sha256=sha(OUT / (name + '.stderr')))
    save(name, receipt)
    return code


def fixture_command(overlay):
    env = ['DYLD_ROOT_PATH=' + overlay, 'IPHONE_SIMULATOR_ROOT=' + overlay,
           'SIMULATOR_ROOT=' + overlay]
    home = '/Volumes/SystemRoot' + str(DATA / 'native-aux-data')
    env += [key + '=' + home for key in ['HOME', 'CFFIXED_USER_HOME',
            'SIMULATOR_SHARED_RESOURCES_DIRECTORY', 'IPHONE_SHARED_RESOURCES_DIRECTORY']]
    env.append('TMPDIR=' + home + '/tmp/')
    return ['env', 'DPREFIX=' + str(PREFIX), 'DSERVER_LOG_LEVEL=debug',
            'timeout', '--kill-after=5', '180', 'darling', 'shell', 'env',
            *env, '/Volumes/SystemRoot' + str(PROBE), 'exec']


def classify(stdout):
    if 'actual_public_spawn mode=exec result=1 ' in stdout:
        return 'reproduced-result1-branch-unmeasured'
    if 'actual_public_spawn mode=exec result=0 ' in stdout and 'mode=exec parent_Task4_unchanged=1 parent_watches=0 parent_transactions=0' in stdout:
        return 'current-fixture-passed-historical-cause-unverified'
    return 'exact-operation-unverified'


def inner():
    from tools.run_native_platform_trace import retained, processes
    save('owner-before', retained())
    assert sha(OLD / 'provider/snapshot.json') == '252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8'
    assert sha(PROBE) == '742e1faaaaee1a6f8f76028d90daa13464fd7df68af551c162750dda71d921ef'
    mount = DATA / 'native-credentials-runtime-mount'
    fuse = None
    stopped = threading.Event()
    samples = []
    hashes = {}
    def sample():
        while not stopped.is_set():
            rows = processes()
            for row in rows:
                if row['comm'] not in ('mldr', 'darlingserver'):
                    continue
                try:
                    maps = Path('/proc', str(row['pid']), 'maps').read_text()
                    row['maps'] = maps
                    for line in maps.splitlines():
                        fields = line.split(None, 5)
                        if len(fields) == 6 and fields[5].startswith('/') and fields[5] not in hashes:
                            path = Path(fields[5])
                            if path.is_file():
                                hashes[str(path)] = sha(path)
                    samples.append(dict(monotonic_ns=time.monotonic_ns(), **row))
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    pass
            stopped.wait(.05)
    thread = threading.Thread(target=sample)
    log = PREFIX / 'private/var/log/dserver.log'
    offset = log.stat().st_size if log.exists() else 0
    try:
        if not RT.exists():
            fuse = subprocess.Popen([str(DATA / 'apfs-fuse/build/apfs-fuse'), '-o', 'ro,allow_other',
                                     str(DATA / 'runtime26-original-readonly.dmg'), str(mount)],
                                    stdout=(OUT / 'fuse.stdout').open('wb'), stderr=(OUT / 'fuse.stderr').open('wb'))
            for _ in range(200):
                if RT.exists():
                    break
                time.sleep(.05)
        assert RT.exists(), 'read-only runtime unavailable'
        assert any(' ' + str(mount) + ' ' in line and 'ro' in line.split()[5].split(',')
                   for line in Path('/proc/self/mountinfo').read_text().splitlines())
        libc = RT / 'usr/lib/system/libsystem_c.dylib'
        assert sha(libc) == 'a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928'
        save('image-pins', dict(authored_fixture_sha256=sha(PROBE), original_libc_sha256=sha(libc),
                               original_dmg_sha256=sha(DATA / 'runtime26-original-readonly.dmg'),
                               provider_snapshot_sha256=sha(OLD / 'provider/snapshot.json')))
        thread.start()
        code = run('replay', fixture_command('/Volumes/SystemRoot' + str(OLD / 'overlay')), 200)
        save('result', dict(exit_code=code, classification=classify((OUT / 'replay.stdout').read_text()),
                            scope='authored historical fixture using original Apple libraries; no original executable clearance'))
    finally:
        run('shutdown', ['env', 'DPREFIX=' + str(PREFIX), 'timeout', '--kill-after=3', '40', 'darling', 'shutdown'], 50)
        stopped.set()
        if thread.ident:
            thread.join()
        save('passive-lifetimes', samples)
        save('mapped-image-hashes', hashes)
        if log.exists():
            with log.open('rb') as stream:
                stream.seek(offset)
                (OUT / 'current-dserver.log').write_bytes(stream.read())
        if fuse and RT.exists():
            run('unmount', ['fusermount', '-u', str(mount)])
            fuse.wait(timeout=10)
        save('owner-after', retained())


def main():
    if '--inside' in sys.argv:
        if '--verify-only' in sys.argv:
            from tools.run_native_platform_trace import retained
            save('final-retained-owner', retained())
        else:
            inner()
        return
    if '--verify-only' in sys.argv:
        assert OUT.is_dir()
        assert run('verify-start', ['docker', 'start', 'xsim-native-aux']) == 0
        try:
            assert run('verify-controller', ['docker', 'exec', '--user', 'root', 'xsim-native-aux', str(PYTHON),
                '-B', '/workspace/tools/run_native_watchports_review.py', '--inside', '--verify-only',
                *(['--attempt-2'] if '--attempt-2' in sys.argv else [])]) == 0
        finally:
            run('verify-stop', ['docker', 'stop', '--time', '10', 'xsim-native-aux'], 30)
            save('final-container', json.loads(subprocess.check_output(['docker', 'inspect', 'xsim-native-aux'], text=True)))
        return
    OUT.mkdir(exist_ok=False)
    inspection = subprocess.check_output(['docker', 'inspect', 'xsim-native-aux'], text=True)
    save('container-before', json.loads(inspection))
    assert json.loads(inspection)[0]['State']['Status'] == 'exited'
    try:
        assert run('start', ['docker', 'start', 'xsim-native-aux']) == 0
        assert run('controller', ['docker', 'exec', '--user', 'root', 'xsim-native-aux', str(PYTHON),
                                  '-B', '/workspace/tools/run_native_watchports_review.py', '--inside',
                                  *(['--attempt-2'] if '--attempt-2' in sys.argv else [])], 450) == 0
    finally:
        run('stop', ['docker', 'stop', '--time', '10', 'xsim-native-aux'], 30)
        save('container-after', json.loads(subprocess.check_output(['docker', 'inspect', 'xsim-native-aux'], text=True)))


if __name__ == '__main__':
    main()
