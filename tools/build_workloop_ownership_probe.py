#!/usr/bin/env python3
"""Build our simulator ownership probe and transparent kevent trace fixture."""
import argparse
from pathlib import Path
import subprocess,json,hashlib
R=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True)
D=parser.parse_args().output.resolve()
D.mkdir(parents=True,exist_ok=True)
commands=[]
def run(c):commands.append(c);subprocess.run(c,check=True)
for stem in ['workloop_ownership_probe','workloop_ownership_trace']:
 obj=D/(stem+'.o');run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(R/'native'/(stem+'.c')),'-o',str(obj)])
 undefined=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)],text=True).splitlines()
 tbd=D/(stem+'.tbd');tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(undefined)+' ]\n...\n')
 out=D/(stem+('.dylib' if stem.endswith('trace')else '_sim'))
 run(['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',*(['-dylib','-install_name','/usr/local/lib/'+out.name]if stem.endswith('trace')else []),str(tbd),str(obj),'-o',str(out)])
(D/'build.json').write_text(json.dumps(dict(commands=commands, files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in D.iterdir() if p.is_file() and p.suffix in ['.o','.dylib'] or p.is_file() and p.name.endswith('_sim')}),indent=2)+'\n')
