#!/usr/bin/env python3
"""Build a public retired-main signal and Mach socket ownership probe."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO

def build(output):
    output.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/retired_main_probe.c'
    commands=[['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(output/'probe.o')]]
    subprocess.run(commands[0],check=True)
    symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(output/'probe.o')],text=True).splitlines()+['dyld_stub_binder']
    (output/'system.tbd').write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-macos ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',str(output/'system.tbd'),str(output/'probe.o'),'-o',str(output/'probe')])
    subprocess.run(commands[-1],check=True)
    record={'commands':commands,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'program_sha256':hashlib.sha256((output/'probe').read_bytes()).hexdigest()}
    (output/'manifest.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();build(args.output)
