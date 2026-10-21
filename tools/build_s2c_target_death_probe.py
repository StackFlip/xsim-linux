#!/usr/bin/env python3
"""Build the S2C target-death probe for the public macOS and original Simulator libSystem."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'native/s2c_target_death_probe.c'


def build(destination):
    destination.mkdir(parents=True,exist_ok=True)
    commands=[];artifacts={}
    for variant,target,platform,version in [('mac','x86_64-apple-macos11.0','macos','11.0'),('sim','x86_64-apple-ios26.5-simulator','ios-simulator','26.5')]:
        stem='s2c_target_death_probe_'+variant
        obj=destination/(stem+'.o');program=destination/stem
        command=['clang-19','--target='+target,'-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(SOURCE),'-o',str(obj)]
        subprocess.run(command,check=True);commands.append(command)
        inventory=['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)]
        symbols=subprocess.check_output(inventory,text=True).splitlines();commands.append(inventory)
        if variant=='mac':symbols.append('dyld_stub_binder')
        tbd=destination/(stem+'.tbd');tbd_target='x86_64-macos' if variant=='mac' else 'x86_64-ios-simulator'
        tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ '+tbd_target+' ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ '+tbd_target+' ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
        command=['ld64.lld','-arch','x86_64','-platform_version',platform,version,version,str(tbd),str(obj),'-o',str(program)]
        subprocess.run(command,check=True);commands.append(command)
        artifacts[stem]=hashlib.sha256(program.read_bytes()).hexdigest()
    manifest={'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'artifacts':artifacts,'commands':commands,
              'interfaces':'public fork/task_for_pid/mach_vm_allocate on another task, kill SIGSTOP/SIGKILL, mach_port_allocate'}
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    build(parser.parse_args().output)
