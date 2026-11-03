"""Repair bootstrap app-directory composition and measure the original scanner."""
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_log_stream as previous
from tools import measure_bootstrap_springboard_mapdb as ui
from tools.observe_native_getcwd import record

c, prior = previous.c, previous.prior
ROOT = c.LARGE / 'bootstrap-applications-scan-20261103-r12'
SELF = '/workspace/tools/measure_bootstrap_applications_scan.py'
BEFORE = 'c03d565024556fa7a819bd743fe9a21e2688affc0f3a59adb1a535b9e6c807e9'
PROVIDER = ui.PROVIDER
ICL = dict(image='/System/Library/PrivateFrameworks/InstalledContentLibrary.framework/InstalledContentLibrary',
           sha256='333b174d277e13ccb80a563955359c14239e66ed7b62a913b147a4be046ba563', text_vm=0, fat_offset=16384)
SIGNED = ui.SIGNED
# Bind the qualified renderer before main redirects the shared controller.
# ui.render delegates through previous.render and would recurse after rebinding.
render = previous.render


def configuration(process, role='lsd'):
    if role != 'lsd':
        raise ValueError('only lsd is observed')
    cfg = dict(ICL, pid=process['pid'], start_ticks=process['start'], max_events=32,
               profile_seconds=300, sample_interval=5,
               images=dict(cs=ui.CS, kernel=dict(image='/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib',
                   sha256='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61', text_vm=0, fat_offset=0)),
               initial=['applications_open', 'containerized'], stages={})
    cfg['stages'] = dict(
        applications_open=dict(vm=0x474b, accept="string(rdi).endswith('/Applications')",
            capture=dict(path='string(rdi)', flags='rsi', caller='word(rsp)'), remember=True,
            static_add=['linux_open', 'applications_open_return']),
        linux_open=dict(vm=0x46590, image='kernel',
            accept="rdi in (2,257) and string(rdx if rdi==257 else rsi).endswith('/Applications')",
            capture=dict(number='rdi', path='string(rdx if rdi==257 else rsi)',
                arguments='[rsi,rdx,rcx,r8,r9,word(rsp+8)]'), remember=True,
            next_address='word(rsp)', add=['linux_open_return']),
        linux_open_return=dict(vm=0, capture=dict(result=SIGNED, request="saved['linux_open']")),
        applications_open_return=dict(vm=0x4750, capture=dict(result=SIGNED,
            request="saved['applications_open']")),
        containerized=dict(vm=0x3d181, capture=dict(options='rdx', caller='word(rsp)'),
            next_address='word(rsp)', add=['containerized_return']),
        containerized_return=dict(vm=0, capture=dict(success='rax & 255')))
    return cfg


def capture_configuration(process, role='lsd'):
    from tools.observe_bootstrap_bundle_node import configuration as mapped_configuration
    cfg = configuration(process, role)
    maps = Path('/proc', str(process['pid']), 'maps').read_text()
    cfg['images'].update(mapped_configuration(process, maps)['images'])
    return cfg


