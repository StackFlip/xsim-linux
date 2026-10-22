#!/usr/bin/env python3
"""Build a caller of original QuartzCore getters and its real returned memory port."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.run_simulator_bootstrap import verify_snapshot

def build(output):
    capsule=ROOT/'.cache/large/display-cadisplay-state-memory-entry-diagnostic-v1'
    verify_snapshot(capsule)
    output=output.resolve();output.mkdir(exist_ok=False,parents=True)
    source=output/'source';source.mkdir();(source/'display').mkdir()
    (source/'ca_state_memory_probe.c').write_bytes((ROOT/'native/ca_state_memory_probe.c').read_bytes())
    for name in ('apple_image.h','bootstrap_legacy.h','bootstrap_legacy.c'):
        (source/'display'/name).write_bytes((capsule/'source'/name).read_bytes())
    commands=[]
    for file in ('ca_state_memory_probe.c','display/bootstrap_legacy.c'):
        obj=output/(Path(file).stem+'.o')
        cmd=['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source/file),'-o',str(obj)]
        subprocess.run(cmd,check=True);commands.append(cmd)
    cmd=['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5','-o',str(output/'ca-probe-sim'),str(output/'ca_state_memory_probe.o'),str(output/'bootstrap_legacy.o')]
    cmd += [str(capsule/'build/link-interfaces'/name) for name in ('ca-libSystem.tbd','ca-libobjc.tbd','ca-CoreFoundation.tbd')]
    subprocess.run(cmd,check=True);commands.append(cmd)
    report={'commands':commands,'runtime_apple_files_modified':False,'files':{str(p.relative_to(output)):hashlib.sha256(p.read_bytes()).hexdigest() for p in output.rglob('*') if p.is_file()}}
    (output/'manifest.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);build(p.parse_args().output)
