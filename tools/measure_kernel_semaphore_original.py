"""Replay frozen display R7 on the kernel owner; never modify a display prefix."""
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

from tools import measure_display_render_present as render
from tools import measure_display_mapdb as run
from tools import run_display_owned_server as owner
from tools import run_display_host_services as services

BASE = Path('/mnt/DATA/xsim-linux-cache')
OUT = BASE / 'kernel-semaphore-original-20261105-r1'
PREFIX = BASE / 'ksorp1'
PRIOR = BASE / 'display-render-present-20261103-r7'
DIAGNOSTIC = BASE / 'native-semaphore-wait-result-v90/server-diagnostic/build/server/darlingserver'
DIAGNOSTIC_SHA = '0585cf9fea7ba2fd33c0632392356c8d9ce6cc891d4b6beed8f4c3dd17dfe0fc'


def route(argv):
    """Rewrite only Docker's owner token, preserving guest arguments.

    The owner token also reaches the parser as 'xsim-display:' + path in
    docker cp destinations (measure_display_mapdb.execute installs and
    restores providers that way); left unchanged, Docker would address the
    display owner's container, which this kernel run must never touch."""
    argv = list(map(str, argv))
    if argv and argv[0] == 'docker':
        argv = ['xsim-native:' + x.split(':', 1)[1] if x.startswith('xsim-display:')
                else 'xsim-native' if x == 'xsim-display' else x for x in argv]
    return argv


def configure():
    render.ROOT = run.ROOT = OUT
    render.PREFIX = run.PREFIX = PREFIX
    run.V85_MODE = run.V86_MODE = run.ENUMERATION_MODE = True
    run.DATAMIGRATION_MODE = run.MIGRATION_COMPLETE_MODE = True
    run.SERVICE_LABELS = ('com.apple.notifyd', 'com.apple.cfprefsd.xpc.daemon',
        'com.apple.cfprefsd.xpc.daemon.system', 'com.apple.containermanagerd.system',
        'com.apple.containermanagerd', 'com.apple.lsd', 'com.apple.diagnosticd',
        'com.apple.mobile.installd')
    run.D = ['docker', 'exec', '--user', 'root', 'xsim-native']
    owner.OUTPUT = OUT


def prepare():
    configure()
    OUT.mkdir(exist_ok=False)
    # The original provider snapshot is verified before any copy or install.
    source = BASE / 'display-datamigration-checkin-20261103-r5/provider'
    run.verify(source, '96b6d43cf0fb1f64e1c86a95ef9a2ed7ffba89b2f6739d41c5eb29700f68ca44')
    assert run.sha(DIAGNOSTIC) == DIAGNOSTIC_SHA
    snapshot = OUT / 'provider'
    shutil.copytree(source, snapshot)
    snapshot.chmod(0o755)
    (snapshot / 'darlingserver').chmod(0o644)
    shutil.copyfile(DIAGNOSTIC, snapshot / 'darlingserver')
    manifest = json.loads((snapshot / 'snapshot.json').read_text())
    manifest['files']['darlingserver'] = DIAGNOSTIC_SHA
    (snapshot / 'snapshot.json').chmod(0o644)
    run.save(snapshot / 'snapshot.json', manifest)
    for p in snapshot.iterdir(): p.chmod(0o555 if p.name == 'darlingserver' else 0o444)
    snapshot.chmod(0o555)
    run.verify(snapshot, run.sha(snapshot / 'snapshot.json'))
    # All writes use this owner's container. Copy stopped data, never share a live prefix.
    cmd = run.D + ['cp', '-a', '--reflink=auto']
    run.command('copy-prefix', cmd + [BASE / 'nps89p', PREFIX])
    run.command('copy-overlay', cmd + [str((PRIOR / 'overlay').resolve()) + '/.', OUT / 'overlay'])
    run.command('copy-device', cmd + [str((PRIOR / 'device').resolve()) + '/.', OUT / 'device'])
    run.command('copy-ui-device', cmd + [str((PRIOR / 'ui-device').resolve()) + '/.', OUT / 'ui-device'])
    for name in ('configuration', 'ui-configuration'):
        shutil.copytree(PRIOR / name, OUT / name)
        for p in (OUT / name).rglob('*'):
            if p.is_file() and not p.is_symlink():
                p.chmod(0o644)
                import plistlib
                replacements = [(PRIOR, OUT), (BASE / 'display-datamigration-v87-prefix', PREFIX)]
                if p.suffix == '.plist':
                    p.write_bytes(plistlib.dumps(run.relocate(plistlib.loads(p.read_bytes()), replacements), sort_keys=False))
                elif p.suffix == '.json':
                    run.save(p, run.relocate(json.loads(p.read_text()), replacements))
        m = json.loads((OUT / name / 'manifest.json').read_text())
        m['generated_files'] = {n: run.sha(OUT / name / n) for n in m['generated_files']}
        run.save(OUT / name / 'manifest.json', m)
    for name in ('logs', 'ui-logs'): (OUT / name).mkdir(exist_ok=True)
    # Frozen authored adapters replace copied adapter files, never Apple symlinks.
    report = json.loads((PRIOR / 'installed-report.json').read_text())
    report.update(container='xsim-native', prefix=str(PREFIX), overlay=str(OUT / 'overlay'))
    for name, row in report['files'].items():
        row['snapshot'] = str(snapshot / name)
        row['sha256'] = manifest['files'][name]
        if 'installed_path' in row and row['installed_path'].startswith(str(BASE)):
            suffix = row['installed_path'].split('/overlay/', 1)[1]
            row['installed_path'] = str(OUT / 'overlay' / suffix)
            run.command('adapter-' + name, run.D + ['cp', '--remove-destination', snapshot / name, row['installed_path']])
    run.save(OUT / 'installed-report.json', report)
    run.save(OUT / 'receiving.json', {'provider_sha256': run.sha(snapshot / 'snapshot.json')})
    rollback = OUT / 'rollback'
    rollback.mkdir()
    baseline = json.loads(json.dumps(report))
    for name, row in baseline['files'].items():
        if 'installed_path' not in row: continue
        run.command('backup-' + name, ['docker', 'cp', 'xsim-native:' + row['installed_path'], rollback / name])
        row.update(snapshot=str(rollback / name), sha256=run.sha(rollback / name))
    run.save(OUT / 'baseline.json', baseline)
    run.command('cold-prefix-markers', run.D + ['rm', '-f', PREFIX / '.init.pid', PREFIX / '.darlingserver.sock'])
    run.validate_composition()


