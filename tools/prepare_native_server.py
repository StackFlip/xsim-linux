#!/usr/bin/env python3
"""Prepare pinned Darling kernel sources and optionally rebuild in a new container.

This tool never installs binaries or touches a running Darling prefix/container.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
DARLING_REVISION = "e947f0d5a3c6bba27e3631d9bf0da2a9840e6894"
REPOSITORIES = {
    "darlingserver": ("https://github.com/darlinghq/darlingserver.git",
                      "89751e64bc6c2082f7725061824ee0e33395b0de"),
    "bootstrap_cmds": ("https://github.com/darlinghq/darling-bootstrap_cmds.git",
                       "0f300a7a04bb1174a3b7db58b57d738aadc14e13"),
}
SUPPORT_FILES = {
    "LICENSE": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
    "cmake/mig.cmake": "5fd214e95543ef267a621280e2b0e587e2d7a2d4cc31118db8d111f24bfa07e2",
    "src/libsimple/CMakeLists.txt": "b82bf9d1c5708732b471a962873aea799538fe751e042e60d5d5cfd984e74cd9",
    "src/libsimple/include/libsimple/base.h": "1363f24a46fc1efee0f4c8291d4a658f203f87fdf992dfdc8c7b72e805d6a791",
    "src/libsimple/include/libsimple/lock.h": "5128674d118ced78b8a04a538272d6bd54722d3f74eb07ff71e0e12d9b3594e3",
    "src/libsimple/src/lock.c": "d78d10efc25541449500ee51aca6076a9f44b71f3ae09b4107481f3222c54ac4",
    "src/startup/rtsig.c": "dc04e95cc356a9cde5bf9a8ed503fab35894bce1edb2bd5a24b8eb4e9744044d",
}
PATCH = ROOT / "native/patches/darlingserver-eventlink-init.patch"
PATCHES = [PATCH, ROOT / "native/patches/darlingserver-eventlink-traps.patch",
           ROOT / "native/patches/darlingserver-bank-voucher-init.patch",
           ROOT / "native/patches/darlingserver-task-death-ipc.patch",
           ROOT / "native/patches/darlingserver-audit-generation.patch",
           ROOT / "native/patches/darlingserver-semaphore-task-death.patch",
           ROOT / "native/patches/darlingserver-activity-transport.patch",
           ROOT / "native/patches/darlingserver-kqchan-receive.patch",
           ROOT / "native/patches/darlingserver-proc-identity.patch",
           ROOT / "native/patches/darlingserver-thread-wait-timer.patch",
           ROOT / "native/patches/darlingserver-exact-memory-copy.patch",
           ROOT / "native/patches/darlingserver-mach-aux.patch",
           ROOT / "native/patches/darlingserver-mach-aux-inline-capacity.patch",
           ROOT / "native/patches/darlingserver-mach-aux-required-size.patch",
           ROOT / "native/patches/darlingserver-proc-short-bsd-credentials.patch",
           ROOT / "native/patches/darlingserver-wait-publication.patch",
           ROOT / "native/patches/darlingserver-late-checkin.patch",
           ROOT / "native/patches/darlingserver-watchports.patch",
           ROOT / "native/patches/darlingserver-memory-entry-errors.patch",
           ROOT / "native/patches/darlingserver-task-special-send-policy.patch",
           ROOT / "native/patches/darlingserver-fork-wait-interruption.patch"]


def run(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def git(directory, *arguments, capture=False, env=None):
    return run(["git", "-C", str(directory), *arguments],
               capture_output=capture, text=capture,
               env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})


def verify_repository(directory, revision):
    actual = git(directory, "rev-parse", "HEAD", capture=True).stdout.strip()
    if actual != revision:
        raise ValueError(f"{directory}: expected revision {revision}, found {actual}")
    if git(directory, "diff", "--cached", "--name-only", capture=True).stdout:
        raise ValueError(f"{directory}: staged changes would change the build inputs")
    if git(directory, "ls-files", "--others", "--exclude-standard", capture=True).stdout:
        raise ValueError(f"{directory}: untracked files would change the build inputs")


def prepare_repository(directory, url, revision, verify_only):
    if not directory.exists():
        if verify_only:
            raise ValueError(f"{directory}: sources have not been prepared")
        directory.mkdir(parents=True)
        git(directory, "init", "--quiet")
        git(directory, "remote", "add", "origin", url)
    if not (directory / ".git").is_dir():
        raise ValueError(f"{directory}: an existing directory is not a source checkout")
    head = subprocess.run(["git", "-C", str(directory), "rev-parse", "--verify", "HEAD"],
                          capture_output=True, text=True)
    if head.returncode:
        if verify_only:
            raise ValueError(f"{directory}: the pinned revision has not been fetched")
        if any(path.name != ".git" for path in directory.iterdir()):
            raise ValueError(f"{directory}: incomplete checkout contains local files")
        origin = git(directory, "remote", "get-url", "origin", capture=True).stdout.strip()
        if origin != url:
            raise ValueError(f"{directory}: expected origin {url}, found {origin}")
        git(directory, "fetch", "--depth=1", "--filter=blob:none", "origin", revision)
        git(directory, "checkout", "--detach", "FETCH_HEAD")
    verify_repository(directory, revision)


def apply_expected_patches(directory, patches, verify_only=False):
    """Advance a known patch sequence without resetting or accepting extra edits."""
    expected_states = [""]
    with tempfile.TemporaryDirectory() as temporary:
        environment = {"GIT_INDEX_FILE": str(Path(temporary) / "expected-index")}
        git(directory, "read-tree", "HEAD", env=environment)
        for patch in patches:
            git(directory, "apply", "--cached", str(patch), env=environment)
            expected_states.append(git(directory, "diff", "--cached", "--binary", "HEAD",
                                       capture=True, env=environment).stdout)
    actual = git(directory, "diff", "--binary", "HEAD", capture=True).stdout
    if actual not in expected_states:
        raise ValueError(f"{directory}: local modifications differ from the recorded patch sequence")
    applied = expected_states.index(actual)
    if verify_only and applied != len(patches):
        raise ValueError(f"{directory}: a recorded kernel patch is missing")
    for patch in patches[applied:]:
        git(directory, "apply", "--check", str(patch))
        git(directory, "apply", str(patch))
    if git(directory, "diff", "--binary", "HEAD", capture=True).stdout != expected_states[-1]:
        raise ValueError(f"{directory}: applying the recorded patches produced unexpected source changes")


def prepare_support(directory, verify_only=False):
    for relative, expected in SUPPORT_FILES.items():
        path = directory / relative
        if path.exists():
            data = path.read_bytes()
        else:
            if verify_only:
                raise ValueError(f"{path}: the pinned support file is missing")
            url = ("https://raw.githubusercontent.com/darlinghq/darling/"
                   f"{DARLING_REVISION}/{relative}")
            request = urllib.request.Request(url, headers={"User-Agent": "xsim-linux"})
            data = urllib.request.urlopen(request, timeout=60).read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"{path}: SHA-256 differs from the pinned support file")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def prepare(source_root, verify_only=False):
    for name, (url, revision) in REPOSITORIES.items():
        directory = source_root / name
        prepare_repository(directory, url, revision, verify_only)
        if name == "darlingserver":
            apply_expected_patches(directory, PATCHES, verify_only)
        elif git(directory, "diff", "HEAD", "--name-only", capture=True).stdout:
            raise ValueError(f"{directory}: unexpected local changes")
    prepare_support(source_root / "support", verify_only)
    manifest = {
        "darling_revision": DARLING_REVISION,
        "repositories": {name: {"url": url, "revision": revision}
                         for name, (url, revision) in REPOSITORIES.items()},
        "support_sha256": SUPPORT_FILES,
        "patches_sha256": {patch.name: hashlib.sha256(patch.read_bytes()).hexdigest()
                           for patch in PATCHES},
    }
    if not verify_only:
        (source_root / "sources.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def build(source_root, build_dir, image, jobs, manifest):
    build_dir.mkdir(parents=True, exist_ok=True)
    image_metadata = json.loads(run(["docker", "image", "inspect", image],
                                   capture_output=True, text=True).stdout)[0]
    if image_metadata["Architecture"] != "amd64":
        raise ValueError("the native server build currently requires an x86_64 builder image")
    container = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}",
                 "--mount", f"type=bind,source={ROOT},target=/workspace,readonly",
                 "--mount", f"type=bind,source={source_root},target=/sources,readonly",
                 "--mount", f"type=bind,source={build_dir},target=/build", image]
    configure = ["cmake", "-S", "/workspace/native/darlingserver", "-B", "/build",
                 "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Debug",
                 "-DCMAKE_C_COMPILER=clang-18", "-DCMAKE_CXX_COMPILER=clang++-18",
                 "-DDARLING_SERVER_SOURCE=/sources/darlingserver",
                 "-DBOOTSTRAP_CMDS_SOURCE=/sources/bootstrap_cmds",
                 "-DDARLING_SUPPORT_SOURCE=/sources/support"]
    run([*container, *configure])
    # The pinned upstream MIG commands omit their .defs inputs from DEPENDS.
    # Regenerate all generated sources after any recorded protocol patch.
    run([*container, "cmake", "--build", "/build", "--clean-first", "--target", "darlingserver",
         "--parallel", str(jobs)])
    binary = build_dir / "server/darlingserver"
    provenance = {**manifest, "builder_image": image, "builder_image_id": image_metadata["Id"],
                  "builder_packages": run([*container, "dpkg-query", "-W"],
                                          capture_output=True, text=True).stdout,
                  "configure_command": configure,
                  "wrapper_sha256": {
                      path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                      for path in (ROOT / "native/darlingserver").iterdir() if path.is_file()},
                  "wrapper_headers_sha256": {
                      "xsim-credentials.h": hashlib.sha256((ROOT / "native/xsim-credentials.h").read_bytes()).hexdigest()},
                  "binary": str(binary), "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
    (build_dir / "build-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    return provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(".cache/large/native-server-sources"))
    parser.add_argument("--build-dir", type=Path, default=Path(".cache/large/native-server-rebuild"))
    parser.add_argument("--verify-only", action="store_true", help="Check existing sources without fetching or editing")
    parser.add_argument("--build", action="store_true", help="Build in an ephemeral Linux container")
    parser.add_argument("--builder-image", default="xsim-native-builder:24.04")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    try:
        manifest = prepare(args.source_root.resolve(), args.verify_only)
        if args.build:
            manifest = build(args.source_root.resolve(), args.build_dir.resolve(),
                             args.builder_image, args.jobs, manifest)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
