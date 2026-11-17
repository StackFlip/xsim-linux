#!/usr/bin/env python3
"""Build the Qt receiver and Darwin CPU IOSurface diagnostics."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent.parent


def build(output: Path, sysroot: Path, viewer_build: Path,
          darwin_output: str = "/Volumes/SystemRoot/workspace/.cache/native-display") -> None:
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "native/display"
    for name in ("iosurface_export.c", "iosurface_probe.c", "iosurface_client_probe.c",
                 "iosurface_cpu.m", "sfb_probe.c", "apple_log_compat.c",
                 "sfb_present_probe.c", "sfb_listener.c", "sfb_client_probe.c", "apple_surface_probe.c",
                 "weak_map_compat.m", "weak_map_probe.m", "fence_cancel_probe.c", "fence_object_probe.m",
                 "sfb_fence_compat.c", "dispatch_timeout_probe.c", "ulock_compat.c",
                 "iosurface_remote_server.c", "iosurface_remote_probe.c", "bootstrap_legacy.c",
                 "bootstrap_managed_launch.c", "bootstrap_host.c"):
        subprocess.run([
            "clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding",
            "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-fblocks",
            "-c", str(source / name), "-o", str(output / (Path(name).stem + ".o")),
        ], check=True)
    subprocess.run(["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2",
        "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-DXSIM_DYNAMIC_ONLY",
        "-c", str(source / "iosurface_export.c"), "-o", str(output / "iosurface_export_dynamic.o")], check=True)
    link = [
        "ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
        "-syslibroot", str(sysroot), "-L" + str(sysroot / "usr/lib"),
        "-F" + str(sysroot / "System/Library/Frameworks"), "-lSystem",
        "-framework", "Foundation", "-framework", "CoreFoundation",
    ]
    subprocess.run(link + ["-o", str(output / "launchctl-context"),
        str(output / "bootstrap_managed_launch.o"), str(output / "bootstrap_legacy.o")], check=True)
    for name, entry in (("iosurface-cpu-probe", "iosurface_probe"),
                        ("iosurface-client-probe", "iosurface_client_probe")):
        subprocess.run(link + ["-o", str(output / name),
            str(output / "iosurface_export.o"), str(output / "iosurface_cpu.o"),
            str(output / (entry + ".o"))], check=True)
    subprocess.run(link + ["-dylib", "-install_name", "@rpath/XsimIOSurface.dylib",
        "-o", str(output / "XsimIOSurface.dylib"), str(output / "iosurface_cpu.o")], check=True)
    subprocess.run(link + ["-o", str(output / "sfb-probe"), str(output / "sfb_probe.o")], check=True)
    subprocess.run(link + ["-o", str(output / "weak-map-probe"), str(output / "weak_map_probe.o")], check=True)
    subprocess.run(link + ["-o", str(output / "fence-cancel-probe"), str(output / "fence_cancel_probe.o")], check=True)
    subprocess.run(link + ["-o", str(output / "fence-object-probe"), str(output / "fence_object_probe.o")], check=True)
    subprocess.run(link + ["-o", str(output / "dispatch-timeout-probe"), str(output / "dispatch_timeout_probe.o")], check=True)
    subprocess.run(link + ["-o", str(output / "apple-surface-probe"),
        str(output / "apple_surface_probe.o"), str(output / "iosurface_export_dynamic.o")], check=True)
    subprocess.run(link + ["-dylib", "-install_name", "@rpath/XsimLog.dylib",
        "-o", str(output / "XsimLog.dylib"), str(output / "apple_log_compat.o")], check=True)
    subprocess.run(link + ["-dylib", "-install_name", "@rpath/XsimWeakMap.dylib",
        "-o", str(output / "XsimWeakMap.dylib"), str(output / "weak_map_compat.o")], check=True)
    subprocess.run(link + ["-dylib", "-install_name", "@rpath/XsimFence.dylib",
        "-o", str(output / "XsimFence.dylib"), str(output / "sfb_fence_compat.o")], check=True)
    subprocess.run(link + ["-dylib", "-install_name", "@rpath/XsimUlock.dylib",
        "-o", str(output / "XsimUlock.dylib"), str(output / "ulock_compat.o")], check=True)
    framework = output / "IOSurface.framework"
    framework.joinpath("Versions/A").mkdir(parents=True, exist_ok=True)
    for relative, target in (("Versions/A/IOSurface", "../../../XsimIOSurface.dylib"),
                             ("IOSurface", "Versions/A/IOSurface")):
        path = framework / relative
        if not path.is_symlink():
            path.symlink_to(target)
    for name, entry in (("sfb-present-probe", "sfb_present_probe"), ("sfb-listener", "sfb_listener"),
                        ("sfb-client-probe", "sfb_client_probe")):
        subprocess.run(link + [str(output / "XsimIOSurface.dylib"),
            "-rpath", darwin_output,
            "-o", str(output / name), str(output / (entry + ".o")),
            str(output / "iosurface_export.o"), str(output / "bootstrap_legacy.o"),
            str(output / "bootstrap_host.o")], check=True)
    for name, entry in (("iosurface-remote-server", "iosurface_remote_server"),
                        ("iosurface-remote-probe", "iosurface_remote_probe")):
        subprocess.run(link + ["-framework", "IOKit", "-L" + str(sysroot / "usr/lib/system"), "-lxpc",
            str(output / "XsimIOSurface.dylib"), "-rpath", darwin_output,
            "-o", str(output / name), str(output / (entry + ".o")),
            str(output / "iosurface_export.o"), str(output / "bootstrap_legacy.o"),
            str(output / "bootstrap_host.o")], check=True)
    subprocess.run(["cmake", "-S", str(source), "-B", str(viewer_build), "-G", "Ninja",
                    *(["-DCMAKE_C_FLAGS=-O2", "-DCMAKE_CXX_FLAGS=-O2"] if os.environ.get("XSIM_OPTIMIZE") == "1" else [])], check=True)
    subprocess.run(["cmake", "--build", str(viewer_build)], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    parser.add_argument("--viewer-build", type=Path, default=ROOT / ".cache/native-display-build")
    parser.add_argument("--darwin-output", default="/Volumes/SystemRoot/workspace/.cache/native-display",
                        help="build output path as visible to Darling (dynamic-library rpath)")
    args = parser.parse_args()
    build(args.output.resolve(), args.sysroot.resolve(), args.viewer_build.resolve(), args.darwin_output)


if __name__ == "__main__":
    main()
