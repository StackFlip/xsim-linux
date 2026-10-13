#!/usr/bin/env python3
"""Stage a real Darwin Indigo handshake and original platform7 decoder check."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from build_apple_surface_probe import ROOT, RUNTIME, uuid_x86_64
from build_iosurface_host_bridge import verify

HID = ROOT / ".cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/Frameworks/SimulatorHID.framework/SimulatorHID"
DECODER_GATE = bytes.fromhex("554889e54157415641554154534881ecd80100004889fb")

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    args = parser.parse_args(); output = args.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    sysroot = args.sysroot.resolve()
    iokit = RUNTIME / "System/Library/Frameworks/IOKit.framework/IOKit"
    verify(HID, "61c8520fd96231dea5c480bcd7a4efc4", {0x5E3C: DECODER_GATE})
    verify(HID, "61c8520fd96231dea5c480bcd7a4efc4", {0x8240: bytes.fromhex("554889e54885ff744e8b0fb82c000000")})
    if uuid_x86_64(iokit) != "1bf481cdb4ff359bbeeee9ec17c6ef3c": raise ValueError("Unsupported original IOKit UUID")
    interfaces = {
        "libSystem": ("/usr/lib/libSystem.B.dylib", ["_NDR_record", "___bzero", "_dladdr", "_dlopen", "_dlsym", "_dlerror", "_printf", "_fflush", "_memset",
            "_mach_task_self_", "_task_get_special_port", "_mach_port_allocate", "_mach_port_deallocate", "_mach_port_destroy", "_mach_msg", "_mach_msg_destroy", "_mach_reply_port", "_strtol"]),
        "libobjc": ("/usr/lib/libobjc.A.dylib", ["_objc_autoreleasePoolPush", "_objc_autoreleasePoolPop"]),
        "CoreFoundation": ("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", ["_CFRelease"]),
    }
    stubs = output / "indigo-link-interfaces"; stubs.mkdir(exist_ok=True)
    for name, (install, symbols) in interfaces.items():
        (stubs / f"{name}.tbd").write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n" +
            f"install-name: '{install}'\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    commands = []
    for source in ("indigo_runtime_probe.c", "bootstrap_legacy.c"):
        command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
                   "-c", str(ROOT / "native/display" / source), "-o", str(output / (Path(source).stem + "_indigo_sim.o"))]
        subprocess.run(command, check=True); commands.append(command)
    sim = output / "indigo-runtime-probe-sim"
    command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5", "-o", str(sim),
               str(output / "indigo_runtime_probe_indigo_sim.o"), str(output / "bootstrap_legacy_indigo_sim.o"),
               *[str(stubs / f"{name}.tbd") for name in interfaces]]
    subprocess.run(command, check=True); commands.append(command)
    for source, extra in (("indigo_input_bridge.c", []), ("iosurface_export.c", ["-DXSIM_DYNAMIC_ONLY"]), ("bootstrap_legacy.c", []), ("bootstrap_host.c", [])):
        command = ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", *extra,
                   "-c", str(ROOT / "native/display" / source), "-o", str(output / (Path(source).stem + "_indigo.o"))]
        subprocess.run(command, check=True); commands.append(command)
    bridge = output / "indigo-input-bridge"
    command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0", "-syslibroot", str(sysroot),
               "-L" + str(sysroot / "usr/lib"), "-lSystem", "-o", str(bridge), str(output / "indigo_input_bridge_indigo.o"), str(output / "iosurface_export_indigo.o"), str(output / "bootstrap_legacy_indigo.o"), str(output / "bootstrap_host_indigo.o")]
    subprocess.run(command, check=True); commands.append(command)
    host = output / "indigo-host-probe"
    command = ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
               "-c", str(ROOT / "native/display/indigo_host_probe.c"), "-o", str(output / "indigo_host_probe.o")]
    subprocess.run(command, check=True); commands.append(command)
    sysroot = args.sysroot.resolve()
    command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0", "-syslibroot", str(sysroot),
               "-L" + str(sysroot / "usr/lib"), "-lSystem", "-o", str(host), str(output / "indigo_host_probe.o"), str(output / "bootstrap_legacy_indigo.o"), str(output / "bootstrap_host_indigo.o")]
    subprocess.run(command, check=True); commands.append(command)
    report = {"installed": False, "platform_id": 7, "host_service": "IndigoHIDRegistrationPort", "registration_header": {"size": 24, "bits": "0x1413", "remote": "real host service send right", "local": "real guest receive right with MAKE_SEND"},
        "images": {"SimulatorHID": {"path": str(HID), "intel_uuid": uuid_x86_64(HID), "sha256": hashlib.sha256(HID.read_bytes()).hexdigest()},
                   "IOKit": {"path": str(iokit), "intel_uuid": uuid_x86_64(iokit), "sha256": hashlib.sha256(iokit.read_bytes()).hexdigest()}},
        "decoder": {"offset": "0x5e3c", "gate": DECODER_GATE.hex(), "ABI": "one mutable160-byte Indigo record; returned retained original IOHIDEvent"},
        "wire": {"record_bytes": 160, "keyboard_bytes": 192, "single_finger_bytes": 352},
        "routing_targets": {"keyboard": 100, "main_screen_touch": 50, "original_target_selector": "SimulatorHID+0x8240; UUID/prologue checked"},
        "artifacts": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (sim, host, bridge)},
        "continuous_sender": {"artifact": str(bridge), "Qt_option": "--input-socket", "packet_size": 48, "input_magic": "0x494d5358", "version": 1},
        "actual_mach_transport_verified": False, "original_indigo_decoder_verified": False,
        "original_hid_system_registration_verified": False, "application_input_verified": False, "simulator_boot_verified": False,
        "commands": commands}
    (output / "indigo-probe-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"staged": True, "installed": False, "executable": str(sim), "host": str(host)}))

if __name__ == "__main__": main()
