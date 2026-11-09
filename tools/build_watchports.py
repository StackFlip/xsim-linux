"""Build the pinned raw spawn implementation and its appended RPC client.

All edits apply to generated owned source copies. The existing loader/kernel
remain immutable inputs; private helper addresses come from the checked Mach-O.
"""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SPAWN_SOURCE = ROOT / '.cache/large/spawnattr-helper/pinned-darling/darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/process/posix_spawn.c'
SPAWN_SHA = '9f9c3460a6b179e4213b9b5fceb0c07ba938092ed8d3fd05e7be9d3179866a58'


def build_objects(destination, image, server_source, compiler='clang-19'):
    destination.mkdir(parents=True, exist_ok=False)
    data = SPAWN_SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SPAWN_SHA:
        raise ValueError('Pinned raw spawn source changed')
    raw = destination/'posix_spawn.c'
    raw.write_bytes(data)
    patch = destination/'darling-spawn-watchports.patch'
    shutil.copyfile(ROOT/'native/patches/darling-spawn-watchports.patch', patch)
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(destination),
                    '-i', str(patch)], check=True, capture_output=True)
    shutil.copyfile(ROOT/'native/spawnattr.h', destination/'spawnattr.h')
    spawn = '#include \"spawnattr.h\"\n' + raw.read_text()
    spawn = spawn.replace('ret = LINUX_SYSCALL(__NR_socketpair, 1, 5 | 02000000, 0, gate);', 'ret = watch_token ? LINUX_SYSCALL(__NR_socketpair, 1, 5 | 02000000, 0, gate) : 0;')
    spawn = spawn.replace('  close_internal(gate[1]);\n  int admitted;', '  if (watch_token) {\n  close_internal(gate[1]);\n  int admitted;')
    spawn = spawn.replace('  if (ret) goto fail;\n\nno_fork:', '  if (ret) goto fail;\n  }\n\nno_fork:')
    spawn = spawn.replace('  close_internal(gate[0]);\n\t\tif (my_pid < 0)', '  if (watch_token) close_internal(gate[0]);\n\t\tif (my_pid < 0)')
    spawn = spawn.replace('  int bound = xsim_watchports_rpc(2, watch_token, NULL, 0, my_pid, &ignored);', '  int bound = 0, sent = sizeof(bound);\n  if (watch_token) {\n  bound = xsim_watchports_rpc(2, watch_token, NULL, 0, my_pid, &ignored);')
    spawn = spawn.replace('  int sent;\n  do { sent = LINUX_SYSCALL', '  do { sent = LINUX_SYSCALL')
    spawn = spawn.replace('  close_internal(gate[1]);\n\n\t\tif (pid != NULL)', '  close_internal(gate[1]);\n  }\n\n\t\tif (pid != NULL)')
    spawn = spawn.replace('\t\tret = sys_execve((char*) path, argvp, envp);', '''
        if (desc && desc->attrp) {
            ret = xsim_watchports_rpc(6, xsim_spawnattr_metadata_flags((const struct xsim_spawnattr_legacy*)desc->attrp),
                NULL, desc->attrp->psa_apptype, ((const struct xsim_spawnattr_legacy*)desc->attrp)->darwin_role, &ignored);
            if (ret) goto fail;
        }
        ret = sys_execve((char*) path, argvp, envp);
        if (desc && desc->attrp) {
            int cleanup = xsim_watchports_rpc(7, 0, NULL, 0, 0, &ignored);
            if (cleanup) ret = cleanup;
        }''')
    raw.write_text(spawn)
    shutil.copyfile(ROOT/'native/watchports.h', destination/'watchports.h')
    generated = destination/'generated'
    generator = destination/'generate-rpc-wrappers.py'
    shutil.copyfile(server_source/'scripts/generate-rpc-wrappers.py', generator)
    subprocess.run(['python3', str(generator),
                    str(generated/'darlingserver/rpc.h'), str(generated/'rpc.internal.h'),
                    str(generated/'rpc.c'), '"darlingserver/rpc.h"'], check=True)
    full = (generated/'rpc.c').read_text()
    prefix = full[:full.index('int dserver_rpc_explicit_checkin(')]
    body = full[full.index('int dserver_rpc_explicit_watchports('):]
    channel_rpc = 'kqchan_mach_port_io' in full
    rpc = destination/'watchports_rpc.c'
    renames = '#define dserver_rpc_watchports xsim_watchports_rpc\n'
    if channel_rpc:
        renames += ('#define dserver_rpc_kqchan_mach_port_io xsim_kqchan_io_rpc\n'
                    '#define dserver_rpc_explicit_kqchan_mach_port_io xsim_kqchan_explicit_io_rpc\n')
    if 'int dserver_rpc_explicit_fileport(' in full:
        renames += ('#define dserver_rpc_fileport xsim_fileport_rpc\n'
                    '#define dserver_rpc_explicit_fileport xsim_fileport_explicit_rpc\n')
    if 'int dserver_rpc_explicit_workloop_sync_ipc(' in full:
        renames += ('#define dserver_rpc_workloop_sync_ipc xsim_workloop_sync_ipc_rpc\n'
                    '#define dserver_rpc_explicit_workloop_sync_ipc xsim_workloop_sync_ipc_explicit_rpc\n')
    if 'int dserver_rpc_explicit_workloop_sync_ipc_backend(' in full:
        renames += ('#define dserver_rpc_workloop_sync_ipc_backend xsim_workloop_sync_ipc_backend_rpc\n'
                    '#define dserver_rpc_explicit_workloop_sync_ipc_backend xsim_workloop_sync_ipc_backend_explicit_rpc\n')
    if 'int dserver_rpc_explicit_sandbox(' in full:
        renames += ('#define dserver_rpc_sandbox xsim_sandbox_rpc\n'
                    '#define dserver_rpc_explicit_sandbox xsim_sandbox_explicit_rpc\n')
    if 'int dserver_rpc_explicit_csops_status(' in full:
        renames += ('#define dserver_rpc_csops_status xsim_csops_status_rpc\n'
                    '#define dserver_rpc_explicit_csops_status xsim_csops_status_explicit_rpc\n')
    if 'int dserver_rpc_explicit_filesystem_identity(' in full:
        renames += ('#define dserver_rpc_filesystem_identity xsim_filesystem_identity_rpc\n'
                    '#define dserver_rpc_explicit_filesystem_identity xsim_filesystem_identity_explicit_rpc\n')
    rpc.write_text(renames+prefix+body)
    tree = ROOT/'.cache/evidence/workqueue-source/header-tree'
    xnu = tree/'src/external/xnu'
    include = tree/'Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk/usr/include'
    flags = ['--target=x86_64-apple-macos11.0', '-std=gnu11', '-O2', '-fPIC',
             '-fno-stack-protector', '-nostdinc', '-D_DARWIN_C_SOURCE', '-DDARLING',
             '-Wno-nullability-completeness', '-Wno-expansion-to-defined',
             '-Wno-macro-redefined', '-Wno-availability',
             '-I'+str(generated), '-I'+str(destination), '-I'+str(include),
             '-I'+str(xnu), '-I'+str(server_source/'include'),
             '-I'+str(ROOT/'.cache/large/native-mldr-lifecycle-reproducible/source/elfcalls'),
             '-I'+str(ROOT/'.cache/large/native-watchports-v22-server-build/src/startup'),
             '-isystem', subprocess.check_output([compiler, '-print-resource-dir'],text=True).strip()+'/include',
             '-DXSIM_LIBKERNEL_FUNCTIONS_DELTA='+str(image.symbols['__libkernel_functions']-image.symbols['___linux_syscall'])]
    definitions = include/'darling/emulation/linux_premigration/resources/dserver-rpc-defs.h'
    objects = []
    commands = []
    helpers = {}
    dependencies = {}
    compile_flags = ['--target=x86_64-apple-macos11.0', '-O2', '-fPIC', '-fno-stack-protector', '-Wno-error=int-conversion']
    def compile_source(source, obj, extra, aliases, suffix):
        frozen = destination/(source.stem+suffix+'.i')
        depfile = frozen.with_suffix('.d')
        command = [compiler, *flags, *extra, *['-D'+k+'='+v for k,v in aliases.items()],
                   '-E', '-MD', '-MF', str(depfile), str(source), '-o', str(frozen)]
        commands.append(command)
        subprocess.run(command, check=True)
        dependency_text = depfile.read_text().replace('\\\n', ' ')
        for name in dependency_text.split(':', 1)[1].split():
            path = Path(name)
            if path.is_file(): dependencies[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        command = [compiler, *compile_flags, '-x', 'cpp-output', '-c', str(frozen), '-o', str(obj)]
        commands.append(command)
        subprocess.run(command, check=True)
    for source in (raw, rpc):
        obj = source.with_suffix('.o')
        extra = ['-include', str(definitions)] if source == rpc else []
        compile_source(source, obj, extra, {}, '-initial')
        undefined = subprocess.check_output(['llvm-nm-19', '--undefined-only', str(obj)], text=True)
        names = [line.split()[-1] for line in undefined.splitlines() if line.strip()]
        aliases = {}
        for name in names:
            if name == '___linux_syscall' or name.startswith('_xsim_'): continue
            if name not in image.symbols:
                raise ValueError('Unresolved raw spawn helper: '+name)
            aliases[name[1:]] = 'xsim_raw_'+name[1:]
            helpers[aliases[name[1:]]] = image.symbols[name]-image.symbols['___linux_syscall']
        compile_source(source, obj, extra, aliases, '-final')
        objects.append(str(obj))
    assembly = destination/'helpers.S'
    assembly.write_text('.text\n'+''.join(
        f'.globl _{name}\n.private_extern _{name}\n_{name}:\n'
        f' movq ___linux_syscall@GOTPCREL(%rip), %r11\n addq ${delta}, %r11\n jmp *%r11\n'
        for name, delta in sorted(helpers.items())))
    obj = assembly.with_suffix('.o')
    command = [compiler, '--target=x86_64-apple-macos11.0', '-c', str(assembly), '-o', str(obj)]
    commands.append(command)
    subprocess.run(command, check=True)
    objects.append(str(obj))
    manifest = {'raw_spawn_input_sha256': SPAWN_SHA,
                'patch_sha256': hashlib.sha256(patch.read_bytes()).hexdigest(),
                'scheduler_promotion': 'none (prioritize_launch=0 equivalent)',
                'rpc_generator_sha256': hashlib.sha256(generator.read_bytes()).hexdigest(),
                'compiler': subprocess.check_output([compiler, '--version'],text=True),
                'dependency_sha256': dependencies,
                'frozen_preprocessed_sha256': {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.glob('*-final.i')},
                'commands': commands, 'helper_deltas': helpers,
                'compiled_sources_sha256': {str(p.relative_to(destination)):hashlib.sha256(p.read_bytes()).hexdigest()
                                            for p in (raw, rpc, assembly)}}
    (destination/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return objects
