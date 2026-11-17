#!/usr/bin/env python3
"""Build existing authored probes as host Mach-O executables; no Apple inputs."""
import argparse, hashlib, json, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES={'workloop_oversize':[], 'workloop_latency':[], 'kqueue_public':[], 'workloop':['XSIM_WORKLOOP_INSTALLED'], 'spawnattr':['XSIM_SPAWNATTR_HOST'], 'credential_lifecycle':[], 'afunix_dgram':[], 'afunix_path':[], 'fileport':[], 'csops_identity':[], 'source_extra':[], 'proc_identity':[], 'bootargs':['XSIM_BOOTARGS_INSTALLED'], 'filesystem':[]}
def build(out):
    out.mkdir(parents=True,exist_ok=True);results={}
    for name,defines in SOURCES.items():
        commands=[]
        def run(cmd):
            p=subprocess.run(list(map(str,cmd)),capture_output=True,text=True);commands.append(dict(command=list(map(str,cmd)),exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr));return p
        source=(ROOT/'tools/source_extra_probe.c') if name=='source_extra' else ROOT/'native'/(name+'_probe.c');obj=out/(name+'.o');exe=out/name
        p=run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-std=c11','-O2','-Wall','-fno-stack-protector',*['-D'+x for x in defines],'-c',source,'-o',obj])
        if p.returncode==0:
            symbols=run(['llvm-nm-19','--undefined-only','--just-symbol-name',obj]).stdout.splitlines()+['dyld_stub_binder']
            stub=out/(name+'.tbd');stub.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-macos ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
            p=run(['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',stub,obj,'-o',exe])
        results[name]=dict(commands=commands,success=p.returncode==0,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    (out/'build.json').write_text(json.dumps(results,indent=2)+'\n')
    print({k:v['success'] for k,v in results.items()})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);build(p.parse_args().output)