def stage():
    from tools.prepare_native_overlay import prepare_applications_directory
    from tools.prepare_simulator_bootstrap import regenerate_applications_scan
    config = prior.PREPARED / 'configuration'
    backup = ROOT / 'configuration-before'
    assert c.sha((backup if backup.exists() else config) / 'manifest.json') == BEFORE
    assert c.sha(prior.PREPARED / 'provider/snapshot.json') == PROVIDER
    if not backup.exists():
        shutil.copytree(config, backup)
        shutil.copy2(prior.PREPARED / 'run-spec.json', ROOT / 'run-spec-before.json')
    manifest = json.loads((backup / 'manifest.json').read_text())
    runtime = Path(manifest['runtime_root'])
    overlay = prior.PREPARED / 'overlay'
    intent = ROOT / 'applications-before.json'
    if not intent.exists():
        c.save(intent, dict(path=str(overlay / 'Applications'),
            link=os.readlink(overlay / 'Applications') if (overlay / 'Applications').is_symlink() else None))
    entries = prepare_applications_directory(runtime, overlay, runtime)
    if not (ROOT / 'regenerated').exists():
        regenerate_applications_scan(backup, ROOT / 'regenerated', entries)
    for source in (ROOT / 'regenerated').rglob('*'):
        if not source.is_file():
            continue
        target = config / source.relative_to(ROOT / 'regenerated')
        if target.exists() and c.sha(target) == c.sha(source):
            continue
        if target.exists():
            target.chmod(0o644)
        shutil.copyfile(source, target)
        target.chmod(0o444)
    spec = json.loads((prior.PREPARED / 'run-spec.json').read_text())
    root = manifest['darwin_runtime_root']
    for key in ('environment', 'helper_child_environment'):
        if isinstance(spec.get(key), dict):
            for name in ('SIMULATOR_ROOT', 'IPHONE_SIMULATOR_ROOT'):
                if name in spec[key]:
                    spec[key][name] = root
    spec['exact_command'] = [name.split('=', 1)[0] + '=' + root
        if name.startswith(('SIMULATOR_ROOT=', 'IPHONE_SIMULATOR_ROOT=')) else name
        for name in spec['exact_command']]
    spec.update(manifest_sha256=c.sha(config / 'manifest.json'),
                job_sha256=c.sha(config / 'jobs/com.apple.lsd.plist'))
    c.save(prior.PREPARED / 'run-spec.json', spec)
    c.save(ROOT / 'composition.json', dict(before=BEFORE, after=spec['manifest_sha256'],
        provider=PROVIDER, prefix=str(prior.PREFIX), old_applications_link=json.loads(intent.read_text())['link'],
        applications_entries=entries, application_directories=sum('/' not in n and
            e['kind'] == 'directory' for n, e in entries.items())))
    c.save(ROOT / 'composition-files.json', {str(p.relative_to(config)): c.sha(p)
        for p in config.rglob('*') if p.is_file()})


def capture(output):
    output = Path(output)
    stop = threading.Event()
    def watch_summary():
        cursor_path = output / 'original-log-cursors.json'
        while not stop.wait(.5):
            if not cursor_path.exists():
                continue
            rows = json.loads(cursor_path.read_text())
            for name, offset in rows.items():
                if not name.endswith('com.apple.lsd.stderr.log'):
                    continue
                path = Path(name)
                if not path.exists():
                    continue
                with path.open('rb') as stream:
                    stream.seek(offset)
                    text = stream.read().decode(errors='replace')
                if 'numApplications =' in text:
                    c.save(output / 'scanner-summary-seen.json', dict(unix_time=time.time(), path=str(path)))
                    c.save(output / 'observer-stop-request.json', dict(reason='original scanner analytics complete'))
                    return
    worker = threading.Thread(target=watch_summary)
    worker.start()
    try:
        return ORIGINAL_CAPTURE(output)
    finally:
        stop.set()
        worker.join()


def marker_lifetime(output, prepared, prefix):
    # Historical receipts identify the same retained prefix, never a new server.
    marker = Path(prefix) / '.init.pid'
    if marker.exists():
        pid = int(marker.read_text())
        paths = (c.LARGE / 'bootstrap-springboard-mapdb-20261102-r11/artifacts').glob('run*/candidate-owner.stdout')
        rows = [json.loads(p.read_text())['server'][0] for p in paths]
        rows = [r for r in rows if r['pid'] == pid and r['argv'][1] == prefix]
        if len(rows) == 1:
            return rows[0]
    old_root = ui.ROOT
    try:
        ui.ROOT = ROOT
        return ui.marker_lifetime(output, prepared, prefix)
    finally:
        ui.ROOT = old_root


ORIGINAL_CAPTURE = previous.capture


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(ROOT, sys.argv[i + 1], sys.argv[i + 2:], 10800).returncode
    if '--stage' in sys.argv:
        return stage()
    previous.ROOT = ROOT
    previous.SELF = SELF
    previous.capture = capture
    previous.configuration = capture_configuration
    previous.render = render
    previous.marker_lifetime = marker_lifetime
    original_run = c.run
    def routed(label, command, *args, **kwargs):
        if label in ('original-run', 'volume-observation') and args:
            args = (700, *args[1:])
        if label == 'original-run':
            command = list(command)
            command[command.index('--post-helper-seconds') + 1] = '450'
        return original_run(label, command, *args, **kwargs)
    c.run = routed
    return previous.main()


if __name__ == '__main__':
    sys.exit(main())
