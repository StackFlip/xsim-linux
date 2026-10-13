#!/usr/bin/env python3
"""Read-only frozen handoff check shared with the bootstrap runner.

Requires snapshot.json to be an object with runtime_apple_files_modified=false
and a nonempty files object mapping relative paths to lowercase SHA-256 values.
Every listed payload must exist, stay inside the snapshot, have no write bits,
and match its hash. The manifest itself must stay inside and have no write bits.
This validates a handoff's packaging, not its runtime acceptance.
"""

import argparse
import json
from pathlib import Path
import sys
import time

from run_simulator_bootstrap import sha256, verify_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Frozen directory containing snapshot.json")
    args = parser.parse_args()
    started = time.monotonic()
    report = {"command": sys.argv, "snapshot_directory": str(args.snapshot.resolve()),
              "read_only": True, "runtime_acceptance_verified": False}
    try:
        manifest = verify_snapshot(args.snapshot)
        report.update(passed=True, manifest_sha256=sha256(args.snapshot / "snapshot.json"),
                      payload_count=len(manifest["files"]))
    except (OSError, ValueError, KeyError, TypeError) as error:
        report.update(passed=False, error=str(error))
    report["elapsed_seconds"] = time.monotonic() - started
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
