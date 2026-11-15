"""Rebuild display code and Linux bridges without installing or launching them."""
from pathlib import Path
import shutil
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build(root):
    root=Path(root);out=root/'display';out.mkdir()
    # Merge the seven newly installed packages only for link resolution.
    merged=root/'display-sysroot';merged.mkdir()
    for package in (root/'darling/stage').iterdir():
        source=package/'usr/libexec/darling'
        if source.exists():
            shutil.copytree(source,merged,dirs_exist_ok=True,symlinks=True)
    # Source-hook libraries re-export these adapters; resolve them from this build.
    for adapter in (root/'adapters').glob('*.dylib'):
        shutil.copy2(adapter,merged/'usr/lib/system'/adapter.name)
    env=dict(os.environ,PYTHONPATH=str(ROOT/'tools')+os.pathsep+str(ROOT))
    def run(script,*args):
        subprocess.run([sys.executable,str(ROOT/'tools'/script),*map(str,args)],cwd=ROOT/'tools',env=env,check=True)
    run('build_native_display.py','--output',out,'--sysroot',merged,'--viewer-build',root/'viewer','--darwin-output','/Volumes/SystemRoot'+str(out))
    for script in ('build_indigo_probe.py','build_iosurface_host_bridge.py','build_indigo_system_probe.py','build_ca_software.py'):
        run(script,'--output',out,*(['--sysroot',merged] if script in ('build_indigo_probe.py','build_iosurface_host_bridge.py') else []))
    run('build_native_xpc_string_wire.py','--output',out/'wire','--sysroot',merged)
    run('build_runtime_host_init.py','--output',out/'host-init')
    run('build_native_xpc_shmem.py','--output',out/'shmem','--sysroot',merged,'--simulator-root',__import__('tools.build_clean_clients',fromlist=['RUNTIME_ROOT']).RUNTIME_ROOT,'--darwin-output','/Volumes/SystemRoot'+str(out/'shmem'))
    run('build_iokit_power_bridge.py','--output',out/'power')
    # Reuse the source recipe while replacing its legacy stock link sysroot.
    import runpy
    spawn=runpy.run_path(str(ROOT/'tools/build_bootstrap_spawn.py'))
    real_run=subprocess.run
    def spawn_run(argv,**kwargs):
        argv=[str(x).replace(str(ROOT/'.cache/darling-root/usr/libexec/darling'),str(merged)) for x in argv]
        return real_run(argv,**kwargs)
    try:
        subprocess.run=spawn_run
        spawn['build'](__import__('tools.build_clean_clients',fromlist=['RUNTIME_ROOT']).RUNTIME_ROOT,out/'spawn')
    finally:
        subprocess.run=real_run
    for helper in ('bootstrap_host_rendezvous', 'bootstrap_numeric_exec'):
        obj = out/(helper+'.o')
        subprocess.run(['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(ROOT/'native'/(helper+'.c')),'-o',str(obj)],check=True)
        subprocess.run(['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(merged),'-L'+str(merged/'usr/lib'),'-lSystem',str(obj),'-o',str(out/helper.replace('_','-'))],check=True)
    subprocess.run(['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-I'+str(ROOT/'native'),'-c',str(ROOT/'native/bootstrap_runtime_launch.c'),'-o',str(out/'runtime-launch.o')],check=True)
    subprocess.run(['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(merged),'-L'+str(merged/'usr/lib'),'-lSystem',str(out/'runtime-launch.o'),'-o',str(out/'bootstrap-runtime-launch')],check=True)


if __name__=='__main__':build(sys.argv[1])
