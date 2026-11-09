"""Offline IconServices configuration staging; never installs or launches."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib

from tools.prepare_simulator_bootstrap import regenerate_runtime_service

LABEL = "com.apple.iconservices.iconservicesagent"


def stage(configuration, ui_configuration, output):
    configuration, ui_configuration = Path(configuration), Path(ui_configuration)
    configs = [plistlib.loads((p / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
               for p in (configuration, ui_configuration)]
    names = [c["Self"].get("XPC_SIMULATOR_LAUNCHD_NAME") for c in configs]
    if not names[0] or names[0] != names[1]:
        raise ValueError("configurations must import into the same simulator namespace")
    manifest = json.loads((configuration / "manifest.json").read_text())
    source = Path(manifest["runtime_root"]) / "System/Library/LaunchDaemons" / (LABEL + ".plist")
    job = plistlib.loads(source.read_bytes())
    if (job.get("UserName") != "_iconservices" or
            job.get("MachServices") != {"com.apple.iconservices": True} or
            job.get("RunAtLoad") is not False or "LimitLoadToSessionType" in job):
        raise ValueError("original IconServices policy differs; review before staging")
    output = Path(output)
    # The helper deliberately preserves input bytes. Route the copied parent
    # and its import path to the new job directory, without changing job policy.
    bootstrap = configs[0]
    old_jobs = "/Volumes/SystemRoot" + str(configuration.absolute() / "jobs")
    new_jobs = "/Volumes/SystemRoot" + str(output.absolute() / "jobs")
    if bootstrap["Paths"] != [old_jobs]:
        raise ValueError("unexpected bootstrap import path")
    parent = plistlib.loads((configuration / "parent-job.plist").read_bytes())
    old_config = "/Volumes/SystemRoot" + str(configuration.absolute() / "launchd_bootstrap.plist")
    new_config = "/Volumes/SystemRoot" + str(output.absolute() / "launchd_bootstrap.plist")
    if parent["ProgramArguments"].count(old_config) != 1:
        raise ValueError("unexpected parent configuration argument")
    manifest = regenerate_runtime_service(configuration, output, LABEL, original_symlink=True)
    bootstrap["Paths"] = [new_jobs]
    parent["ProgramArguments"] = [new_config if v == old_config else v
                                  for v in parent["ProgramArguments"]]
    for name, value in (("launchd_bootstrap.plist", {"Bootstrap": bootstrap}),
                        ("parent-job.plist", parent)):
        path = output / name
        path.chmod(0o644)
        path.write_bytes(plistlib.dumps(value, sort_keys=False))
        manifest["generated_files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest["configuration"] = str(output.absolute())
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("configuration", type=Path)
    parser.add_argument("ui_configuration", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    manifest = stage(args.configuration, args.ui_configuration, args.output)
    print(json.dumps({"configuration": str(args.output), "label": LABEL,
                      "sha256": manifest["generated_files"]["jobs/" + LABEL + ".plist"]}))


if __name__ == "__main__":
    main()
