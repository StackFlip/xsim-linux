#!/usr/bin/env python3
"""Add native simulator adapters without changing the read-only Apple runtime."""

import argparse
import os
from pathlib import Path
import shutil


def prepare_applications_bind(source, destination, mounted_source):
    """Stage a real scan root for a read-only bind of original Applications.

    The no-follow directory open needs a real mountpoint, and MI's lstat of
    Info.plist needs real file nodes. Validate the entire old authored mapping
    before removing it; never recurse through a link into the Apple runtime.
    The owner installs this descriptor in its private server mount namespace.
    """
    source, destination, mounted_source = map(Path, (source, destination, mounted_source))
    target = destination / "Applications"
    if target.is_dir() and not target.is_symlink() and not any(target.iterdir()):
        if destination.resolve() == source.resolve() or source.resolve() in destination.resolve().parents:
            raise ValueError("overlay must be outside the original runtime")
        if not (source / "Applications").is_dir():
            raise ValueError("expected original runtime Applications directory")
    else:
        prepare_applications_directory(source, destination, mounted_source)
        shutil.rmtree(target)  # all nodes were just checked; no link is followed
        target.mkdir()
    return dict(kind="read-only-directory-bind", source=str(mounted_source / "Applications"),
                target=str(target), options=["bind", "ro"], apple_files_copied=False)


def prepare_applications_directory(source, destination, mounted_source):
    """Expose directories for the scanner and link every original file.

    InstalledContentLibrary opens with O_DIRECTORY|O_NOFOLLOW. A
    top-level Applications symlink therefore fails even when its target exists.
    MobileInstallation also ignores symlink entries, so app/extension directory
    nodes must be real directories. No original file is copied or edited.
    """
    source, destination, mounted_source = map(Path, (source, destination, mounted_source))
    if destination.resolve() == source.resolve() or source.resolve() in destination.resolve().parents:
        raise ValueError("overlay must be outside the original runtime")
    original = source / "Applications"
    target = destination / "Applications"
    if not original.is_dir() or original.is_symlink():
        raise ValueError("expected original runtime Applications directory")
    entries = {}
    for parent, directories, files in os.walk(original, followlinks=False):
        for name in sorted(directories + files):
            item = Path(parent) / name
            relative = item.relative_to(original)
            if item.is_dir() and not item.is_symlink():
                entries[str(relative)] = dict(kind="directory")
            else:
                entries[str(relative)] = dict(kind="symlink", target=os.path.relpath(
                    mounted_source / "Applications" / relative, (target / relative).parent))
    if target.is_symlink():
        expected = os.path.normpath(str(mounted_source / "Applications"))
        actual = os.path.normpath(str(target.parent / os.readlink(target)))
        if actual != expected:
            raise ValueError("Applications link does not name the selected runtime")
        target.unlink()
    elif target.exists():
        if not target.is_dir() or {str(p.relative_to(target)) for p in target.rglob('*')} != set(entries):
            raise ValueError("unexpected existing Applications entries")
        for name, entry in entries.items():
            path = target / name
            if entry["kind"] == "directory":
                valid = path.is_dir() and not path.is_symlink()
            else:
                valid = path.is_symlink() and os.readlink(path) == entry["target"]
            if not valid:
                raise ValueError("Applications children differ from runtime mapping")
        return entries
    target.mkdir()
    for name, entry in sorted(entries.items()):
        if entry["kind"] == "directory":
            (target / name).mkdir()
        else:
            (target / name).symlink_to(entry["target"])
    return entries


def prepare(source, destination, mounted_source, adapter, sim_kernel_bridge=None):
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
    if (source / "Applications").is_dir():
        prepare_applications_directory(source, destination, mounted_source)
    shutil.copyfile(adapter,destination/"usr/lib/system/libxsim_kernel.dylib")
    if sim_kernel_bridge:
        original_link=destination/"usr/lib/system/libsystem_sim_kernel.dylib"
        if not original_link.is_symlink() or not sim_kernel_bridge.is_file():
            raise ValueError("simulator kernel bridge requires an existing original-runtime link")
        original_link.unlink()
        shutil.copyfile(sim_kernel_bridge,original_link)
    print(destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--mounted-source",type=Path,required=True,
                        help="RuntimeRoot path in the native container")
    parser.add_argument("--adapter",type=Path,required=True)
    parser.add_argument("--sim-kernel-bridge",type=Path)
    args=parser.parse_args()
    prepare(args.source,args.destination,args.mounted_source,args.adapter,args.sim_kernel_bridge)
