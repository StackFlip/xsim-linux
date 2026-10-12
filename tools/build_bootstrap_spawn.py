#!/usr/bin/env python3
"""Build the exact original host-trampoline SETEXEC port-action adapter."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO


def build(runtime,output):
    output.mkdir(parents=True,exist_ok=True)
    program=runtime/'sbin/launchd_sim_trampoline';data=program.read_bytes();image=MachO(data)
    uuid=next(image.data[offset+8:offset+24] for kind,offset,size in image.commands if kind==0x1b)
    special=image.file_offset(0x10000169a);spawn=image.file_offset(0x1000016ea)
    if image.data[special:special+8]!=bytes.fromhex('4489fee807020000') or image.data[spawn:spawn+8]!=bytes.fromhex('4989d8e893010000'):
        raise ValueError('Supplied trampoline callsite ABI does not match the observed original')
    macros=['-DXSIM_TRAMPOLINE_UUID='+','.join(hex(byte) for byte in uuid),
            '-DXSIM_TRAMPOLINE_SPAWN_CALLSITE='+','.join(hex(byte) for byte in image.data[spawn:spawn+8]),
            '-DXSIM_TRAMPOLINE_SPAWN_RETURN=0x16f2']
    flags=['--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector']
    commands=[];objects=[]
    for source in ('bootstrap_spawn','bootstrap_spawn_interpose','bootstrap_trace','bootstrap_spawn_probe'):
        obj=output/(source+'.o');extra=macros if source=='bootstrap_spawn_interpose' else ['-DXSIM_TRACE_NO_SPAWN'] if source=='bootstrap_trace' else []
        command=['clang-19',*flags,*extra,'-c',str(ROOT/'native'/ (source+'.c')),'-o',str(obj)]
        subprocess.run(command,check=True);commands.append(command);objects.append(obj)
    system=ROOT/'.cache/darling-root/usr/libexec/darling'
    common=['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(system),'-L'+str(system/'usr/lib'),'-L'+str(system/'usr/lib/system'),'-lSystem']
    dylib=output/'XsimBootstrapSpawn.dylib';probe=output/'bootstrap_spawn_probe'
    commands += [[*common,'-lxpc','-dylib','-install_name','/Volumes/SystemRoot/workspace/.cache/native-bootstrap/XsimBootstrapSpawn.dylib',*[str(p) for p in objects[:3]],'-o',str(dylib)],
                 [*common,str(objects[0]),str(objects[3]),'-o',str(probe)]]
    for command in commands[-2:]:subprocess.run(command,check=True)
    report={'trampoline':str(program.resolve()),'original_sha256':hashlib.sha256(data).hexdigest(),'x86_uuid':uuid.hex(),'special_return_offset':'0x16a2','spawn_return_offset':'0x16f2',
            'commands':commands,'sources':{str((ROOT/'native'/ (source+'.c')).relative_to(ROOT)):hashlib.sha256((ROOT/'native'/ (source+'.c')).read_bytes()).hexdigest() for source in ('bootstrap_spawn','bootstrap_spawn_interpose','bootstrap_trace','bootstrap_spawn_probe')},
            'artifacts':{p.name:{'path':str(p.resolve()),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (dylib,probe)},'scope':'only exact UUID/bytes/callsites of original host trampoline; real SETEXEC task bootstrap action; no constructor','runtime_execution_verified':False}
    (output/'manifest.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--runtime-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/native-bootstrap');args=parser.parse_args();build(args.runtime_root,args.output)
