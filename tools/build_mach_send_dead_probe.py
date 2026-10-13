#!/usr/bin/env python3
"""Stage a platform-7 diagnostic for the original send-dead fence boundary."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from build_apple_surface_probe import ROOT, RUNTIME, uuid_x86_64


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    image = RUNTIME / "usr/lib/system/libdispatch.dylib"
    uuid = uuid_x86_64(image)
    if uuid != "8948e8b2e9bf3980a7bff8ce51b8768d":
        raise ValueError(f"Unsupported original libdispatch UUID {uuid}")
    symbols = ["_mach_task_self_", "_mach_port_allocate", "_mach_port_insert_right", "_mach_port_mod_refs",
               "_mach_port_type", "_mach_port_request_notification", "_mach_port_deallocate", "_mach_port_destroy",
               "_mach_msg", "_mach_msg_destroy", "__dispatch_source_type_mach_send", "_dispatch_source_create",
               "_dispatch_source_set_registration_handler", "_dispatch_source_set_event_handler", "_dispatch_queue_create",
               "_dispatch_source_set_cancel_handler", "_dispatch_source_cancel", "_dispatch_activate",
               "_dispatch_source_get_data", "_dispatch_semaphore_create", "_dispatch_semaphore_signal",
               "_dispatch_semaphore_wait", "_dispatch_time", "_dispatch_release", "_strcmp", "_printf", "_fflush", "_memset", "_dladdr", "_getenv", "_strtol",
               "__NSConcreteStackBlock", "__Block_object_assign", "__Block_object_dispose"]
    stub = output / "libSystem.tbd"
    stub.write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"
                    "install-name: '/usr/lib/libSystem.B.dylib'\nexports:\n"
                    "  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    source = ROOT / "native/display/mach_send_dead_probe.c"
    executable = output / "mach-send-dead-probe-sim"
    commands = [
        ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra",
         "-Werror", "-fno-stack-protector", "-fblocks", "-c", str(source), "-o", str(output / "probe.o")],
        ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5", "-o",
         str(executable), str(output / "probe.o"), str(stub)],
    ]
    records = []
    for command in commands:
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append({"command": command, "exit_code": result.returncode, "stdout": result.stdout,
                        "stderr": result.stderr, "elapsed_seconds": time.monotonic() - started})
        if result.returncode:
            raise RuntimeError(result.stderr)
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {"platform_id": 7, "installed": False, "executable": str(executable),
                "executable_sha256": sha(executable), "source": str(source), "source_sha256": sha(source),
                "original_libdispatch": {"path": str(image), "uuid": uuid, "sha256": sha(image)},
                "modes": ["--raw", "--raw-send-possible", "--dispatch", "--dispatch-serial",
                          "--dispatch-immediate", "--dispatch-transfer"], "records": records,
                "callback_deadline": "XSIM_SEND_DEAD_TIMEOUT_MS=1..60000; default2000 matches original SFB component; longer diagnostic bounds do not change the original SFB API deadline",
                "original_sfb_fence_verified": False, "simulator_boot_verified": False}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"staged": True, "executable": str(executable)}))


if __name__ == "__main__":
    main()
