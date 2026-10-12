#!/usr/bin/env python3
"""Freeze verified providers and install them only in the owned xsim-display container."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from build_apple_surface_probe import ROOT, RUNTIME
from prepare_native_overlay import prepare

def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/large/display-native-provider-v1")
    parser.add_argument("--overlay", type=Path, default=ROOT / ".cache/large/display-native-overlay-v1")
    parser.add_argument("--provider", type=Path, default=ROOT / ".cache/native-kernel-workloop")
    parser.add_argument("--source-snapshot", type=Path, help="coherent frozen kernel/server/loader directory with snapshot.json")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-native-prefix-v1")
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    output, overlay, provider = args.output.resolve(), args.overlay.resolve(), args.provider.resolve()
    if not output.name.startswith("display-") or not overlay.name.startswith("display-") or not args.prefix.startswith("/mnt/DATA/xsim-linux-cache/display-"):
        raise ValueError("Display snapshots, overlays and prefixes must have independent display ownership")
    if output.exists() and any(output.iterdir()): raise ValueError("Snapshot destination must be empty")
    frozen_source = args.source_snapshot.resolve() if args.source_snapshot else None
    frozen_manifest = None
    if frozen_source:
        frozen_manifest = json.loads((frozen_source / "snapshot.json").read_text())
        if frozen_manifest.get("runtime_apple_files_modified") is not False:
            raise ValueError("Coherent source snapshot must preserve the original Apple runtime")
        provider = frozen_source
    manifest = json.loads((provider / "manifest.json").read_text())
    names = ("libsystem_kernel.dylib", "libsystem_pthread.dylib", "libsystem_platform.dylib", "libxsim_kernel.dylib", "libxsim_kernel_sim.dylib")
    sources = {name: provider / name for name in names}
    for name, path in sources.items():
        if digest(path) != manifest["artifacts"][name]["sha256"]: raise ValueError(f"Provider hash mismatch: {name}")
    sources.update({"dyld": frozen_source / "dyld" if frozen_source else ROOT / ".cache/native-adapter/dyld",
                    "darlingserver": frozen_source / "darlingserver" if frozen_source else ROOT / ".cache/large/native-server-build/server/darlingserver",
                    "libsystem_sim_kernel.dylib": frozen_source / "libsystem_sim_kernel.dylib" if frozen_source else ROOT / ".cache/native-sim-kernel/libsystem_sim_kernel.dylib"})
    if frozen_source:
        for name, path in sources.items():
            expected = frozen_manifest["files"][name]
            if not isinstance(expected, str) or digest(path) != expected:
                raise ValueError(f"Coherent source snapshot hash mismatch: {name}")
        if digest(provider / "manifest.json") != frozen_manifest["files"]["manifest.json"]:
            raise ValueError("Coherent provider manifest hash mismatch")
    output.mkdir(parents=True, exist_ok=True)
    provenance = {}
    for name, path in sources.items():
        target = output / name
        expected = digest(path); shutil.copy2(path, target)
        if name == "darlingserver":
            # Frozen source bundles may remove every mode bit except read.
            # Linux still requires execute permission for the installed server.
            target.chmod(0o555)
        if digest(target) != expected: raise ValueError(f"Source changed while freezing: {path}")
        provenance[name] = {"source": str(path), "snapshot": str(target), "sha256": expected}
    shutil.copy2(provider / "manifest.json", output / "provider-manifest.json")
    if frozen_source:
        shutil.copy2(frozen_source / "snapshot.json", output / "source-snapshot.json")
    mounted = Path("/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot")
    prepare(RUNTIME, overlay, mounted, output / "libxsim_kernel_sim.dylib", output / "libsystem_sim_kernel.dylib")
    commands = []
    if args.install:
        # These paths and the container are deliberately fixed. Never install
        # display components into the native kernel or bootstrap domains.
        commands.append(["docker", "stop", "--time", "10", "xsim-display"])
        commands += [["docker", "cp", str(output / name), "xsim-display:/usr/libexec/darling/usr/lib/system/" + name] for name in names[:4]]
        commands += [["docker", "cp", str(output / "dyld"), "xsim-display:/usr/libexec/darling/usr/lib/dyld"],
                     ["docker", "cp", str(output / "darlingserver"), "xsim-display:/usr/bin/darlingserver"],
                     ["docker", "start", "xsim-display"]]
        for command in commands: subprocess.run(command, check=True)
        expected_link = "mnt/DATA/xsim-linux-cache/runtime26-mount"
        current_link = subprocess.run(["docker", "exec", "xsim-display", "readlink", "/ios-mount"],capture_output=True,text=True)
        if current_link.returncode == 0:
            if current_link.stdout.strip() != expected_link:
                raise ValueError("Existing owned-container /ios-mount link has an unexpected target")
        else:
            command = ["docker", "exec", "--user", "root", "xsim-display", "ln", "-s", expected_link, "/ios-mount"]
            subprocess.run(command, check=True); commands.append(command)
    report = {"tool": "xsim-display-frozen-provider-v1", "container": "xsim-display", "installed": args.install,
              "prefix": args.prefix, "overlay": str(overlay), "source_manifest": str(provider / "manifest.json"),
              "coherent_source_snapshot": str(frozen_source / "snapshot.json") if frozen_source else None,
              "files": provenance, "commands": commands, "original_apple_input_verified": False, "simulator_boot_verified": False}
    (output / "snapshot.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"snapshot": str(output), "overlay": str(overlay), "installed": args.install}))

if __name__ == "__main__": main()
