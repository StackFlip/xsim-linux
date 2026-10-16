#!/usr/bin/env python3
"""Build the captured UI SETEXEC control without installing a provider."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def build(out, app_default=False):
 out.mkdir(parents=True,exist_ok=True)
 source=ROOT/('native/app_default_spawn_probe.c' if app_default else 'native/ui_spawn_state_probe.c');commands=[]
 command=['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-I'+str(ROOT/'native'),'-c',str(source),'-o',str(out/'probe.o')]
 subprocess.run(command,check=True);commands.append(command)
 symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(out/'probe.o')],text=True).splitlines()+['dyld_stub_binder']
 stub=out/'system.tbd';stub.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
 command=['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',str(stub),str(out/'probe.o'),'-o',str(out/'ui_spawn_state_probe_sim')];subprocess.run(command,check=True);commands.append(command)
 (out/'manifest.json').write_text(json.dumps(dict(commands=commands,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),program_sha256=hashlib.sha256((out/'ui_spawn_state_probe_sim').read_bytes()).hexdigest()),indent=2)+'\n')
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--app-default',action='store_true');args=parser.parse_args();build(args.output,args.app_default)
