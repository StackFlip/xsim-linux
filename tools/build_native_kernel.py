#!/usr/bin/env python3
"""Build the host/simulator ABI adapters and a separate patched Darling kernel."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO
from tools.patch_darling_kernel import LIBRARY,patch,set_platform
from tools.patch_darling_pthread import patch as patch_pthread


def build(system_root, destination, with_work_interval=False, compiler="clang-19",linker="ld64.lld",
          with_pthread=False, with_platform=False, with_filesystem=False):
    system_root=system_root.resolve()
    destination=destination.resolve()
    destination.mkdir(parents=True,exist_ok=True)
    original=system_root/"usr/lib/system/libsystem_kernel.dylib"
    image=MachO.open(original)
    delta=image.symbols["__libkernel_voucher_functions"]-image.symbols["_mach_msg"]
    platform=MachO.open(system_root/"usr/lib/system/libsystem_platform.dylib")
    platform_delta=platform.symbols["___pfz_setup"]-platform.symbols["___libplatform_init"]
    flags=["--target=x86_64-apple-macos11.0","-std=c11","-ffreestanding","-fPIC",
           "-O2","-Wall","-Wextra","-Werror","-fno-stack-protector"]
    sources=["eventlink","mach_msg2","voucher"]
    if with_work_interval: sources.append("work_interval")
    if with_pthread: sources.append("pthread_compat")
    if with_platform: sources.append("platform_compat")
    if with_filesystem: sources.append("filesystem")
    objects=[]
    for source in sources:
        output=destination/(source+".o")
        extra=[f"-DXSIM_VOUCHER_POINTER_DELTA={delta}ULL"] if source=="voucher" else []
        if source=="platform_compat": extra=[f"-DXSIM_PLATFORM_PFZ_POINTER_DELTA={platform_delta}ULL"]
        if source=="filesystem":
            anchor=image.symbols["___linux_syscall"]
            extra=[f"-D{name}={image.symbols[symbol]-anchor}LL" for name,symbol in
                   (("XSIM_VCHROOT_POINTER_DELTA","_vchroot_expand"),
                    ("XSIM_ATFD_POINTER_DELTA","_atfd"),
                    ("XSIM_ERRNO_POINTER_DELTA","_errno_linux_to_bsd"))]
        subprocess.run([compiler,*flags,*extra,"-c",str(ROOT/"native"/(source+".c")),
                        "-o",str(output)],check=True)
        objects.append(str(output))
    link_flags=["-arch","x86_64","-platform_version","macos","11.0","11.0",
                "-syslibroot",str(system_root),"-L"+str(system_root/"usr/lib/system"),
                "-L"+str(system_root/"usr/lib"),"-lsystem_kernel","-ldyld"]
    if with_work_interval: link_flags.extend(["-lsystem_c","-lsystem_malloc"])
    if with_pthread: link_flags.extend(["-lsystem_c","-lsystem_pthread"])
    if with_platform: link_flags.append("-lsystem_platform")
    host=destination/"libxsim_kernel.dylib"
    subprocess.run([linker,"-dylib",*link_flags,"-current_version","1.0",
                    "-compatibility_version","1.0","-install_name",LIBRARY,
                    "-o",str(host),*objects],check=True)
    simulator=destination/"libxsim_kernel_sim.dylib"
    shutil.copyfile(host,simulator)
    set_platform(simulator,7)
    patched=destination/"libsystem_kernel.dylib"
    patch(original,patched,with_work_interval)
    if with_pthread:
        patch_pthread(system_root/"usr/lib/system/libsystem_pthread.dylib",
                      destination/"libsystem_pthread.dylib")
    if with_platform:
        patch_pthread(system_root/"usr/lib/system/libsystem_platform.dylib",
                      destination/"libsystem_platform.dylib",platform_init=True)
    probes=["eventlink_lifecycle_probe","mach_msg2_probe","voucher_probe"]
    if with_work_interval: probes.append("work_interval_probe")
    if with_pthread: probes.append("pthread_compat_probe")
    if with_platform: probes.append("platform_compat_probe")
    if with_filesystem: probes.append("filesystem_probe")
    for probe in probes:
        output=destination/(probe+".o")
        subprocess.run([compiler,*flags,"-c",str(ROOT/"native"/(probe+".c")),
                        "-o",str(output)],check=True)
        subprocess.run([linker,*link_flags,"-L"+str(destination),"-lSystem","-lxsim_kernel",
                        "-o",str(destination/probe),str(output)],check=True)
    artifacts=[host,simulator,patched,*[destination/name for name in probes]]
    if with_pthread: artifacts.append(destination/"libsystem_pthread.dylib")
    if with_platform: artifacts.append(destination/"libsystem_platform.dylib")
    report={"architecture":"x86_64","system_root":str(system_root),
            "original_kernel_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
            "voucher_pointer_delta":delta,"work_interval_overrides":with_work_interval,
            "pthread_compatibility":with_pthread,
            "platform_compatibility":with_platform,
            "filesystem_compatibility":with_filesystem,
            "artifacts":{path.name:{"path":str(path),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
                         for path in artifacts},
            "sources":{source:hashlib.sha256((ROOT/"native"/(source+".c")).read_bytes()).hexdigest()
                       for source in sources}}
    (destination/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-root",type=Path,default=Path(".cache/darling-root/usr/libexec/darling"))
    parser.add_argument("--destination",type=Path,default=Path(".cache/native-kernel"))
    parser.add_argument("--with-work-interval",action="store_true")
    parser.add_argument("--with-pthread",action="store_true")
    parser.add_argument("--with-platform",action="store_true")
    parser.add_argument("--with-filesystem",action="store_true")
    parser.add_argument("--compiler",default="clang-19")
    parser.add_argument("--linker",default="ld64.lld")
    args=parser.parse_args()
    build(args.system_root,args.destination,args.with_work_interval,args.compiler,args.linker,
          args.with_pthread,args.with_platform,args.with_filesystem)
