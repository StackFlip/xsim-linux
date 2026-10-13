#!/usr/bin/env python3
"""Build actual process-event diagnostics against public host/Simulator IDs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]

def build(output,simulator=False):
    suffix='sim' if simulator else 'mac'
    target='x86_64-apple-ios14.0-simulator' if simulator else 'x86_64-apple-macos11.0'
    platform='ios-simulator' if simulator else 'macos'
    version='14.0' if simulator else '11.0'
    tapi='x86_64-ios-simulator' if simulator else 'x86_64-macos'
    output.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/process_event_probe.c';obj=output/f'process-event-{suffix}.o';program=output/f'process-event-{suffix}'
    commands=[['clang-19','--target='+target,'-ffreestanding','-fblocks','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)]]
    subprocess.run(commands[0],check=True)
    symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)],text=True).splitlines()+['dyld_stub_binder']
    interface=output/f'process-event-{suffix}.tbd'
    interface.write_text(f'--- !tapi-tbd\ntbd-version: 4\ntargets: [ {tapi} ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ {tapi} ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version',platform,version,version,str(interface),str(obj),'-o',str(program)])
    subprocess.run(commands[-1],check=True)
    record={'commands':commands,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'program_sha256':hashlib.sha256(program.read_bytes()).hexdigest()}
    (output/f'manifest-{suffix}.json').write_text(json.dumps(record,indent=2)+'\n')
    return record

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/large/native-process-event-probe-v14')
    parser.add_argument('--simulator',action='store_true');args=parser.parse_args()
    print(json.dumps(build(args.output,args.simulator),indent=2))
