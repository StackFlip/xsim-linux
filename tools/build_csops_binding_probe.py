"""Build host and Simulator public signing-binding observation probes."""
import json
import subprocess
from pathlib import Path
from tools.build_sandbox_audit_token_probe import ROOT, compile, undefined, tbd, sha

def build(output):
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    commands=[]
    for name,platform,version,target in [('host','macos','13.0','x86_64-macos'),('sim','ios-simulator','26.5','x86_64-ios-simulator')]:
        obj=output/(name+'.o'); lib=output/(name+'.tbd')
        cmd=['clang-19','--target='+('x86_64-apple-macos13' if name=='host' else 'x86_64-apple-ios26.5-simulator'),'-ffreestanding','-O2','-c',str(ROOT/'native/csops_binding_probe.c'),'-o',str(obj)]
        subprocess.run(cmd,check=True); commands.append(cmd)
        tbd(lib,undefined(obj)); lib.write_text(lib.read_text().replace('x86_64-ios-simulator',target))
        cmd=['ld64.lld','-arch','x86_64','-platform_version',platform,version,version,str(lib),str(obj),'-o',str(output/name)]
        subprocess.run(cmd,check=True); commands.append(cmd)
    (output/'manifest.json').write_text(json.dumps({'commands':commands,'files':{p.name:sha(p) for p in output.iterdir() if p.is_file()}},indent=2))
if __name__=='__main__':
    import sys
    build(sys.argv[1])
