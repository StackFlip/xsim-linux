"""Build a read-only status client; launch only into the owned live composition."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_installd_seeding as owner
from tools.observe_native_getcwd import record


def build():
    output = owner.ROOT/'status-client'; output.mkdir(exist_ok=True)
    source = owner.c.ROOT/'tools/bootstrap_seeding_status.c'
    obj, program = output/'status.o', output/'seeding_status_sim'
    record(output, 'compile', ['clang-19', '--target=x86_64-apple-ios26.5-simulator',
        '-ffreestanding', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
        '-fno-stack-protector', '-c', source, '-o', obj]).check_returncode()
    imports = record(output, 'imports', ['llvm-nm-19', '--undefined-only', '--just-symbol-name', obj])
    imports.check_returncode()
    stub = output/'system.tbd'
    stub.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
        'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
        '  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(imports.stdout.decode().split())+' ]\n...\n')
    record(output, 'link', ['ld64.lld', '-arch', 'x86_64', '-platform_version',
        'ios-simulator', '26.5', '26.5', stub, obj, '-o', program]).check_returncode()
    owner.c.save(output/'pins.json', dict(source_sha256=owner.c.sha(source), executable_sha256=owner.c.sha(program)))


def command(manifest, program):
    environment = json.loads((owner.PREPARED/'configuration/environment.json').read_text())
    return ['env', 'DPREFIX='+str(owner.PREFIX), 'timeout', '--kill-after=3', '120', 'darling', 'shell',
        'env', *[key+'='+value for key, value in sorted(environment.items())],
        '/Volumes/SystemRoot'+str(program), manifest['darwin_runtime_root']+
        '/System/Library/Frameworks/CoreServices.framework/CoreServices']


def execute(attempt):
    """Run inside bootstrap, authenticate the already-live server before querying."""
    out = owner.ROOT/attempt
    identity = json.loads((out/'candidate-owner.stdout').read_text())['server'][0]
    current = next(row for row in owner.c.census() if row['pid'] == identity['pid'])
    assert current['start'] == identity['start'] and current['argv'][1] == str(owner.PREFIX)
    assert owner.c.sha(Path('/proc', str(current['pid']), 'exe')) == json.loads(
        (owner.PREPARED/'candidate-state.json').read_text())['providers']['darlingserver']
    manifest = json.loads((owner.PREPARED/'configuration/manifest.json').read_text())
    program = owner.ROOT/'status-client/seeding_status_sim'
    pins = json.loads((program.parent/'pins.json').read_text())
    assert owner.c.sha(program) == pins['executable_sha256']
    record(out, 'disk-floor-status-query', ['python3', '/workspace/tools/disk_floor.py']).check_returncode()
    record(out, 'seeding-status-query', command(manifest, program), 130).check_returncode()


if __name__ == '__main__':
    if sys.argv[1:] == ['--build']: build()
    elif len(sys.argv) == 3 and sys.argv[1] == '--execute': execute(sys.argv[2])
    else: raise ValueError('select --build or --execute artifacts/runN')
