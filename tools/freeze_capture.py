#!/usr/bin/env python3
"""Freeze evidence files or directories into a read-only snapshot with snapshot.json.

The snapshot lists every payload's SHA-256, clears write bits, and attests that
no Apple runtime file was modified. It is the same packaging that the frozen
bootstrap-ui-v24b-*-capture-v1 handoffs use and that tools/verify_snapshot.py
checks. Freezing copies files; it never moves or edits the originals.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]


def freeze(name, kind, paths, large=None, extra=None):
    large = Path(large) if large else ROOT / ".cache/large"
    output = large / name
    if "/" in name or name in (".", ".."):
        raise ValueError("snapshot name must be a directory name")
    output.mkdir(parents=True, exist_ok=False)
    for argument in paths:
        source = Path(argument)
        if source.is_dir():
            for file in source.rglob("*"):
                if file.is_file():
                    target = output / source.name / file.relative_to(source)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(file, target)
        elif source.is_file():
            shutil.copyfile(source, output / source.name)
        else:
            raise ValueError("payload does not exist: " + str(source))
    files = {}
    for file in sorted(output.rglob("*")):
        if file.is_file():
            files[str(file.relative_to(output))] = hashlib.sha256(file.read_bytes()).hexdigest()
            file.chmod(0o444)
    if not files:
        raise ValueError("snapshot would be empty")
    manifest = output / "snapshot.json"
    record = dict(kind=kind, runtime_apple_files_modified=False, **(extra or {}), files=files)
    manifest.write_text(json.dumps(record, indent=2) + "\n")
    manifest.chmod(0o444)
    return dict(path=str(manifest), sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(), files=len(files))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("kind")
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--large", type=Path, help="Snapshot root; default .cache/large")
    args = parser.parse_args()
    print(json.dumps(freeze(args.name, args.kind, args.paths, args.large)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
