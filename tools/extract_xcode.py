#!/usr/bin/env python3
"""Selectively unpack the actual Simulator components from an Xcode XIP."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from xsim.archive import Xip, simulator_component


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--destination", type=Path, default=Path(".cache/xcode"))
    parser.add_argument("--index", type=Path, default=Path(".cache/xcode-index.json"))
    parser.add_argument("--inventory-only", action="store_true")
    parser.add_argument("--prefix", action="append", default=[])
    parser.add_argument("--entry", default="Content", help="Use Payload for an embedded system-resource pkg")
    args = parser.parse_args()
    archive = Xip(args.archive, args.entry)
    try:
        entries = archive.index(args.index)
        selected = lambda path: simulator_component(path) or any(
            path == prefix or path.startswith(prefix.rstrip("/") + "/")
            for prefix in args.prefix
        )
        summary = {
            "archive": str(archive.path),
            "content_sha1": archive.sha1,
            "archive_entries": len(entries),
            "metadata": archive.metadata,
            "simulator_entries": sum(selected(entry.path) for entry in entries),
            "runtime_bundles": sorted({
                "/".join(Path(entry.path).parts[:i + 1])
                for entry in entries
                for i, part in enumerate(Path(entry.path).parts)
                if part.endswith(".simruntime")
            }),
        }
        if not args.inventory_only:
            summary["extraction"] = archive.extract(entries, args.destination, selected)
        report = args.destination.parent / (args.destination.name + "-extraction.json")
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary, indent=2))
    finally:
        archive.close()


if __name__ == "__main__":
    main()
