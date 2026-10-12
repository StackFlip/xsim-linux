#!/usr/bin/env python3
"""Add native simulator adapters without changing the read-only Apple runtime."""

import argparse
import os
from pathlib import Path
import shutil


def prepare(source, destination, mounted_source, adapter):
    source=source.resolve()
    destination=destination.resolve()
    if not source.is_dir() or not adapter.is_file():
        raise ValueError("source runtime and adapter must exist")
    if destination==source or source in destination.parents:
        raise ValueError("overlay must be outside the original runtime")
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("overlay destination must be empty")

    def directory(relative, depth):
        output=destination/relative
        output.mkdir(parents=True,exist_ok=True)
        for item in (source/relative).iterdir():
            subpath=relative/item.name
            if depth<len(("usr","lib","system")) and item.name==("usr","lib","system")[depth]:
                if not item.is_dir():
                    raise ValueError(f"expected directory {subpath}")
                directory(subpath,depth+1)
            else:
                target=mounted_source/subpath
                (destination/subpath).symlink_to(os.path.relpath(target,output))
    directory(Path(),0)
    shutil.copyfile(adapter,destination/"usr/lib/system/libxsim_kernel.dylib")
    print(destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--mounted-source",type=Path,required=True,
                        help="RuntimeRoot path in the native container")
    parser.add_argument("--adapter",type=Path,required=True)
    args=parser.parse_args()
    prepare(args.source,args.destination,args.mounted_source,args.adapter)
