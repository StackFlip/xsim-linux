#!/usr/bin/env python3
"""Build a public platform7 spawn lifecycle probe against original image identities."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO

def identity(path):
    original=path.read_bytes();image=MachO(original)
    offset=next(offset for kind,offset,_ in image.commands if kind==0x1b)
    return image.data[offset+8:offset+24],hashlib.sha256(original).hexdigest()

def build(runtime,destination):
    destination.mkdir(parents=True,exist_ok=True)
    libc,libc_sha=identity(runtime/'usr/lib/system/libsystem_c.dylib')
    umbrella,umbrella_sha=identity(runtime/'usr/lib/libSystem.B.dylib')
    source=ROOT/'native/posix_spawn_probe.c';obj=destination/'posix_spawn_probe_sim.o';program=destination/'posix_spawn_probe_sim'
    commands=[['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2',
               '-Wall','-Wextra','-Werror','-fno-stack-protector',
               '-DXSIM_APPLE_LIBC_UUID='+','.join(hex(x) for x in libc),
               '-DXSIM_APPLE_LIBSYSTEM_UUID='+','.join(hex(x) for x in umbrella),'-c',str(source),'-o',str(obj)]]
    subprocess.run(commands[0],check=True)
    inventory=['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)]
    symbols=subprocess.check_output(inventory,text=True).splitlines();tbd=destination/'posix-spawn-system.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',str(tbd),str(obj),'-o',str(program)])
    subprocess.run(commands[-1],check=True)
    record={'program':str(program.resolve()),'program_sha256':hashlib.sha256(program.read_bytes()).hexdigest(),
            'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'commands':commands,'symbol_inventory_command':inventory,
            'apple_libc_sha256':libc_sha,'apple_libsystem_sha256':umbrella_sha,'apple_libc_uuid':libc.hex(),'apple_libsystem_uuid':umbrella.hex(),
            'interfaces':'canonical original public spawn/fork/file-action APIs; supplied callback registration diagnostic via dlsym'}
    (destination/'manifest.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/large/native-posix-spawn-probe')
    args=parser.parse_args();build(args.runtime_root,args.output)
