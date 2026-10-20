#!/usr/bin/env python3
"""Build Darling host launchd with truthful host capabilities and PID validation."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import urllib.request
import shlex
import shutil

PIN = 'e947f0d5a3c6bba27e3631d9bf0da2a9840e6894'
CORE_SHA = '5d1b7c00a7906be82b5b6236f0ef3938470934077bde818e579654a3e7baeb92'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def patch_darling_pid_ceiling(text):
    """Keep Darwin's ceiling outside Darling; retain the real libproc checks."""
    start = text.index('\tif (anonpid >= 100000) {')
    end = text.index('\n\t/* libproc returns', start)
    guard = text[start:end]
    if guard.count('\n\t}') != 1 or text.count('\tif (anonpid >= 100000) {') != 1:
        raise ValueError('pinned anonymous PID ceiling mismatch')
    return text[:start] + '#ifndef DARLING\n' + guard + '\n#endif\n' + text[end:]


def build(repo, sdk, migcom, destination, system_root):
    destination.mkdir(parents=True, exist_ok=True)
    source = destination / 'source'
    source.mkdir(exist_ok=True)
    data = subprocess.check_output(['git', '-C', str(repo), 'archive', PIN, 'src/launchd'])
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(source, filter='data')
    tree = source / 'src/launchd'
    core = tree / 'src/core.c'
    if sha(core) != CORE_SHA:
        raise ValueError('pinned Darling core source mismatch')
    text = core.read_text()
    start = text.index('\tmach_port_array_t sports = NULL;')
    end = text.index('\n#if TARGET_OS_EMBEDDED', start)
    text = text[:start] + ('/* This host backend has no importance-watch implementation.\n'
        ' * Gate construction before acquiring optional watch rights.\n'
        ' * Listener/context RPCs elsewhere retain their real behavior. */\n'
        'kern_return_t kr;\n#if XSIM_HOST_HAS_IMPORTANCE_WATCH\n') + text[start:end] + '\n#endif\n' + text[end:]
    text = text.replace('kern_return_t kr = vproc_mig_get_listener_port_rights', 'kr = vproc_mig_get_listener_port_rights')
    core.write_text(patch_darling_pid_ceiling(text))
    generated = destination / 'generated'
    generated.mkdir(exist_ok=True)
    dependencies = destination/'dependencies'
    dependencies.mkdir(exist_ok=True)
    includes=[]
    dependency_pins={'syslog':'36ab27964cac4affe3907a598047bd21b8958919','libplatform':'5a3e5b529d25c70257dcfa97e94f1826e71e9f40','Libinfo':'93d242ce3f86d1de67522279edb3a2dcb23f30c7','bsm':'bec0dd61bb07469d1fcb3985822d350abc9934f7','libmalloc':'a57991e2651226a675654bd96e5d9ab6bec288c5','Libc':'5a38c8dabf9e76b39407c24bc13134e33e5594e6','libdispatch':'380f03c180b80d940134fb35783ddc714784a53a','libxpc':'394e033333d3c253a12f08a99090c113b0917d00','libpthread':'f07f265bfbcf071c1adfc808de971e053ea5edc5'}
    for name, pin in dependency_pins.items():
        if name == 'libmalloc':
            url='https://api.github.com/repos/darlinghq/darling-libmalloc/git/trees/'+pin+'?recursive=1'
            tree_path=dependencies/'libmalloc-tree.json'
            if not tree_path.exists():
                tree_path.write_bytes(urllib.request.urlopen(url,timeout=30).read())
            entries=json.loads(tree_path.read_text())['tree']
            for entry in entries:
                if entry['type'] != 'blob' or not entry['path'].startswith('include/'):
                    continue
                header=dependencies/('darling-'+name+'-'+pin)/entry['path']
                if not header.exists():
                    header.parent.mkdir(parents=True,exist_ok=True)
                    header.write_bytes(urllib.request.urlopen('https://raw.githubusercontent.com/darlinghq/darling-libmalloc/'+pin+'/'+entry['path'],timeout=30).read())
                blob=header.read_bytes()
                if hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest() != entry['sha']:
                    raise ValueError('Pinned malloc header blob mismatch')
        else:
            archive_path=dependencies/(name+'.tar.gz')
            if not archive_path.exists():
                archive_path.write_bytes(urllib.request.urlopen('https://codeload.github.com/darlinghq/darling-'+name+'/tar.gz/'+pin,timeout=60).read())
            with tarfile.open(archive_path) as archive:
                archive.extractall(dependencies, filter='data')
        includes += ['-isystem',str(dependencies/('darling-'+name+'-'+pin)/({'libdispatch':'','bsm':'openbsm','Libinfo':'lookup.subproj','syslog':'libsystem_asl.tproj/include','libplatform':'private'}.get(name,'include')))]
    includes += ['-isystem', str(dependencies/('darling-libpthread-'+dependency_pins['libpthread'])/'include/pthread')]
    includes += ['-isystem', str(dependencies/('darling-Libc-'+dependency_pins['Libc']))]
    includes += ['-isystem', str(dependencies/('darling-Libinfo-'+dependency_pins['Libinfo'])/'gen.subproj'), '-isystem', str(dependencies/('darling-libplatform-'+dependency_pins['libplatform'])/'include')]
    commands = []
    def run(command, **kwargs):
        commands.append(command)
        (destination / 'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
        return subprocess.run(command, check=True, **kwargs)
    flags = ['--target=x86_64-apple-macos10.10', '-nostdinc', '-isystem', str(sdk/'usr/include'),
             '-isystem', str(Path(subprocess.check_output(['clang-19','-print-resource-dir'],text=True).strip())/'include'),
             *includes, '-I'+str(repo/'framework-include'), '-I'+str(repo/'framework-private-include'), '-I'+str(tree/'src'), '-I'+str(tree/'liblaunch'), '-I'+str(generated),
             '-DPRIVATE', '-DDARLING', '-Dxpc_domain_server=job_server', '-DXSIM_HOST_HAS_IMPORTANCE_WATCH=0']
    for name in ['job', 'helper', 'internal', 'job_forward', 'job_reply', 'mach_exc', 'notify']:
        definition = tree/'src'/(name+'.defs')
        if not definition.exists():
            definition = sdk/'usr/include/mach'/(name+'.defs')
        pp = generated/(name+'.i')
        with pp.open('wb') as output:
            run(['clang-19', *flags, '-E', '-x', 'c', '-D__MIG__', str(definition)], stdout=output)
        with pp.open('rb') as input_file:
            run([str(migcom), '-header', str(generated/(name+'.h')),
                 '-sheader', str(generated/(name+'Server.h')), '-user', str(generated/(name+'User.c')),
                 '-server', str(generated/(name+'Server.c'))], stdin=input_file, cwd=generated)
    inputs = [tree/'src'/(n+'.c') for n in ['core','ipc','kill2','ktrace','launchd','log','runtime']]
    inputs += [generated/(n+'.c') for n in ['jobServer','helperUser','internalServer','internalUser',
               'notifyServer','job_forwardUser','job_replyUser','mach_excServer']]
    objects=[]
    for path in inputs:
        obj=destination/(path.stem+'.o'); objects.append(obj)
        run(['clang-19',*flags,'-fblocks','-fno-stack-protector','-O0','-w',
             '-include',str(sdk/'usr/include/sys/fileport.h'),'-MD','-MF',str(obj)+'.d',
             '-c',str(path),'-o',str(obj)])
    with (destination/'link-inputs.txt').open('w') as link_log:
        run(['ld64.lld','-t','-arch','x86_64','-platform_version','macos','10.10','10.10',
             '-syslibroot',str(system_root),'-o',str(destination/'host-launchd'),
             *map(str,objects),'-lSystem','-lbsm'],stdout=link_log)
    headers={}
    for depfile in destination.glob('*.o.d'):
        for item in shlex.split(depfile.read_text().replace('\\\n',' '))[1:]:
            path=Path(item)
            if path.is_file():headers[str(path)]=sha(path)
    for line in (destination/'link-inputs.txt').read_text().splitlines():
        path=Path(line.strip())
        if path.is_file():headers[str(path)]=sha(path)
    headers[str(migcom)]=sha(migcom)
    toolchain={name:{'path':shutil.which(name),'sha256':sha(shutil.which(name)), 'version':subprocess.check_output([name,'--version'],text=True)} for name in ['clang-19','ld64.lld']}
    manifest={'dependency_archives':{p.name:sha(p) for p in dependencies.glob('*.tar.gz') if p.name!='libmalloc.tar.gz'},'dependency_pins':dependency_pins,'build_inputs':headers,'toolchain':toolchain,'source_commit':PIN,'original_core_sha256':CORE_SHA,'patched_core_sha256':sha(core),
              'capabilities':{'importance_watch':False,'darwin_pid_ceiling_in_darling':False,'anonymous_pid_validation':'real proc_pidinfo and existing process/credential checks'},'scope':'Darling-owned host launchd only',
              'runtime_apple_files_modified':False,'host_launchd_sha256':sha(destination/'host-launchd'),
              'migcom_sha256':sha(migcom),'commands':commands,
              'qualification':{'high_pid_end_to_end_verified':False,'candidate_installed':False}}
    (destination/'host-launchd-provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--repository',type=Path,required=True)
    p.add_argument('--sdk',type=Path,required=True);p.add_argument('--migcom',type=Path,required=True)
    p.add_argument('--destination',type=Path,required=True);p.add_argument('--system-root',type=Path,required=True);a=p.parse_args()
    build(a.repository.resolve(),a.sdk.resolve(),a.migcom.resolve(),a.destination.resolve(),a.system_root.resolve())
