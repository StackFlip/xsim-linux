#!/usr/bin/env python3
"""Build a host probe using the supplied, unchanged Apple launch_sim client."""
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
    client=runtime/'usr/lib/system/host/liblaunch_sim.dylib'
    image=MachO(client.read_bytes())
    required={'_launch_sim_getenv','_launch_sim_register_endpoint','_launch_sim_find_endpoint','_launch_sim_unregister_endpoint'}
    # The executable resolves the actual functions with dlopen/dlsym; this
    # inventory records the original distribution and does not rewrite it.
    symbols=subprocess.check_output(['llvm-nm','--arch=x86_64',str(client)],text=True)
    if any(name not in symbols for name in required):raise ValueError('Missing supplied client ABI')
    output.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/bootstrap_domain_probe.c';obj=output/'bootstrap_domain_probe.o';program=output/'bootstrap_domain_probe'
    trace_source=ROOT/'native/bootstrap_domain_trace.c';trace_obj=output/'bootstrap_domain_trace.o';trace=output/'XsimBootstrapDomainTrace.dylib'
    system=ROOT/'.cache/darling-root/usr/libexec/darling'
    commands=[['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)],
              ['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(system),'-L'+str(system/'usr/lib'),'-lSystem',str(obj),'-o',str(program)],
              ['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(trace_source),'-o',str(trace_obj)],
              ['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(system),'-L'+str(system/'usr/lib'),'-lSystem','-dylib','-install_name','/Volumes/SystemRoot/workspace/.cache/native-bootstrap/XsimBootstrapDomainTrace.dylib',str(trace_obj),'-o',str(trace)]]
    for command in commands:subprocess.run(command,check=True)
    manifest={'commands':commands,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'program':{'path':str(program.resolve()),'sha256':hashlib.sha256(program.read_bytes()).hexdigest()},
              'original_client':{'path':str(client.resolve()),'sha256':hashlib.sha256(client.read_bytes()).hexdigest(),'uuids':[image.data[offset+8:offset+24].hex() for kind,offset,size in image.commands if kind==0x1b]},
              'abi_evidence':'.cache/evidence/bootstrap-liblaunch-sim-disassembly.txt',
              'trace':{'path':str(trace.resolve()),'sha256':hashlib.sha256(trace.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(trace_source.read_bytes()).hexdigest()},
              'scope':'real supplied host client; child environment and registered endpoint RPC; no UI jobs',
              'runtime_execution_verified':False}
    (output/'domain-probe-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--runtime-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/native-bootstrap');args=parser.parse_args();build(args.runtime_root,args.output)
