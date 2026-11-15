"""Rebuild display code and Linux bridges without installing or launching them."""
from pathlib import Path
import shutil
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def build(root):
    root=Path(root);out=root/'display';out.mkdir()
    # Merge the seven newly installed packages only for link resolution.
    merged=root/'display-sysroot';merged.mkdir()
    for package in (root/'darling/stage').iterdir():
        source=package/'usr/libexec/darling'
        if source.exists():
            shutil.copytree(source,merged,dirs_exist_ok=True,symlinks=True)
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


if __name__=='__main__':build(sys.argv[1])
