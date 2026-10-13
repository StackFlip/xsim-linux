#!/usr/bin/env python3
"""Build the public macOS delayed serial-queue diagnostic used by the host."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def build(destination):
    destination.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/dispatch_after_probe.c';obj=destination/'dispatch_after_probe_mac.o';program=destination/'dispatch_after_probe_mac'
    commands=[['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-fblocks','-std=c11','-O2',
               '-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)]]
    subprocess.run(commands[0],check=True)
    inventory=['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)]
    symbols=subprocess.check_output(inventory,text=True).splitlines()+['dyld_stub_binder'];commands.append(inventory)
    tbd=destination/'dispatch-after-system.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-macos ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',str(tbd),str(obj),'-o',str(program)])
    subprocess.run(commands[-1],check=True)
    record={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'program_sha256':hashlib.sha256(program.read_bytes()).hexdigest(),
            'commands':commands,'interfaces':'public dispatch_after on serial queue then wait or dispatch_main, actual task special/audit calls, read-only real Darling RPC FD diagnostic'}
    (destination/'manifest.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/large/native-dispatch-after-probe')
    build(parser.parse_args().output)
