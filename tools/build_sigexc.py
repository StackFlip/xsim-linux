"""Compile only the reviewed signal handler, retaining the original client state."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess

from tools.run_simulator_bootstrap import verify_snapshot

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / '.cache/large/native-signal-redelivery-source-v2'
SNAPSHOT_SHA = '5a378447a97e4879e326b95a75eeccb705a31583d1d8bc2f0febcfbb6637afb1'
KERNEL_SHA = '7c4fb3bdf9093cca7e7e6d6533bf8f3595133b30480740fd29d47f199224f5c6'
DATA = ('sig_handlers', 'sig_masks', 'sig_flags')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def handler_source(source):
    """Keep the exact reviewed handler/helper bodies; reuse existing conversions."""
    includes = source[:source.index('// Support for Darwin debugging.')]
    debug = source[source.index('#define DEBUG_SIGEXC'):source.index('void sigexc_setup1')]
    body = source[source.index('/* BEGIN XSIM DEFAULT REDELIVERY'):
                  source.index('#define DUMPREG')]
    declarations = '''
extern void sig_restorer(void);
extern void state_to_kernel(struct linux_ucontext*, void*, void*);
extern void state_from_kernel(struct linux_ucontext*, const void*, const void*);
extern void xsim_sigexc_anchor(void) __asm__("___linux_syscall");
'''
    # typeof preserves the pinned declarations' exact element types and bounds.
    declarations += ''.join(
        f'#define {name} (*(__typeof__({name})*)((char*)&xsim_sigexc_anchor + XSIM_{name.upper()}_DELTA))\n'
        for name in DATA)
    return includes + declarations + debug + body


def build_objects(destination, original, image, compiler='clang-19'):
    if digest(SOURCE / 'snapshot.json') != SNAPSHOT_SHA:
        raise ValueError('signal source snapshot identity changed')
    manifest = verify_snapshot(SOURCE)
    if digest(original) != KERNEL_SHA:
        raise ValueError('signal helpers require the exact pinned client')
    patch = ROOT / 'native/patches/darling-sigexc-default-redelivery.patch'
    if digest(patch) != manifest['files']['repository/native/patches/darling-sigexc-default-redelivery.patch']:
        raise ValueError('signal patch differs from reviewed source')
    destination.mkdir(parents=True, exist_ok=False)
    commands = []

    def run(command):
        result = subprocess.run(command, capture_output=True, text=True)
        commands.append({'command': command, 'exit_code': result.returncode,
                         'stdout': result.stdout, 'stderr': result.stderr})
        (destination / 'commands.json').write_text(json.dumps(commands, indent=2) + '\n')
        result.check_returncode()
        return result.stdout

    for path in ('sigexc.original.c', 'source.json', 'dependencies.json'):
        shutil.copyfile(SOURCE / 'compiler-inputs' / path, destination / path)
    shutil.copyfile(patch, destination / patch.name)
    shutil.copyfile(destination / 'sigexc.original.c', destination / 'sigexc.c')
    run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(destination),
         '-i', str(destination / patch.name)])
    if digest(destination / 'sigexc.c') != manifest['files']['compiler-inputs/sigexc.c']:
        raise ValueError('applied signal patch differs from reviewed translation unit')
    shutil.copytree(SOURCE / 'compiler-inputs/generated', destination / 'generated')
    source = destination / 'handler.c'
    source.write_text(handler_source((destination / 'sigexc.c').read_text()))
    command = json.loads((SOURCE / 'evidence/compile.json').read_text())['command']
    old_root = str(SOURCE.parent / 'native-signal-redelivery-source-v2-work')
    flags = [arg.replace(old_root, str(destination)) for arg in command[1:command.index('-c')]]
    deltas = {name: image.symbols['_' + name] - image.symbols['___linux_syscall'] for name in DATA}
    flags += [f'-DXSIM_{name.upper()}_DELTA={value}LL' for name, value in deltas.items()]
    flags.append('-Dsigexc_handler=xsim_sigexc_handler')
    dependencies = {}

    def compile_handler(suffix, aliases):
        preprocessed = destination / ('handler-' + suffix + '.i')
        depfile = preprocessed.with_suffix('.d')
        run([compiler, *flags, *['-D' + name + '=' + value for name, value in aliases.items()],
             '-E', '-MD', '-MF', str(depfile), str(source), '-o', str(preprocessed)])
        for item in depfile.read_text().replace('\\\n', ' ').split(':', 1)[1].split():
            path = Path(item)
            dependencies[item] = digest(path)
        output = destination / ('handler-' + suffix + '.o')
        run([compiler, '--target=x86_64-apple-macos11.0', '-O2', '-fPIC',
             '-fno-stack-protector', '-Wno-error=int-conversion', '-x', 'cpp-output',
             '-c', str(preprocessed), '-o', str(output)])
        return output

    initial = compile_handler('initial', {})
    undefined = run(['llvm-nm-19', '--undefined-only', str(initial)])
    aliases, helpers = {}, {}
    for line in undefined.splitlines():
        symbol = line.split()[-1]
        if symbol == '___linux_syscall':
            continue
        if symbol not in image.symbols or symbol in ('_' + name for name in DATA):
            raise ValueError('unresolved or duplicate signal state: ' + symbol)
        alias = 'xsim_sigexc_original_' + symbol[1:]
        aliases[symbol[1:]] = alias
        helpers[alias] = image.symbols[symbol] - image.symbols['___linux_syscall']
    output = compile_handler('final', aliases)
    assembly = destination / 'helpers.S'
    assembly.write_text('.text\n' + ''.join(
        f'.globl _{name}\n.private_extern _{name}\n_{name}:\n'
        f' movq ___linux_syscall@GOTPCREL(%rip), %r11\n addq ${delta}, %r11\n jmp *%r11\n'
        for name, delta in sorted(helpers.items())))
    helper_object = assembly.with_suffix('.o')
    run([compiler, '--target=x86_64-apple-macos11.0', '-c', str(assembly), '-o', str(helper_object)])
    # Verify pinned header dependencies before accepting the object. Generated
    # headers and owned extracted source have separately frozen identities.
    pinned = json.loads((SOURCE / 'compiler-inputs/dependencies.json').read_text())
    for path, value in dependencies.items():
        if str(destination) in path:
            continue
        if pinned.get(path) != value:
            raise ValueError('signal compile input differs from reviewed dependency: ' + path)
    report = {'source_snapshot_sha256': SNAPSHOT_SHA, 'original_kernel_sha256': digest(original),
              'patch_sha256': digest(patch), 'extracted_handler_sha256': digest(source),
              'compiler': run([compiler, '--version']), 'helper_deltas': helpers,
              'original_data_deltas': deltas, 'dependency_sha256': dependencies,
              'objects': {path.name: digest(path) for path in (output, helper_object)},
              'scope': 'Only sigexc_handler replaced; original signal arrays/converters/restorer retained'}
    (destination / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    return [str(output), str(helper_object)]


# Measured installed auxiliary lineage, not the old v27 provider composition.
CURRENT_KERNEL_SHA = '87ed8754ce7402548c90cac6d1589232933b7642f1e8d4abbfe9ff138d37f2c2'
BOOTSTRAP_KERNEL_SHA = '98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69'


def verify_current_client(accepted):
    """Accept only the two separately qualified receiving-client contracts."""
    value = digest(accepted)
    if value not in (CURRENT_KERNEL_SHA, BOOTSTRAP_KERNEL_SHA):
        raise ValueError('current signal build requires an exact supported client')
    return value


def build_current_objects(destination, original, accepted, compiler='clang-19'):
    """Reuse the reviewed handler only after authenticating current bindings."""
    from xsim.macho import MachO
    verify_current_client(accepted)
    if digest(original) != KERNEL_SHA:
        raise ValueError('current signal build requires the pinned original client')
    current, pinned = MachO.open(accepted), MachO.open(original)
    # The assembly trampolines use this original raw-syscall anchor. Authenticate
    # its complete symbol body before compiling any current-relative deltas.
    anchor = '___linux_syscall'
    def body(image, symbol):
        address = image.symbols[symbol]
        end = min(value for value in image.symbols.values() if value > address)
        return image.data[image.file_offset(address):image.file_offset(end)]
    if body(current, '_sigexc_handler') != body(pinned, '_sigexc_handler'):
        raise ValueError('current signal handler differs from reviewed source lineage')
    if body(current, anchor) != body(pinned, anchor):
        raise ValueError('current raw syscall anchor differs from original bytes')
    objects = build_objects(destination, original, current, compiler)
    manifest = json.loads((destination / 'manifest.json').read_text())
    # Every helper/data delta compiled into the new handler must still refer to
    # the same symbol in the accepted client. No second signal registry exists.
    for alias, delta in manifest['helper_deltas'].items():
        symbol = '_' + alias.removeprefix('xsim_sigexc_original_')
        if current.symbols[symbol] - current.symbols['___linux_syscall'] != delta:
            raise ValueError('current helper binding differs: ' + symbol)
        if body(current, symbol) != body(pinned, symbol):
            raise ValueError('current helper body differs: ' + symbol)
    for name, delta in manifest['original_data_deltas'].items():
        if current.symbols['_' + name] - current.symbols['___linux_syscall'] != delta:
            raise ValueError('current signal data binding differs: ' + name)
    return objects
