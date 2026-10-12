#!/usr/bin/env python3
"""Stage an original platform7 CALayer/IOSurface/SFB component presentation."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from build_apple_surface_probe import ROOT, RUNTIME, uuid_x86_64

SFB = ROOT / ".cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/PrivateFrameworks/SimFramebuffer.framework/SimFramebuffer"

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    args = parser.parse_args()
    output = args.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    images = {"IOSurface": (RUNTIME / "System/Library/Frameworks/IOSurface.framework/IOSurface", "de6d901187273941ae180012fc708e0f"),
              "SimFramebuffer": (SFB, "2558e10ed0373bedabcdf81a7285e6c9"),
              "QuartzCore": (RUNTIME / "System/Library/Frameworks/QuartzCore.framework/QuartzCore", "cfc8fddc7c8a337e85119c201e360279"),
              "CoreGraphics": (RUNTIME / "System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", "da0e11a09ab03e0c9f9ae6170ff121fc")}
    provenance = {}
    for name, (path, expected) in images.items():
        actual = uuid_x86_64(path)
        if actual != expected: raise ValueError(f"Unsupported {name} UUID {actual}")
        provenance[name] = {"path": str(path), "intel_uuid": actual, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    declarations = {
        "libSystem": ("/usr/lib/libSystem.B.dylib", ["_NDR_record", "___bzero", "_dladdr", "_dlerror", "_dlopen", "_dlsym", "_fflush", "_printf",
            "_task_get_special_port", "_mach_task_self_", "_mach_port_deallocate", "_mach_port_destroy", "_mach_msg", "_mach_msg_destroy", "_mach_reply_port", "_mach_absolute_time", "_dispatch_time", "_memset",
            "_socket", "_connect", "_close", "_setsockopt", "_write", "___error", "_task_info", "_getpid", "_getuid", "_geteuid", "_getgid", "_getegid"]),
        "libobjc": ("/usr/lib/libobjc.A.dylib", ["_objc_autoreleasePoolPush", "_objc_autoreleasePoolPop", "_objc_msgSend", "_sel_registerName"]),
        "CoreFoundation": ("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", ["_CFNumberCreate", "_CFDictionaryCreate", "_CFStringCreateWithCString", "_CFRelease", "_CFShow", "_CFArrayGetCount", "_CFArrayGetValueAtIndex", "_kCFTypeDictionaryKeyCallBacks", "_kCFTypeDictionaryValueCallBacks", "_kCFBooleanTrue"]),
    }
    stubs = output / "runtime-sfb-link-interfaces"; stubs.mkdir(exist_ok=True)
    for name, (install, symbols) in declarations.items():
        (stubs / f"{name}.tbd").write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n" +
            f"install-name: '{install}'\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    commands = []
    for source in ("runtime_sfb_probe.c", "bootstrap_legacy.c"):
        command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
                   "-c", str(ROOT / "native/display" / source), "-o", str(output / (Path(source).stem + "_runtime_sim.o"))]
        subprocess.run(command, check=True); commands.append(command)
    executable = output / "runtime-sfb-probe-sim"
    command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5", "-o", str(executable),
               str(output / "runtime_sfb_probe_runtime_sim.o"), str(output / "bootstrap_legacy_runtime_sim.o"),
               *[str(stubs / f"{name}.tbd") for name in declarations]]
    subprocess.run(command, check=True); commands.append(command)
    report = {"installed": False, "platform_id": 7, "executable": str(executable), "executable_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
              "images": provenance, "host_services": ["com.apple.IOSurface.Remote", "com.apple.CoreSimulator.SimFramebufferServer"],
              "xpc_provider": "/usr/lib/system/libxpc.dylib", "connection": "real task bootstrap send right plus MIG404 for host service; original _SFBSetServerPort retains right",
              "rendering": "original CALayer renderInContext into original CGBitmapContext backed by original IOSurface; no diagnostic pixel writes",
              "color_space": "original CGColorSpaceCreateWithName(kCGColorSpaceSRGB); the component has no device profile",
              "readback": "16x16 opaque red layer with centered8x8 opaque blue layer; 256 pixel comparisons before presentation and independent Qt PNG check required",
              "fences": "original platform7 UseFences plus SFBSwapchainAcquireSurfaceFence", "normal_cleanup": True,
              "runtime_env": {"XSIM_IOSURFACE_HOST_BRIDGE": "1"}, "required_injections": ["XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib"],
              "link_interfaces": "build-only public API declarations; actual canonical Apple runtime binding must be verified",
              "original_calayer_pixels_verified": False, "original_platform7_sfb_verified": False,
              "springboard_pixels_verified": False, "simulator_boot_verified": False, "commands": commands}
    (output / "runtime-sfb-probe-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    # The independent bitmap component can execute before original remote
    # IOSurface allocation works. It uses original CALayer/CG pixel production
    # over ordinary caller-owned storage, with no substituted IOSurface object.
    for source in ("runtime_layer_probe.c", "iosurface_export.c"):
        command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-DXSIM_DYNAMIC_ONLY",
                   "-c", str(ROOT / "native/display" / source), "-o", str(output / (Path(source).stem + "_layer_sim.o"))]
        subprocess.run(command, check=True); commands.append(command)
    layer = output / "runtime-layer-probe-sim"
    command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5", "-o", str(layer),
               str(output / "runtime_layer_probe_layer_sim.o"), str(output / "iosurface_export_layer_sim.o"),
               str(stubs / "libSystem.tbd"), str(stubs / "libobjc.tbd")]
    subprocess.run(command, check=True); commands.append(command)
    (output / "runtime-layer-probe-manifest.json").write_text(json.dumps({
        "installed": False, "platform_id": 7, "executable": str(layer),
        "executable_sha256": hashlib.sha256(layer.read_bytes()).hexdigest(),
        "images": {name: provenance[name] for name in ("QuartzCore", "CoreGraphics")},
        "rendering": "original CALayer renderInContext into original CGBitmapContext over caller-owned ordinary storage",
        "color_space": "original CGColorSpaceCreateWithName(kCGColorSpaceSRGB); independent bitmap component has no device profile",
        "raw_pixel_writes": "zero initialization only; original CALayer produces the red/blue pixels",
        "display": "actual Darwin Unix socket to Qt; component diagnostic flag is set",
        "original_calayer_pixels_verified": False, "original_swcontext_pixels_verified": False,
        "original_iosurface_allocation_verified": False, "springboard_pixels_verified": False,
        "simulator_boot_verified": False, "commands": commands,
    }, indent=2) + "\n")
    command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
               "-c", str(ROOT / "native/display/audit_token_probe.c"), "-o", str(output / "audit_token_probe_sim.o")]
    subprocess.run(command, check=True)
    subprocess.run(["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5", "-o", str(output / "audit-token-probe-sim"),
                    str(output / "audit_token_probe_sim.o"), str(stubs / "libSystem.tbd")], check=True)
    print(json.dumps({"staged": True, "installed": False, "executable": str(executable)}))

if __name__ == "__main__": main()
