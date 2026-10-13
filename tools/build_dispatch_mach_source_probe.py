#!/usr/bin/env python3
"""Build the public dispatch Mach receive diagnostic."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def build(destination, simulator=False):
    suffix="sim" if simulator else "mac"
    target="x86_64-apple-ios14.0-simulator" if simulator else "x86_64-apple-macos11.0"
    platform="ios-simulator" if simulator else "macos"
    version="14.0" if simulator else "11.0"
    tapi_target="x86_64-ios-simulator" if simulator else "x86_64-macos"
    destination.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/dispatch_mach_source_probe.c';obj=destination/f'dispatch_mach_source_probe_{suffix}.o';program=destination/f'dispatch_mach_source_probe_{suffix}'
    commands=[['clang-19','--target='+target,'-ffreestanding','-fblocks','-std=c11','-O2',
               '-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)]]
    subprocess.run(commands[0],check=True)
    inventory=['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)]
    symbols=subprocess.check_output(inventory,text=True).splitlines()+['dyld_stub_binder'];commands.append(inventory)
    tbd=destination/f'dispatch-mach-source-system-{suffix}.tbd'
    tbd.write_text(f'--- !tapi-tbd\ntbd-version: 4\ntargets: [ {tapi_target} ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ {tapi_target} ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version',platform,version,version,str(tbd),str(obj),'-o',str(program)])
    subprocess.run(commands[-1],check=True)
    record={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'program_sha256':hashlib.sha256(program.read_bytes()).hexdigest(),
            'commands':commands,'interfaces':'public dispatch Mach source, real Mach message and intact callback payload'}
    (destination/f'manifest-{suffix}.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/large/native-dispatch-mach-source-probe')
    parser.add_argument('--simulator',action='store_true')
    args=parser.parse_args()
    build(args.output,args.simulator)
