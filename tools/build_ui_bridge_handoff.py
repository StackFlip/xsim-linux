#!/usr/bin/env python3
"""Build and freeze the backboardd-ready display host-bridge handoff.

The frozen directory holds the Darling host processes (Qt receiver, IOSurface
remote server, SFB listener, Indigo bridges, managed launcher), the platform-7
adapters injected into original UI jobs, the single platform-7 verification
probe, a manifest naming the exact environment and injection each staged UI job
needs, and the sources/build records. Every payload is hashed into snapshot.json
and set read-only. Nothing here installs into any container or edits Apple files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from build_apple_surface_probe import ROOT, RUNTIME
from build_indigo_probe import HID
from build_runtime_sfb_probe import SFB
from run_simulator_bootstrap import verify_snapshot
from verify_display_provenance import frozen
from verify_native_display import APPLE, guest
from sfb_mode_configuration import load_mode_configuration, mode_arguments
import build_native_display

LARGE = Path("/mnt/DATA/xsim-linux-cache")
HOST_FILES = ("xsim-display", "iosurface-remote-server", "sfb-listener", "indigo-input-bridge", "indigo-host-probe",
              "launchctl-context", "bootstrap-context-exec", "XsimIOSurface.dylib", "XsimLog.dylib", "XsimWeakMap.dylib",
              "XsimFence.dylib", "XsimUlock.dylib", "XsimXPCShmem.dylib", "XsimXPCStringWire.dylib")
PLATFORM7_FILES = ("XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimHIDHostSim.dylib",
                   "XsimCASoftwareSim.dylib", "XsimRuntimeHostInitSim.dylib", "ui-bridge-probe-sim")
SOURCES = ("ui_bridge_probe.c", "bootstrap_legacy.c", "bootstrap_legacy.h", "bootstrap_host.c", "apple_image.h",
           "iosurface_export.c", "iosurface_export.h", "protocol.h", "input_protocol.h", "indigo_wire.h", "frame_sha256.h",
           "sfb_listener.c", "iosurface_remote_server.c", "indigo_input_bridge.c", "indigo_host_probe.c",
           "bootstrap_managed_launch.c", "bootstrap_context_exec_probe.c", "iosurface_host_compat.c",
           "iosurface_host_compat.h", "hid_host_compat.c", "hid_host_compat.h", "ca_software_compat.c",
           "runtime_host_init.c", "xpc_abi.h", "iosurface_cpu.m", "iosurface_cpu.h", "apple_log_compat.c",
           "weak_map_compat.m", "sfb_fence_compat.c", "ulock_compat.c", "viewer.cpp", "CMakeLists.txt")
TOOLS = ("build_ui_bridge_handoff.py", "build_native_display.py", "build_indigo_probe.py", "build_iosurface_host_bridge.py",
         "build_indigo_system_probe.py", "build_ca_software.py", "build_native_xpc_shmem.py", "build_runtime_host_init.py",
         "verify_ui_bridge_handoff.py", "sfb_mode_configuration.py")
PROBE_SYMBOLS = {
    "libSystem": ("/usr/lib/libSystem.B.dylib", [
        "_NDR_record", "___bzero", "_dladdr", "_dlerror", "_dlopen", "_dlsym", "_fflush", "_printf", "_getenv", "_getpid",
        "_getuid", "_geteuid", "_usleep", "_exit", "_task_get_special_port", "_mach_task_self_", "_mach_port_deallocate",
        "_mach_port_destroy", "_mach_port_mod_refs", "_mach_msg", "_mach_msg_destroy", "_mach_reply_port",
        "_mach_absolute_time", "_dispatch_time", "_memset", "_bootstrap_look_up", "_pthread_main_np", "_pthread_self",
        "_pthread_mach_thread_np"]),
    "libobjc": ("/usr/lib/libobjc.A.dylib", ["_objc_autoreleasePoolPush", "_objc_autoreleasePoolPop", "_objc_msgSend", "_sel_registerName"]),
    "CoreFoundation": ("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", [
        "_CFNumberCreate", "_CFDictionaryCreate", "_CFStringCreateWithCString", "_CFRelease", "_CFRetain", "_CFShow",
        "_CFArrayGetCount", "_CFArrayGetValueAtIndex", "_kCFTypeDictionaryKeyCallBacks", "_kCFTypeDictionaryValueCallBacks",
        "_kCFBooleanTrue", "_kCFRunLoopDefaultMode", "_CFRunLoopRunInMode", "_CFRunLoopGetMain", "_CFRunLoopStop"]),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(records: list, command: list[str], cwd: Path | None = None) -> None:
    started = time.monotonic()
    result = subprocess.run([str(c) for c in command], capture_output=True, text=True, cwd=cwd)
    records.append({"command": [str(c) for c in command], "exit_code": result.returncode, "stdout": result.stdout[-4000:],
                    "stderr": result.stderr[-4000:], "elapsed_seconds": time.monotonic() - started})
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed ({result.returncode}): {result.stderr[-2000:]}")


def tbd(directory: Path, declarations: dict) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    stubs = []
    for name, (install, symbols) in declarations.items():
        stub = directory / f"{name}.tbd"
        stub.write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"
                        f"install-name: '{install}'\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ "
                        + ", ".join(symbols) + " ]\n...\n")
        stubs.append(stub)
    return stubs


def job_manifest(output: Path, string_wire_snapshot: dict, host_mode_configuration: dict) -> dict:
    """Exact environment and injection each staged UI job and host process needs."""
    d = guest(output)
    p7 = [f"{d}/{name}" for name in ("XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimHIDHostSim.dylib",
                                     "XsimRuntimeHostInitSim.dylib", "XsimCASoftwareSim.dylib")]
    probe_inserts = [f"{d}/{name}" for name in ("XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib",
                                                 "XsimHIDHostSim.dylib", "XsimCASoftwareSim.dylib")]
    host_env = {"XSIM_HOST_BOOTSTRAP_CONTEXT": "inherited", "DYLD_FORCE_FLAT_NAMESPACE": "1", "DYLD_FRAMEWORK_PATH": d}
    ui_env = {
        "SIMULATOR_FRAMEBUFFER_FRAMEWORK": guest(SFB),
        "SIMULATOR_HID_SYSTEM_MANAGER": guest(HID.parent),
        "XSIM_IOSURFACE_HOST_BRIDGE": "1",
        "XSIM_CA_SOFTWARE_RENDERER": "1",
        "XSIM_RUNTIME_HOST_INIT": "1",
        "DYLD_INSERT_LIBRARIES": ":".join(p7),
    }
    return {
        "handoff": "display-ui-bridge-handoff-v1",
        "purpose": "backboardd-ready host bridge: host services in the Darling parent domain plus platform-7 adapters for original UI jobs",
        "host_mode_configuration": host_mode_configuration,
        "host_processes_in_order": [
            {"name": "xsim-display", "side": "linux", "command": [str(output / "xsim-display"), "--socket", "<linux frame socket>",
                                                               "--input-socket", "<linux input socket>", "--save-frame", "<png>", "--report", "<json>"],
             "note": "Darwin processes reach the sockets through /Volumes/SystemRoot; Darwin Unix socket paths must stay under 104 bytes"},
            {"name": "iosurface-remote-server", "side": "darwin-host", "launcher": f"{d}/launchctl-context submit -l <label> -o <log> -e <log> -- /usr/bin/env ...",
             "environment": {**host_env, "XSIM_HOST_XPC_STRING_WIRE": "1",
                             "DYLD_INSERT_LIBRARIES": f"{d}/XsimUlock.dylib:{d}/XsimXPCShmem.dylib:{d}/XsimXPCStringWire.dylib"},
             "arguments": [f"{d}/iosurface-remote-server", "--service", "com.apple.IOSurface.Remote"],
             "ready_marker": "IOSurface.Remote ready"},
            {"name": "sfb-listener", "side": "darwin-host",
             "environment": {**host_env, "SIMULATOR_FRAMEBUFFER_FRAMEWORK": "1",
                             "DYLD_INSERT_LIBRARIES": f"{d}/XsimLog.dylib:{d}/XsimWeakMap.dylib:{d}/XsimFence.dylib:{d}/XsimUlock.dylib"},
             "arguments": [f"{d}/sfb-listener", "com.apple.CoreSimulator.SimFramebufferServer", "<darwin frame socket>", "--runtime",
                           *mode_arguments(host_mode_configuration), "--apple-library", guest(APPLE), "--trace-origin", "1"],
             "ready_marker": "presentation listener ready"},
            {"name": "indigo-host-probe", "side": "darwin-host", "when": "verification probe only; finite: waits for one registration, sends keyboard down/up and one digitizer event, exits",
             "environment": host_env, "arguments": [f"{d}/indigo-host-probe"], "ready_marker": "registration listener ready",
             "note": "launchctl-context submit restarts an exited job and the restarted instance re-registers IndigoHIDRegistrationPort; remove this label (remove reports ENOENT yet terminates the job) and wait for process absence before submitting indigo-input-bridge"},
            {"name": "indigo-input-bridge", "side": "darwin-host", "when": "production backboardd stage, after the indigo-host-probe label is removed and absent (only one IndigoHIDRegistrationPort registration can be active; a second bootstrap_register fails and the bridge exits 3 silently)",
             "environment": host_env, "arguments": [f"{d}/indigo-input-bridge", "<darwin input socket>"],
             "ready_marker": "Continuous Indigo registration listener ready"},
        ],
        "parent_endpoint": {"name": "com.apple.CoreSimulator.host.bootstrap_port",
                            "owner": "bootstrap registers the actual per-user host context (the context the managed hosts registered into) into the launchd_sim child domain",
                            "consumers": "XsimRuntimeHostInitSim constructor and the probe's default child mode look it up with public bootstrap_look_up"},
        "ui_jobs": {
            "com.apple.backboardd": {"environment": ui_env, "insert_order": p7,
                                     "contract": "constructor configures IOSurface/HID adapters with the parent right and pre-seeds _SFBSetServerPort once before original main; failure exits 78 before main"},
            "com.apple.SpringBoard": {"environment": {k: v for k, v in ui_env.items() if k not in ("SIMULATOR_HID_SYSTEM_MANAGER",)},
                                      "insert_order": p7, "contract": "same adapters; SpringBoard renders through backboardd's CARenderServer, the IOSurface/SFB adapters cover its own IOSurface use"},
        },
        "verification_probe": {
            "executable": f"{d}/ui-bridge-probe-sim",
            "stages": ["software renderer selection (checked CAMetalContextCreate returns null)",
                       "SimFramebufferServer lookup (public route reported, parent-legacy route required) and one original CALayer/IOSurface presentation with reuse fence",
                       "IOSurface.Remote sim-to-host XPC allocation (original IOSurfaceCreate through the inserted adapter)",
                       "Indigo registration through original SimulatorClient/SimulatorHID and three injected events reaching the original IOHIDEventSystem callback (mask 7)"],
            "child_domain_command": {"argv": [f"{d}/ui-bridge-probe-sim"],
                                     "environment": {**{k: v for k, v in ui_env.items() if k != "XSIM_RUNTIME_HOST_INIT"},
                                                     "DYLD_INSERT_LIBRARIES": ":".join(probe_inserts)},
                                     "plus_staged_job_environment": "DYLD_ROOT_PATH, IPHONE_SIMULATOR_ROOT, SIMULATOR_ROOT, HOME, CFFIXED_USER_HOME, SIMULATOR_SHARED_RESOURCES_DIRECTORY, IPHONE_SHARED_RESOURCES_DIRECTORY, TMPDIR as staged for the UI jobs",
                                     "optional": "add XSIM_RUNTIME_HOST_INIT=1 and XsimRuntimeHostInitSim.dylib (fourth insert) to verify the constructor route; the probe then skips its own adapter configuration",
                                     "hid_close": "IOHIDEventSystemClose is skipped unless XSIM_UI_BRIDGE_HID_CLOSE=1 (measured close fault, see native-display-progress.md)"},
            "standalone_command": "see acceptance_evidence verification.json: bootstrap-context-exec <overlay> <device> <inserts> ui-bridge-probe-sim --parent-host-domain",
            "pass": "exit 0 and final line 'ui_bridge result software_renderer=1 sfb_presentation=1 iosurface_remote=1 indigo_hid=1 ... passed=1'",
            "exit_codes": {"0": "all stages passed", "2": "usage", "3": "no task bootstrap port", "4": "parent host right unavailable", "5": "a stage failed (see stage lines)"},
        },
        "string_wire": {"source_snapshot": str(LARGE / "display-host-string-wire-v1/snapshot.json"),
                        "source_snapshot_sha256": string_wire_snapshot["sha256"], "file_sha256": string_wire_snapshot["file"]},
        "acceptance_evidence": ".cache/evidence/display-ui-bridge-handoff-v1/verification.json",
        "not_claimed": ["Simulator boot", "SpringBoard frame", "rendered iOS app", "GUI", "application input", "backboardd startup"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=LARGE / "display-ui-bridge-handoff-v1")
    parser.add_argument("--build", type=Path, default=LARGE / "display-ui-bridge-build-v1")
    parser.add_argument("--viewer-build", type=Path, default=LARGE / "display-ui-bridge-viewer-build-v1")
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    parser.add_argument("--string-wire", type=Path, default=LARGE / "display-host-string-wire-v1")
    parser.add_argument("--host-mode-configuration", type=Path, required=True,
                        help="Original selected-profile geometry and same-backend measured Qt refresh JSON")
    args = parser.parse_args()
    host_mode_configuration = load_mode_configuration(args.host_mode_configuration)
    output, build, viewer_build, sysroot = (getattr(args, n).resolve() for n in ("output", "build", "viewer_build", "sysroot"))
    for path in (output, build, viewer_build):
        if not path.is_relative_to(LARGE) or not path.name.startswith("display-"):
            raise ValueError(f"Display handoff artifacts belong under {LARGE} with display ownership: {path}")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty handoff destination")
    if build.exists() and any(build.iterdir()):
        raise ValueError("Use a new empty build directory")
    started = time.monotonic()
    # The string-wire kit predates the shared verifier's key; it declares
    # original_apple_files_modified=false and is checked by the display verifier.
    wire_manifest = frozen(args.string_wire.resolve() / "snapshot.json")
    if wire_manifest.get("original_apple_files_modified") is not False:
        raise ValueError("String-wire kit must preserve the original Apple runtime")
    wire = args.string_wire.resolve() / "XsimXPCStringWire.dylib"
    string_wire = {"sha256": sha256(args.string_wire.resolve() / "snapshot.json"), "file": wire_manifest["files"]["XsimXPCStringWire.dylib"]}
    output.mkdir(parents=True); build.mkdir(parents=True)
    darwin_output = guest(output)
    records: list = []
    tools = ROOT / "tools"
    env = dict(os.environ, PYTHONPATH=str(tools))
    # 1. Host processes and host dylibs; the Qt receiver through CMake.
    step = time.monotonic()
    build_native_display.build(build, sysroot, viewer_build, darwin_output)
    records.append({"command": ["build_native_display.build", str(build), str(sysroot), str(viewer_build), darwin_output],
                    "exit_code": 0, "elapsed_seconds": time.monotonic() - step})
    # 2. Indigo host probe and continuous bridge; 3-6. platform-7 adapters.
    for script, extra in (("build_indigo_probe.py", []), ("build_iosurface_host_bridge.py", []),
                          ("build_indigo_system_probe.py", []), ("build_ca_software.py", []),
                          ("build_native_xpc_shmem.py", ["--simulator-root", RUNTIME, "--darwin-output", darwin_output])):
        run(records, [sys.executable, tools / script, "--output", build, *extra], cwd=tools)
    run(records, [sys.executable, tools / "build_runtime_host_init.py", "--output", build / "host-init"], cwd=tools)
    # 7. Per-user context exec helper (Darling host target).
    for source in ("bootstrap_context_exec_probe.c", "bootstrap_legacy.c"):
        run(records, ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror",
                      "-fno-stack-protector", "-c", ROOT / "native/display" / source, "-o", build / (Path(source).stem + "_ctx.o")])
    run(records, ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0", "-syslibroot", sysroot,
                  "-L" + str(sysroot / "usr/lib"), "-lSystem", "-o", build / "bootstrap-context-exec",
                  build / "bootstrap_context_exec_probe_ctx.o", build / "bootstrap_legacy_ctx.o"])
    # 8. The single platform-7 verification probe.
    stubs = tbd(build / "ui-bridge-link-interfaces", PROBE_SYMBOLS)
    for source in ("ui_bridge_probe.c", "bootstrap_legacy.c"):
        run(records, ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra",
                      "-Werror", "-fno-stack-protector", "-c", ROOT / "native/display" / source,
                      "-o", build / (Path(source).stem + "_ui_bridge_sim.o")])
    run(records, ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5", "-o", build / "ui-bridge-probe-sim",
                  build / "ui_bridge_probe_ui_bridge_sim.o", build / "bootstrap_legacy_ui_bridge_sim.o", *stubs])
    # 9. Assemble the handoff.
    sources_from = {name: build / name for name in HOST_FILES + PLATFORM7_FILES}
    sources_from["xsim-display"] = viewer_build / "xsim-display"
    sources_from["XsimXPCStringWire.dylib"] = wire
    sources_from["XsimRuntimeHostInitSim.dylib"] = build / "host-init/XsimRuntimeHostInitSim.dylib"
    for name, path in sources_from.items():
        shutil.copy2(path, output / name)
    if sha256(output / "XsimXPCStringWire.dylib") != string_wire["file"]:
        raise ValueError("Frozen string-wire bytes changed while copying")
    manifests = output / "build-manifests"; manifests.mkdir()
    for name in ("indigo-probe-manifest.json", "iosurface-host-manifest.json", "indigo-system-probe-manifest.json",
                 "ca-software-manifest.json", "manifest.json"):
        shutil.copy2(build / name, manifests / name)
    shutil.copy2(build / "host-init/manifest.json", manifests / "runtime-host-init-manifest.json")
    (output / "sources").mkdir(); (output / "sources/tools").mkdir()
    for name in SOURCES:
        shutil.copy2(ROOT / "native/display" / name, output / "sources" / name)
    for name in TOOLS:
        shutil.copy2(tools / name, output / "sources/tools" / name)
    framework = output / "IOSurface.framework"
    (framework / "Versions/A").mkdir(parents=True)
    (framework / "Versions/A/IOSurface").symlink_to("../../../XsimIOSurface.dylib")
    (framework / "IOSurface").symlink_to("Versions/A/IOSurface")
    shutil.copyfile(args.host_mode_configuration, output / "host-mode-configuration.json")
    manifest = job_manifest(output, string_wire, host_mode_configuration)
    manifest["build_records"] = records
    manifest["source_sha256"] = {f"native/display/{n}": sha256(ROOT / "native/display" / n) for n in SOURCES}
    manifest["tool_sha256"] = {f"tools/{n}": sha256(tools / n) for n in TOOLS}
    manifest["original_images"] = {name: {"path": str(path), "sha256": sha256(path)} for name, path in
                                   (("platform7_SimFramebuffer", SFB), ("host_SimFramebuffer", APPLE), ("SimulatorHID", HID),
                                    ("IOSurface", RUNTIME / "System/Library/Frameworks/IOSurface.framework/IOSurface"),
                                    ("QuartzCore", RUNTIME / "System/Library/Frameworks/QuartzCore.framework/QuartzCore"),
                                    ("IOKit", RUNTIME / "System/Library/Frameworks/IOKit.framework/IOKit"),
                                    ("SimulatorClient", RUNTIME / "System/Library/PrivateFrameworks/SimulatorClient.framework/SimulatorClient"),
                                    ("libxpc", RUNTIME / "usr/lib/system/libxpc.dylib"))}
    manifest["elapsed_seconds"] = time.monotonic() - started
    (output / "ui-bridge-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    # 10. Freeze.
    files = {}
    for path in sorted(p for p in output.rglob("*") if p.is_file() and not p.is_symlink()):
        mode = 0o555 if path.stat().st_mode & 0o111 else 0o444
        path.chmod(mode)
        files[str(path.relative_to(output))] = sha256(path)
    snapshot = {"owner": "display", "frozen": True, "runtime_apple_files_modified": False,
                "handoff": "display-ui-bridge-handoff-v1",
                "scope": "Backboardd-ready host bridge: host services, platform-7 adapters, UI job manifest and the platform-7 verification probe. Component packaging only; runtime acceptance is recorded separately.",
                "manifest": "ui-bridge-manifest.json",
                "symlinks": {"IOSurface.framework/IOSurface": "Versions/A/IOSurface",
                             "IOSurface.framework/Versions/A/IOSurface": "../../../XsimIOSurface.dylib"},
                "string_wire_source_snapshot_sha256": string_wire["sha256"],
                "files": files, "simulator_boot_verified": False, "springboard_frame_verified": False}
    snapshot_path = output / "snapshot.json"
    snapshot_path.write_text(json.dumps(snapshot, indent=2) + "\n")
    snapshot_path.chmod(0o444)
    verify_snapshot(output)
    print(json.dumps({"handoff": str(output), "snapshot_sha256": sha256(snapshot_path), "files": len(files),
                      "elapsed_seconds": time.monotonic() - started}))


if __name__ == "__main__":
    main()
