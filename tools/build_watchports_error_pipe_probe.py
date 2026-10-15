"""Build an executable-local fault fixture from frozen WATCHPORTS raw spawn input.

No production provider is modified. The fixture wraps read/write/syscall calls
only to inject error-pipe faults around real fork, RPC and child cleanup.
"""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import shutil

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--watchports-build', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
source = args.watchports_build.resolve()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
manifest = json.loads((source/'manifest.json').read_text())
expected = manifest['frozen_preprocessed_sha256']['posix_spawn-final.i']
if hashlib.sha256((source/'posix_spawn-final.i').read_bytes()).hexdigest() != expected:
    raise ValueError('Frozen raw spawn source hash mismatch')
if hashlib.sha256((source/'helpers.S').read_bytes()).hexdigest() != manifest['compiled_sources_sha256']['helpers.S']:
    raise ValueError('Frozen raw helper source hash mismatch')
raw=(source/'posix_spawn-final.i').read_text()
changes={'xsim_watchports_raw_spawn':'fixture_raw_spawn','xsim_watchports_rpc':'fixture_rpc','xsim_raw_sys_read':'fixture_read','xsim_raw_sys_write':'fixture_write','xsim_raw_linux_syscall':'fixture_linux_syscall'}
for a,b in changes.items():raw=raw.replace(a,b)
(out/'raw.i').write_text(raw);shutil.copyfile(root/'native/watchports_error_pipe_probe.c',out/'probe.c');shutil.copyfile(source/'helpers.S',out/'helpers.S')
commands=[]
def run(cmd):commands.append(cmd);subprocess.run(cmd,check=True)
run(['clang-19','--target=x86_64-apple-ios14.0-simulator','-ffreestanding','-O2','-fno-stack-protector','-Wno-error=int-conversion','-x','cpp-output','-c',str(out/'raw.i'),'-o',str(out/'raw.o')])
run(['clang-19','--target=x86_64-apple-ios14.0-simulator','-ffreestanding','-O2','-fno-stack-protector','-c',str(out/'probe.c'),'-o',str(out/'probe.o')])
run(['clang-19','--target=x86_64-apple-ios14.0-simulator','-c',str(out/'helpers.S'),'-o',str(out/'helpers.o')])
# Only genuine canonical public symbols are imported. Test helpers link locally.
symbols=set()
for name in ['raw.o','probe.o','helpers.o']:
 symbols.update(subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(out/name)],text=True).split())
for name in ['raw.o','probe.o','helpers.o']:
 symbols.difference_update(subprocess.check_output(['llvm-nm-19','--defined-only','--just-symbol-name',str(out/name)],text=True).split())
symbols.add('dyld_stub_binder')
(out/'system.tbd').write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(sorted(symbols))+' ]\n...\n')
run(['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','14.0','14.0',str(out/'system.tbd'),str(out/'raw.o'),str(out/'probe.o'),str(out/'helpers.o'),'-o',str(out/'error_pipe_probe_sim')])
(out/'manifest.json').write_text(json.dumps({'commands':commands,'production_raw_preprocessed_sha256':hashlib.sha256((source/'posix_spawn-final.i').read_bytes()).hexdigest(),'test_replacements':changes,'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}},indent=2)+'\n')
