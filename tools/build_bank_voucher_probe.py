#!/usr/bin/env python3
"""Build the real Darling BANK-voucher lifecycle/cross-task probe."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def build(destination,system_root):
    destination.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/bank_voucher_probe.c';obj=destination/'bank_voucher_probe.o';binary=destination/'bank_voucher_probe'
    commands=[['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)],
              ['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(system_root),'-L'+str(system_root/'usr/lib'),'-lSystem',str(obj),'-o',str(binary)]]
    for command in commands:subprocess.run(command,check=True)
    manifest={'binary':str(binary.resolve()),'sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'commands':commands,'contract':'real host_create_mach_voucher MIG, original voucher engine and independent Darwin Mach transport','runtime_execution_verified':False}
    (destination/'bank_voucher_probe.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/native-xpc-shmem')
    parser.add_argument('--system-root',type=Path,default=ROOT/'.cache/darling-root/usr/libexec/darling')
    args=parser.parse_args();build(args.output,args.system_root)
