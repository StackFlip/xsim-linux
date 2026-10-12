#!/usr/bin/env python3
"""Read Simulator launch jobs, profiles and bootstrap-related binary constants."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import plistlib
import re
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO
from tools.inventory_runtime_abi import metadata

SELECTED_JOBS = {"com.apple.SpringBoard", "com.apple.backboardd", "com.apple.runningboardd",
                 "com.apple.notifyd", "com.apple.cfprefsd.xpc.daemon",
                 "com.apple.cfprefsd.xpc.daemon.system", "com.apple.containermanagerd",
                 "com.apple.containermanagerd.system", "com.apple.mobile.installd",
                 "com.apple.distnoted.xpc.daemon", "com.apple.securityd"}
SELECTED_JOBS.add("com.apple.lsd")


def read_plist(path):
    data = path.read_bytes()
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(data).hexdigest(),
            "plist": plistlib.loads(data)}


def sections(image):
    result = []
    for kind, command, size in image.commands:
        if kind != 0x19:
            continue
        count = struct.unpack_from("<I", image.data, command + 64)[0]
        if count > (size - 72) // 80:
            raise ValueError("section table outside segment command")
        for index in range(count):
            at = command + 72 + index * 80
            name = image.data[at:at + 16].split(b"\0")[0].decode("ascii")
            address, length, offset = struct.unpack_from("<QQI", image.data, at + 32)
            if name in ("__cstring", "__cfstring", "__objc_selrefs"):
                if offset > len(image.data) or length > len(image.data) - offset:
                    raise ValueError("section outside file data")
                result.append({"name": name, "address": address, "offset": offset, "size": length})
    return result


def read_binary(path, output_dir):
    data = path.read_bytes()
    image = MachO(data)
    strings = {}
    for section in sections(image):
        if section["name"] != "__cstring":
            continue
        block = image.data[section["offset"]:section["offset"] + section["size"]]
        for match in re.finditer(rb"[^\0]+\0", block):
            try: value = match.group()[:-1].decode("utf-8")
            except UnicodeDecodeError: continue
            strings[section["address"] + match.start()] = value
    sha = hashlib.sha256(data).hexdigest()
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = output_dir / (sha[:12] + "-" + path.name + ".cstring.json")
    raw.write_text(json.dumps(strings, indent=2) + "\n")
    wanted = sorted({value for value in strings.values() if
                     re.match(r"^(SIMULATOR_|IPHONE_|IOS_SIMULATOR_|XPC_SIMULATOR_|CFFIXED_USER_HOME$|DYLD_ROOT_PATH$|HOME$|TMPDIR$)", value)
                     or value.startswith(("/private/var/", "/var/run", "/launchd_bootstrap", "com.apple.CoreSimulator.", "com.apple.IOSurface.Remote", "com.apple.xpc.launchd.simhost"))
                     or value in ("RootedSimulatorPath", "AuxiliaryBootstrapper", "AuxiliaryBootstrapperAllowDemand",
                                  "_NullBootstrapPort", "Self", "Child", "ChildDefaults", "Paths", "Bootstrap",
                                  "SimulatorRuntimeRoot", "SimulatorRootPath", "SimulatorUserPath")})
    return {"path": str(path.resolve()), "sha256": sha, "size": len(data),
            "architecture": "x86_64", "metadata": metadata(image),
            "bootstrap_constants": wanted, "raw_cstrings": str(raw)}


def method_constants(path, output_dir):
    """Resolve x86_64 RIP-relative CFString/selector references in CoreSimulator."""
    image = MachO.open(path)
    constants, selectors = {}, {}

    def cstring(address, length=None):
        # This supplied image uses DYLD_CHAINED_PTR_64_OFFSET and a zero VM
        # image base. Strip the chain's next bits from an unbound string pointer.
        try: offset = image.file_offset(address & ((1 << 36) - 1))
        except ValueError: return None
        if length is None:
            end = image.data.find(b"\0", offset)
            if end < 0: return None
            length = end - offset
        if length > len(image.data) - offset: return None
        try: return image.data[offset:offset + length].decode("utf-8")
        except UnicodeDecodeError: return None

    for section in sections(image):
        if section["name"] == "__cfstring":
            for at in range(0, section["size"] - 31, 32):
                _, _, chars, length = struct.unpack_from("<4Q", image.data, section["offset"] + at)
                value = cstring(chars, length)
                if value is not None: constants[section["address"] + at] = value
        elif section["name"] == "__objc_selrefs":
            for at in range(0, section["size"] - 7, 8):
                pointer = struct.unpack_from("<Q", image.data, section["offset"] + at)[0]
                value = cstring(pointer)
                if value is not None: selectors[section["address"] + at] = value
    results = {}
    methods = ["createLaunchdJobWithBinpref:enableCheckedAllocations:extraEnvironment:disabledJobs:error:",
               "environment", "ensureRequiredPathsWithError:", "launchDaemonsPaths",
               "portsToRegisterWithLaunchd",
               "createOverlayLaunchdPlistsFromFilesInDirectory:executableRoot:error:"]
    for method in methods:
        text = subprocess.run(["llvm-objdump-19", "--macho", "--arch=x86_64", "--disassemble",
                               "--dis-symname", f"-[SimDevice {method}]", str(path)],
                              capture_output=True, text=True, check=True).stdout
        raw = output_dir / ("CoreSimulator-" + method.replace(":", "_") + ".disassembly.txt")
        raw.write_text(text)
        records = []
        for line in text.splitlines():
            cells = line.split("\t")
            if len(cells) < 4: continue
            try: address = int(cells[0].strip().rstrip(":"), 16)
            except ValueError: continue
            displacement = re.search(r"(-?)0x([0-9a-f]+)\(%rip\)", line)
            if not displacement: continue
            delta = int(displacement[2], 16) * (-1 if displacement[1] else 1)
            target = address + len(cells[1].split()) + delta
            if target in constants:
                records.append({"instruction": hex(address), "kind": "CFString", "value": constants[target]})
            elif target in selectors:
                records.append({"instruction": hex(address), "kind": "selector", "value": selectors[target]})
        results[method] = {"disassembly": str(raw), "constants": records}
    return results


def inventory(runtime, core, output):
    jobs = []
    for relative in ("System/Library/LaunchDaemons", "System/Library/LaunchAgents",
                     "System/Library/LaunchAngels", "Developer/Library/LaunchDaemons"):
        for path in sorted((runtime / relative).glob("*.plist")):
            record = read_plist(path)
            record["runtime_path"] = str(path.relative_to(runtime))
            job = record["plist"]
            record["selected_for_bootstrap_analysis"] = job.get("Label") in SELECTED_JOBS
            program = job.get("Program") or (job.get("ProgramArguments") or [None])[0]
            record["executable"] = program
            record["executable_exists"] = bool(program and (runtime / program.lstrip("/")).is_file())
            jobs.append(record)
    profile = read_plist(runtime.parent / "profile.plist")
    paths = {"launchd_sim": runtime / "sbin/launchd_sim",
             "launchd_sim_trampoline": runtime / "sbin/launchd_sim_trampoline",
             "SpringBoard": runtime / "System/Library/CoreServices/SpringBoard.app/SpringBoard",
             "SpringBoardFramework": runtime / "System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard",
             "backboardd": runtime / "usr/libexec/backboardd",
             "runningboardd": runtime / "usr/libexec/runningboardd",
             "xpcproxy_sim": runtime / "usr/libexec/xpcproxy_sim",
             "IOSurface": runtime / "System/Library/Frameworks/IOSurface.framework/IOSurface",
             "BackBoardServices": runtime / "System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices",
             "FrontBoardServices": runtime / "System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices",
             "RunningBoardServices": runtime / "System/Library/PrivateFrameworks/RunningBoardServices.framework/RunningBoardServices",
             "CoreSimulator": core / "CoreSimulator",
             "SimRenderingServices": core / "Resources/SimRenderingServices.simdeviceio/Contents/MacOS/SimRenderingServices"}
    binaries = {name: read_binary(path, output.parent / "runtime-bootstrap-tools")
                for name, path in paths.items() if path.exists()}
    supplementary = [read_plist(path) for path in
                     [core / "Resources/Platforms/iphoneos/Library/LaunchDaemons/com.apple.CoreSimulator.bridge.plist",
                      core / "Resources/SimRenderingServices.simdeviceio/Contents/Info.plist",
                      core / "Resources/SimRenderingServices.simdeviceio/Contents/XPCServices/SimRenderServer.xpc/Contents/Info.plist",
                      core / "Resources/SimRenderingServices.simdeviceio/Contents/XPCServices/SimMetalHost.xpc/Contents/Info.plist"]
                     if path.exists()]
    services = {service: job["plist"]["Label"] for job in jobs
                for service in job["plist"].get("MachServices", {})}
    edges = []
    for name, binary in binaries.items():
        values = json.loads(Path(binary["raw_cstrings"]).read_text()).values()
        for value in set(values):
            if value in services:
                edges.append({"consumer_binary": name, "service_name": value,
                              "provider_job": services[value], "evidence": "exact __cstring match",
                              "required_at_startup_proven": False})
    return {"created_utc": datetime.now(timezone.utc).isoformat(), "boot_verified": False,
            "runtime_root": str(runtime.resolve()), "job_count": len(jobs), "jobs": jobs,
            "runtime_profile": profile, "coresimulator_resources": supplementary,
            "coresimulator_method_constants": method_constants(core / "CoreSimulator", output.parent / "runtime-bootstrap-tools"),
            "binaries": binaries, "service_string_edges": sorted(edges, key=lambda e: (e["consumer_binary"], e["service_name"])),
            "absent_selected_binaries": [name for name in paths if name not in binaries],
            "scope": "Static plist and x86_64 binary inventory; string matches do not prove startup requirements"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--coresimulator", type=Path,
                        default=Path(".cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A"))
    parser.add_argument("--output", type=Path, default=Path(".cache/evidence/runtime-bootstrap.json"))
    args = parser.parse_args()
    result = inventory(args.runtime_root, args.coresimulator, args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, default=str) + "\n")
    print(json.dumps({"jobs": result["job_count"], "binaries": list(result["binaries"]),
                      "service_string_edges": len(result["service_string_edges"]), "boot_verified": False}, indent=2))


if __name__ == "__main__":
    main()
