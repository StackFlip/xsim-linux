#!/usr/bin/env python3
"""Build public close/errno controls for host and original Simulator libc."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]

def build(destination,host):
    destination.mkdir(parents=True,exist_ok=True)
    stem='close_errno_probe'+('' if host else '_sim')
    source=ROOT/'native/close_errno_probe.c'
    obj=destination/(stem+'.o');output=destination/stem
    target='x86_64-apple-macos11' if host else 'x86_64-apple-ios26.5-simulator'
    commands=[['clang-19','--target='+target,'-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)]]
    if not host:commands[0].insert(1,'-DXSIM_CLOSE_SIMULATOR')
    subprocess.run(commands[-1],check=True)
    symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)],text=True).splitlines()
    if host:symbols.append('dyld_stub_binder')
    tbd=destination/(stem+'.tbd');platform='x86_64-macos' if host else 'x86_64-ios-simulator'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ '+platform+' ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ '+platform+' ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version',*(['macos','11.0','11.0'] if host else ['ios-simulator','26.5','26.5']),str(tbd),str(obj),'-o',str(output)])
    subprocess.run(commands[-1],check=True)
    report=dict(commands=commands,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),executable=str(output.resolve()),sha256=hashlib.sha256(output.read_bytes()).hexdigest(),platform=1 if host else 7)
    (destination/(stem+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);p.add_argument('--host',action='store_true');a=p.parse_args();build(a.output,a.host)