def install_mode(entry_files, installed_path):
    """The container's original provider mode, from the entry audit receipt.

    prepare freezes every snapshot file read-only (rule 2), so install would
    land host-launchd and mldr unexecutable; the probe then dies with
    'Failed to exec launchd: Permission denied' before any guest process."""
    row = (entry_files or {}).get(installed_path) or {}
    return row.get('mode')


def hooks():
    configure()
    original_command = run.command
    original_record = owner.record
    baseline = json.loads((OUT / 'baseline.json').read_text())
    def command(label, argv, timeout=120, check=True):
        argv = route(argv)
        if label in ('entry', 'closing-audit'):
            argv[-1] = str(OUT / 'baseline.json')
        if label.startswith('restore-'):
            name = label[len('restore-'):]
            if name in baseline['files'] and 'installed_path' in baseline['files'][name]:
                row = baseline['files'][name]
                argv = ['docker', 'cp', row['snapshot'], 'xsim-native:' + row['installed_path']]
        if 'darling' in argv:
            original_command(label + '-disk-floor', ['python3', run.REPO / 'tools/disk_floor.py'])
        result = original_command(label, argv, timeout, check)
        if label.startswith('install-'):
            name = label[len('install-'):]
            row = baseline['files'].get(name)
            if row is not None and 'installed_path' in row:
                try:
                    entry_files = json.loads((OUT / 'entry.stdout').read_text()).get('files', {})
                except (OSError, ValueError):
                    entry_files = {}
                mode = install_mode(entry_files, row['installed_path'])
                if mode is not None:
                    original_command(label + '-exec-mode',
                        run.D + ['chmod', format(mode, 'o'), row['installed_path']])
        return result
    def record(label, argv, timeout=90):
        argv = route(argv)
        if 'darling' in argv:
            original_command(label + '-disk-floor', ['python3', run.REPO / 'tools/disk_floor.py'])
        return original_record(label, argv, timeout)
    run.command = command
    owner.record = record
    old_init = services.Services.__init__
    def init(self, *args, **kwargs):
        old_init(self, *args, **kwargs)
        self.d = route(self.d)
    services.Services.__init__ = init


def observe():
    configure()
    # The child runs as `python3 -m tools.<mod>` inside the container (cwd on
    # sys.path, not tools/); run_display_ls_client imports its sibling
    # run_display_owned_server by bare name, which only resolves when tools/
    # itself is importable. Script-path launches (display r7) got this for
    # free from sys.path[0]; restore it here without touching shared tools.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    stopped = threading.Event()
    watcher = threading.Thread(target=render.monitor, args=(stopped, OUT), daemon=True)
    watcher.start()
    try:
        run.observe(configuration_factory=render.configuration, role_pairs=[
            ('springboard', 'System/Library/CoreServices/SpringBoard.app/SpringBoard'),
            ('backboardd', 'usr/libexec/backboardd')], add_mapped_images=False)
    finally:
        stopped.set()
        watcher.join(timeout=30)
        render.finish_observation(OUT)


def main():
    if sys.argv[1] == 'prepare': prepare()
    elif sys.argv[1] == 'observe': observe()
    elif sys.argv[1] == 'execute':
        hooks()
        run.execute(observer_command=['python3', '-m', 'tools.measure_kernel_semaphore_original', 'observe'])
    else: raise ValueError('unknown action')

if __name__ == '__main__': main()
