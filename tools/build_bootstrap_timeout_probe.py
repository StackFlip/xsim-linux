#!/usr/bin/env python3
"""Build a focused real MIG-to-Mach receive-timer lifecycle probe."""
from pathlib import Path
import hashlib
import json
import subprocess
from build_apple_surface_probe import ROOT

def main() -> None:
    output=ROOT/".cache/native-display-context-v3"
    output.mkdir(parents=True,exist_ok=True)
    sysroot=ROOT/".cache/darling-root/usr/libexec/darling"
    commands=[]
    for name in ("bootstrap_legacy", "bootstrap_timeout_probe"):
        command=["clang-19","--target=x86_64-apple-macos11.0","-ffreestanding","-O2","-Wall","-Wextra","-Werror","-fno-stack-protector",
                 "-c",str(ROOT/"native/display"/(name+".c")),"-o",str(output/(name+"_timeout.o"))]
        subprocess.run(command,check=True);commands.append(command)
    binary=output/"bootstrap-timeout-probe"
    command=["ld64.lld","-arch","x86_64","-platform_version","macos","11.0","11.0","-syslibroot",str(sysroot),
             "-L"+str(sysroot/"usr/lib"),"-lSystem",str(output/"bootstrap_legacy_timeout.o"),str(output/"bootstrap_timeout_probe_timeout.o"),"-o",str(binary)]
    subprocess.run(command,check=True);commands.append(command)
    (output/"bootstrap-timeout-manifest.json").write_text(json.dumps({"commands":commands,"binary":str(binary),"sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"verified":False},indent=2)+"\n")
    print(str(binary))

if __name__=="__main__":main()
