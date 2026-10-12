#!/usr/bin/env python3
"""Build a real public Mach timed-success/infinite-wait regression probe."""
import hashlib
import json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]

def main():
    output=ROOT/'.cache/native-wait-timer';output.mkdir(parents=True,exist_ok=True)
    source=ROOT/'native/wait_timer_probe.c';obj=output/'wait_timer_probe.o';program=output/'wait_timer_probe'
    system=ROOT/'.cache/darling-root/usr/libexec/darling'
    commands=[['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)],
              ['ld64.lld','-arch','x86_64','-platform_version','macos','11','11','-syslibroot',str(system),'-L'+str(system/'usr/lib'),'-lSystem',str(obj),'-o',str(program)]]
    for command in commands:subprocess.run(command,check=True)
    manifest={'commands':commands,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'program':str(program.resolve()),'program_sha256':hashlib.sha256(program.read_bytes()).hexdigest(),
              'scope':'actual public Mach receive and pthread sender; successful500ms wait followed by infinite1200ms receive; genuine250ms timeout and cleanup','runtime_execution_verified':False}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
