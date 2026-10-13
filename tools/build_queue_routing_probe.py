#!/usr/bin/env python3
"""Build host and platform7 diagnostics for actual queue registry ownership."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]

def build(output):
    output=output.resolve();output.mkdir(parents=True,exist_ok=True)
    source=output/'kqueue_public_probe.c'
    source.write_bytes((ROOT/'native/kqueue_public_probe.c').read_bytes())
    records=[];programs={}
    def run(command):
        start=time.monotonic();result=subprocess.run(command,capture_output=True,text=True)
        records.append({'command':command,'exit_code':result.returncode,'stdout':result.stdout,
                        'stderr':result.stderr,'elapsed_seconds':time.monotonic()-start})
        if result.returncode:raise RuntimeError(result.stderr)
        return result.stdout
    for suffix,target,platform,version,tapi in (
        ('mac','x86_64-apple-macos11.0','macos','11.0','x86_64-macos'),
        ('sim','x86_64-apple-ios26.5-simulator','ios-simulator','26.5','x86_64-ios-simulator')):
        obj=output/('queue-routing-'+suffix+'.o');program=output/('queue-routing-'+suffix)
        run(['clang-19','--target='+target,'-ffreestanding','-std=c11','-O2','-Wall','-Wextra',
             '-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)])
        symbols=run(['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)]).splitlines()+['dyld_stub_binder']
        tbd=output/('queue-routing-'+suffix+'.tbd')
        tbd.write_text(f'--- !tapi-tbd\ntbd-version: 4\ntargets: [ {tapi} ]\n'
            'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
            f'  - targets: [ {tapi} ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
        run(['ld64.lld','-arch','x86_64','-platform_version',platform,version,version,
             str(tbd),str(obj),'-o',str(program)])
        programs[program.name]=hashlib.sha256(program.read_bytes()).hexdigest()
    manifest={'records':records,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'programs':programs}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    print(json.dumps(build(parser.parse_args().output),indent=2))
