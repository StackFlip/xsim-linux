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

def host_launchd_sources(provider: Path, frozen_manifest: dict | None) -> dict[str, Path]:
    names = ("host-launchd", "host-launchd-provenance.json")
    declared = frozen_manifest.get("files", {}) if frozen_manifest else {}
    if not any(name in declared or (provider / name).exists() for name in names):
        return {}
    if not frozen_manifest or not all(name in declared for name in names):
        raise ValueError("Host launchd requires a frozen payload and provenance pair")
    for name in names:
        path = provider / name
        if not path.is_file() or path.stat().st_mode & 0o222 or digest(path) != declared[name]:
            raise ValueError(f"Invalid frozen host launchd artifact: {name}")
    provenance = json.loads((provider / names[1]).read_text())
    if (provenance.get("host_launchd_sha256") != declared[names[0]] or
        provenance.get("source_commit") != "e947f0d5a3c6bba27e3631d9bf0da2a9840e6894" or
        provenance.get("capabilities", {}).get("importance_watch") is not False):
        raise ValueError("Host launchd capability/provenance mismatch")
    return {name: provider / name for name in names}

def loader_sources(provider: Path, frozen_manifest: dict | None) -> dict[str, Path]:
    names = ("mldr", "mldr-provenance.json")
    declared = frozen_manifest.get("files", {}) if frozen_manifest else {}
    if not any(name in declared or (provider / name).exists() for name in names):
        return {}
    if not frozen_manifest or not all(name in declared for name in names):
        raise ValueError("Loader requires a frozen payload and provenance pair")
    for name in names:
        path = provider / name
        if not path.is_file() or path.stat().st_mode & 0o222 or digest(path) != declared[name]:
            raise ValueError(f"Invalid frozen loader artifact: {name}")
    provenance = json.loads((provider / names[1]).read_text())
    if provenance.get("mldr_sha256") != declared["mldr"]:
        raise ValueError("Loader provenance hash mismatch")
    return {name: provider / name for name in names}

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
    host_sources = host_launchd_sources(provider, frozen_manifest)
    mldr_sources = loader_sources(provider, frozen_manifest)
    names = ("libsystem_kernel.dylib", "libsystem_pthread.dylib", "libsystem_platform.dylib", "libxsim_kernel.dylib", "libxsim_kernel_sim.dylib")
    sources = {name: provider / name for name in names}
    for name, path in sources.items():
        if digest(path) != manifest["artifacts"][name]["sha256"]: raise ValueError(f"Provider hash mismatch: {name}")
    sources.update({"dyld": frozen_source / "dyld" if frozen_source else ROOT / ".cache/native-adapter/dyld",
                    "darlingserver": frozen_source / "darlingserver" if frozen_source else ROOT / ".cache/large/native-server-build/server/darlingserver",
                    "libsystem_sim_kernel.dylib": frozen_source / "libsystem_sim_kernel.dylib" if frozen_source else ROOT / ".cache/native-sim-kernel/libsystem_sim_kernel.dylib"})
    sources.update(host_sources)
    sources.update(mldr_sources)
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
        if name in ("darlingserver", "host-launchd", "mldr"):
            # Frozen source bundles may remove every mode bit except read.
            # Linux still requires execute permission for the installed server.
            target.chmod(0o555)
        if digest(target) != expected: raise ValueError(f"Source changed while freezing: {path}")
        provenance[name] = {"source": str(path), "snapshot": str(target), "sha256": expected}
    shutil.copy2(provider / "manifest.json", output / "provider-manifest.json")
    if frozen_source:
        shutil.copy2(frozen_source / "snapshot.json", output / "source-snapshot.json")
    mounted = Path("/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot")
    prepare(RUNTIME, overlay, mounted, output / "libxsim_kernel_sim.dylib", output / "libsystem_sim_kernel.dylib")
    commands = []
    if args.install:
        # These paths and the container are deliberately fixed. Never install
        # display components into the native kernel or bootstrap domains.
        commands.append(["docker", "stop", "--time", "10", "xsim-display"])
        commands += [["docker", "cp", str(output / name), "xsim-display:/usr/libexec/darling/usr/lib/system/" + name] for name in names[:4]]
        if host_sources:
            commands.append(["docker", "cp", str(output / "host-launchd"), "xsim-display:/usr/libexec/darling/sbin/launchd"])
        if mldr_sources:
            commands.append(["docker", "cp", str(output / "mldr"), "xsim-display:/usr/libexec/darling/usr/libexec/darling/mldr"])
        commands += [["docker", "cp", str(output / "dyld"), "xsim-display:/usr/libexec/darling/usr/lib/dyld"],
                     ["docker", "cp", str(output / "darlingserver"), "xsim-display:/usr/bin/darlingserver"],
                     ["docker", "start", "xsim-display"]]
        for command in commands: subprocess.run(command, check=True)
        if host_sources:
            command = ["docker", "exec", "xsim-display", "sha256sum", "/usr/libexec/darling/sbin/launchd"]
            check = subprocess.run(command, capture_output=True, text=True, check=True)
            commands.append(command)
            if check.stdout.split()[0] != provenance["host-launchd"]["sha256"]:
                raise ValueError("Installed host launchd differs from frozen payload")
        expected_link = "ios-mount-root"
        current_link = subprocess.run(["docker", "exec", "xsim-display", "readlink", "/ios-mount"],capture_output=True,text=True)
        if current_link.returncode == 0:
            if current_link.stdout.strip() not in (expected_link, "mnt/DATA/xsim-linux-cache/runtime26-mount"):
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
