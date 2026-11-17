"""Offline composition of the source provider and installed Darling packages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import lifetime_load


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def clean(path):
    result = subprocess.check_output(['git','-C',str(path),'status','--porcelain','--ignore-submodules=none'], text=True)
    if result:
        raise ValueError('dirty checkout: '+str(path))
    return subprocess.check_output(['git','-C',str(path),'rev-parse','HEAD'], text=True).strip()


def build(source, output, optimize=False):
    source, output = Path(source).resolve(), Path(output).resolve()
    pins = {'lab_commit': clean(ROOT), 'darling_commit': clean(source)}
    if output.exists():
        raise FileExistsError('refusing reused output: '+str(output))
    lock = json.loads((ROOT/'tools/xsim_external_inputs.json').read_text())
    for row in lock:
        if sha(row['path']) != row['sha256']:
            raise ValueError('external input changed: '+row['path'])
    subprocess.run([sys.executable, str(ROOT/'tools/disk_floor.py')], check=True)
    output.mkdir(parents=True)
    logs = output/'logs'; logs.mkdir()
    receipt = dict(inputs=pins, still_external=lock, steps=[], outputs={}, status='running', optimize=optimize, optimization_flags=['-O2'] if optimize else [])
    receipt['submodules'] = subprocess.check_output(['git','-C',str(source),'submodule','status','--recursive'], text=True).splitlines()
    receipt['builder_image_id'] = subprocess.check_output(['docker','image','inspect','--format','{{.Id}}','xsim-darling-builder:24.04'],text=True).strip()
    receipt['toolchain'] = {name: subprocess.check_output([name,'--version'], text=True, stderr=subprocess.STDOUT).splitlines()[0]
                            for name in ('clang-19','ld64.lld','cc','ld','objcopy','llvm-objcopy-19','bwrap')}
    started = time.monotonic()
    stop = logs/'load-stop'
    sampler = threading.Thread(target=lifetime_load.monitor,args=(logs/'load.jsonl',stop))
    sampler.start()
    def save():
        (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    def run(name, argv, env=None):
        start=time.monotonic()
        with (logs/(name+'.stdout')).open('w') as out, (logs/(name+'.stderr')).open('w') as err:
            p=subprocess.run(list(map(str,argv)),cwd=ROOT,env=env,stdout=out,stderr=err)
        receipt['steps'].append(dict(name=name,command=list(map(str,argv)),exit_code=p.returncode,elapsed_seconds=time.monotonic()-start))
        save(); p.check_returncode()
    try:
        env=dict(os.environ, XSIM_BUILD_CONTAINER_PREFIX=os.environ.get('XSIM_BUILD_CONTAINER_PREFIX','xsim-rebase-'+str(os.getpid())), OFFICIAL_PATHS='0', COMPONENTS='cli,gui', INSTALL_COMPONENTS='core system cli cli_gui_common iokitd gui iosurface', JOBS=os.environ.get('JOBS','12'), XSIM_OPTIMIZE='1' if optimize else '0')
        run('darling',['bash',ROOT/'tools/build_clean_darling_core.sh',source,output/'darling'],env)
        core=output/'darling/stage/core'
        loader=output/'darling/build/src/startup/mldr/mldr'
        installed_loader=core/'usr/libexec/darling/usr/libexec/darling/mldr'
        digest=sha(loader)
        if sha(installed_loader) != digest:
            raise ValueError('install changed the pinned loader bytes')
        pin=output/'darling/build/xsim-loader-hash.h'
        if pin.read_text().strip() != '#define XSIM_STARTUP_LOADER_SHA256 "'+digest+'"':
            raise ValueError('server pin differs from installed loader')
        receipt['startup_loader']={'sha256':digest,'built':str(loader),'installed':str(installed_loader),
                                   'installed_mode':oct(installed_loader.stat().st_mode & 0o777)}
        save()

        run('adapters',[sys.executable,ROOT/'tools/build_source_adapter.py','--output',output/'adapters','--evidence',logs/'adapters','--stage',core,'--build',output/'darling/build'],env)
        # Preserve the measured historical host-launchd recipe, including its
        # old PID ceiling, using newly built link libraries.
        run('host-launchd',[sys.executable,ROOT/'tools/build_xsim_host.py',output],env)
        run('display',[sys.executable,ROOT/'tools/build_xsim_display.py',output],env)
        manifest=ROOT/'tools/xsim_source_bindings.json'
        system=core/'usr/libexec/darling/usr/lib/system'
        run('payload',[sys.executable,'-m','tools.build_xsim_payload',output])
        run('hooks',[sys.executable,ROOT/'tools/check_source_hooks.py',system/'libsystem_kernel.dylib',manifest,logs/'hooks.json','--libc',system/'libsystem_c.dylib','--pthread',system/'libsystem_pthread.dylib'])
        provider=output/'provider';provider.mkdir()
        mapping=json.loads((ROOT/'tools/xsim_provider_mapping.json').read_text())
        for name,path in mapping.items():
            shutil.copyfile(output/path,provider/name)
        files={p.name:sha(p) for p in provider.iterdir()}
        (provider/'snapshot.json').write_text(json.dumps(dict(files=files,runtime_apple_files_modified=False,qualification='source hooks only; lifetime not run on this output'),indent=2)+'\n')
        for p in provider.iterdir():p.chmod(0o444)
        provider.chmod(0o555)
        receipt['status']='ok'
    except BaseException as exc:
        receipt['status']='failed';receipt['error']=repr(exc)
        raise
    finally:
        stop.touch();sampler.join()
        receipt['elapsed_seconds']=time.monotonic()-started
        receipt['load']=json.loads((logs/'load.jsonl.summary.json').read_text())
        # Build intermediates are also outputs; symlink targets are explicit.
        for p in output.rglob('*'):
            if p == output/'receipt.json':continue
            if p.is_symlink():receipt['outputs'][str(p.relative_to(output))]={'symlink':os.readlink(p)}
            elif p.is_file():receipt['outputs'][str(p.relative_to(output))]={'sha256':sha(p),'size':p.stat().st_size}
        save()


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('output')
    parser.add_argument('--optimize', action='store_true', help='Experiment: add -O2 without disabling assertions')
    return parser.parse_args(argv)


if __name__=='__main__':
    args = arguments()
    build(args.source, args.output, args.optimize)
