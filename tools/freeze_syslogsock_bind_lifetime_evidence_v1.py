#!/usr/bin/env python3
"""Freeze the measured system-logger socket bind-lifetime diagnostic as a
read-only evidence snapshot (no provider change, no Apple byte modified).

Collects the probe source, both round drivers, the three retained attempt
records (attempt-1 path-resolution failure, attempt-2 case matrix, round-3
root-visible discrimination), the mount-namespace comparison, and the
measured contract summary with XNU/Darling citations. Payloads are copied,
hashed, set read-only and verified with tools/verify_snapshot.py."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "tools")
from run_simulator_bootstrap import sha256  # noqa: E402

SNAPSHOT = Path(".cache/large/native-syslogsock-bind-lifetime-evidence-v1")
FILES = {
    "syslogsock_lifetime_probe.c":
        Path("native/syslogsock_lifetime_probe.c"),
    "probe_syslogsock_bind_lifetime.py":
        Path("tools/probe_syslogsock_bind_lifetime.py"),
    "probe_syslogsock_bind_lifetime_round3.py":
        Path("tools/probe_syslogsock_bind_lifetime_round3.py"),
    "attempt-1-commands.json":
        Path(".cache/evidence/native-syslogsock-bind-lifetime-v1/"
             "attempt-1/commands.json"),
    "attempt-2-commands.json":
        Path(".cache/evidence/native-syslogsock-bind-lifetime-v1/"
             "commands.json"),
    "round-3-commands.json":
        Path(".cache/evidence/native-syslogsock-bind-lifetime-v1/"
             "round-3/commands.json"),
    "mount-namespace-comparison.txt":
        Path("/mnt/DATA/xsim-linux-cache/"
             "mount-namespace-comparison-syslogsock-v1.txt"),
    "summary.md": None,  # written below before hashing
}


def main():
    manifest = {
        "kind": "system-logger-bind-lifetime-diagnostic-evidence",
        "runtime_apple_files_modified": False,
        "original_apple_files_modified": False,
        "container": "xsim-native",
        "prefix": "/mnt/DATA/xsim-linux-cache/native-mach-lifetime-v44-prefix",
        "overlay": "/mnt/DATA/xsim-linux-cache/ios26-mach-lifetime-v44-overlay",
        "server_pid": 128,
        "server_starttime_ticks": 1708377,
        "server_executable_sha256":
            "1669875979c34d7ba80ba22dbe1284d277467282a83af6f6b62dcb5e2a1624b4",
        "accepted_provider_snapshot":
            "/mnt/DATA/xsim-linux-cache/native-mach-lifetime-provider-v44",
        "accepted_provider_snapshot_sha256":
            "fd703e31d3ada01249d804bfece01ab535bf276df4de506a72ba50f5f758db87",
        "original_apple_image_sha256":
            "e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd09dd8bf6eb5764a29",
        "files": {},
    }
    if SNAPSHOT.exists():
        print("snapshot already exists:", SNAPSHOT)
        return 1
    SNAPSHOT.mkdir(parents=True)
    for name, source in FILES.items():
        if source is None:
            continue
        target = SNAPSHOT / name
        shutil.copy2(source, target)
        manifest["files"][name] = sha256(target)
    summary_path = Path("tools") / "syslogsock_bind_lifetime_summary.md"
    shutil.copy2(summary_path, SNAPSHOT / "summary.md")
    manifest["files"]["summary.md"] = sha256(SNAPSHOT / "summary.md")
    (SNAPSHOT / "snapshot.json").write_text(json.dumps(manifest, indent=2) +
                                            "\n")
    for path in SNAPSHOT.iterdir():
        path.chmod(0o444)
    print(json.dumps({"snapshot": str(SNAPSHOT),
                      "manifest_sha256": sha256(SNAPSHOT / "snapshot.json"),
                      "payload_count": len(manifest["files"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())