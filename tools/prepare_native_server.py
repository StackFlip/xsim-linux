#!/usr/bin/env python3
"""Prepare pinned Darling kernel sources and optionally rebuild in a new container.

This tool never installs binaries or touches a running Darling prefix/container.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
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
           ROOT / "native/patches/darlingserver-fork-wait-interruption.patch",
           ROOT / "native/patches/darlingserver-ui-spawn-state-v31.patch",
           ROOT / "native/patches/darlingserver-app-default-v32.patch",
           ROOT / "native/patches/darlingserver-s2c-live-target-v35.patch",
           ROOT / "native/patches/darlingserver-s2c-impersonation-handoff-v37.patch",
           ROOT / "native/patches/darlingserver-named-entry-share-v40.patch",
           ROOT / "native/patches/darlingserver-named-entry-serialization-v41.patch",
           ROOT / "native/patches/darlingserver-signal-knote.patch"]

# Reviewed offline composition f5ef8648; this option grants no runtime authority.
DORMANT_PATCHES_SHA256 = {
    "darlingserver-task-policy-state-v28.patch": "6aa90bd682d8c6ff1bcf41b7b00f5e100bd14b11029b737c5eca985f289a4b11",
    "darlingserver-thread-policy-v28.patch": "c160f42d34a487167c0cabc31b98ded138656d2bd0059e14fe8897a8d7e36406",
    "darlingserver-thread-policy-observer-abi-v28.patch": "aeda4a77a24759892d014189ca3afd09c8e921d9cd96e7342c262ae3ee814c80",
    "darlingserver-fresh-launch-v29.patch": "85a325c905a9098052065162f84504cdb77eb3c7bdb6dd385835d1ac3b4e1d8d",
    "darlingserver-policy-admission-v29.patch": "006d76bffa90fe5ce0599bf031aa5710e2372a3700e761626eccdd156cf0226d",
    "darlingserver-message-receive-ownership.patch": "0108279ea24a9f665df10f3c5d6386742d4b2673dfc2d47760137772f5c8aad2",
}
TASK_POLICY_HEADER_SHA256 = "fb4d40d4d9591b240b8830a3547a1f908c995920d87f5573fe485cb3f29dded4"


def selected_patches(dormant_server_components=False):
    patches = list(PATCHES)
    if dormant_server_components:
        for name, expected in DORMANT_PATCHES_SHA256.items():
            path = ROOT / "native/patches" / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"{path}: differs from the reviewed dormant patch")
            patches.append(path)
        header = ROOT / "native/xsim-task-policy.h"
        if hashlib.sha256(header.read_bytes()).hexdigest() != TASK_POLICY_HEADER_SHA256:
            raise ValueError(f"{header}: differs from the reviewed task policy header")
    return patches


def run(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def git(directory, *arguments, capture=False, env=None):
    return run(["git", "-C", str(directory), *arguments],
               capture_output=capture, text=capture,
               env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0",
                    "GIT_NO_LAZY_FETCH": "1",
                    **(env or {})})


def verify_repository(directory, revision, defer_untracked_check=False):
    actual = git(directory, "rev-parse", "HEAD", capture=True).stdout.strip()
    if actual != revision:
        raise ValueError(f"{directory}: expected revision {revision}, found {actual}")
    if git(directory, "diff", "--cached", "--name-only", capture=True).stdout:
        raise ValueError(f"{directory}: staged changes would change the build inputs")
    if not defer_untracked_check and git(directory, "ls-files", "--others", capture=True).stdout:
        raise ValueError(f"{directory}: untracked files would change the build inputs")


def prepare_repository(directory, url, revision, verify_only, defer_untracked_check=False):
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
    verify_repository(directory, revision, defer_untracked_check)


def apply_expected_patches(directory, patches, verify_only=False, minimum_applied=0,
                           validation_only=False):
    """Advance a known patch sequence without resetting or accepting extra edits."""
    if git(directory, "diff", "--cached", "--name-only", capture=True).stdout:
        raise ValueError(f"{directory}: staged changes would change the build inputs")

    def index_entries(environment):
        entries = {}
        for entry in git(directory, "ls-files", "--stage", "-z", capture=True,
                         env=environment).stdout.split("\0"):
            if not entry:
                continue
            metadata, path = entry.split("\t", 1)
            mode, object_id, stage = metadata.split()
            if stage != "0" or mode not in ("100644", "100755", "120000"):
                raise ValueError(f"{directory}: unsupported source entry {path}")
            entries[path] = (mode, object_id)
        return entries

    with tempfile.TemporaryDirectory() as temporary:
        environment = {"GIT_INDEX_FILE": str(Path(temporary) / "expected-index")}
        git(directory, "read-tree", "HEAD", env=environment)
        expected_states = [index_entries(environment)]
        for patch in patches:
            git(directory, "apply", "--cached", str(patch), env=environment)
            expected_states.append(index_entries(environment))
    known_paths = set().union(*(state.keys() for state in expected_states))
    additions = known_paths - expected_states[0].keys()
    object_format = git(directory, "rev-parse", "--show-object-format", capture=True).stdout.strip()
    if object_format not in ("sha1", "sha256"):
        raise ValueError(f"{directory}: unsupported Git object format")

    def actual_entries():
        # Include ignored files. Only exact patch-added paths may be untracked.
        untracked = set(git(directory, "ls-files", "--others", "-z", capture=True).stdout.split("\0")) - {""}
        if untracked - additions:
            raise ValueError(f"{directory}: untracked files would change the build inputs")
        entries = {}
        for relative in known_paths:
            path = directory / relative
            try:
                mode = path.lstat().st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(mode):
                data, git_mode = os.fsencode(os.readlink(path)), "120000"
            elif stat.S_ISREG(mode):
                data = path.read_bytes()
                git_mode = "100755" if mode & stat.S_IXUSR else "100644"
            else:
                raise ValueError(f"{path}: unsupported source file type")
            # Hash raw bytes, bypassing Git filters, autocrlf and core.fileMode.
            digest = hashlib.new(object_format, b"blob " + str(len(data)).encode() + b"\0" + data)
            entries[relative] = (git_mode, digest.hexdigest())
        return entries

    actual = actual_entries()
    if actual not in expected_states:
        raise ValueError(f"{directory}: local modifications differ from the recorded patch sequence")
    applied = expected_states.index(actual)
    if applied < minimum_applied:
        raise ValueError(f"{directory}: sources lost an already recorded patch")
    if verify_only and applied != len(patches):
        raise ValueError(f"{directory}: a recorded kernel patch is missing")
    if validation_only:
        return
    for patch in patches[applied:]:
        git(directory, "apply", "--check", str(patch))
        git(directory, "apply", str(patch))
    if actual_entries() != expected_states[-1]:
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


def prepare(source_root, verify_only=False, dormant_server_components=False):
    patches = selected_patches(dormant_server_components)
    patch_hashes = {patch.name: hashlib.sha256(patch.read_bytes()).hexdigest() for patch in patches}
    minimum_applied = 0
    recorded_path = source_root / "sources.json"
    if recorded_path.exists():
        recorded = json.loads(recorded_path.read_text())
        if not isinstance(recorded, dict) or not isinstance(recorded.get("patches_sha256"), dict) or not recorded["patches_sha256"]:
            raise ValueError("recorded source provenance has no valid patch identities")
        if not isinstance(recorded.get("dormant_server_components", False), bool):
            raise ValueError("recorded source mode must be a boolean")
        if recorded.get("dormant_server_components") and not dormant_server_components:
            raise ValueError("OFF mode cannot reuse an ON-prepared source tree")
        recorded_hashes = recorded["patches_sha256"]
        if list(recorded_hashes.items()) != list(patch_hashes.items())[:len(recorded_hashes)]:
            raise ValueError("recorded source patch identities differ from the selected sequence")
        if "patch_order" in recorded and recorded["patch_order"] != list(recorded_hashes):
            raise ValueError("recorded patch order contradicts its identities")
        if recorded.get("dormant_server_components") and (
                recorded_hashes != patch_hashes or
                recorded.get("wrapper_headers_sha256") != {"xsim-task-policy.h": TASK_POLICY_HEADER_SHA256}):
            raise ValueError("recorded dormant source provenance is incomplete")
        minimum_applied = len(recorded_hashes)
    for name, (url, revision) in REPOSITORIES.items():
        directory = source_root / name
        prepare_repository(directory, url, revision, verify_only,
                           defer_untracked_check=name == "darlingserver")
    # Validate every existing checkout before applying source patches to any of
    # them. In particular, foreign bootstrap_cmds files cannot cause a partial
    # Darling patch advance.
    for name in REPOSITORIES:
        directory = source_root / name
        if name == "darlingserver":
            apply_expected_patches(directory, patches, verify_only, minimum_applied,
                                   validation_only=True)
        else:
            # git diff HEAD can refresh the real index's stat cache even when
            # only inspecting sources. Use the same raw, temporary-index check.
            apply_expected_patches(directory, [], verify_only=True)
    if "darlingserver" in REPOSITORIES:
        apply_expected_patches(source_root / "darlingserver", patches, verify_only, minimum_applied)
    prepare_support(source_root / "support", verify_only)
    manifest = {
        "darling_revision": DARLING_REVISION,
        "repositories": {name: {"url": url, "revision": revision}
                         for name, (url, revision) in REPOSITORIES.items()},
        "support_sha256": SUPPORT_FILES,
        "patches_sha256": patch_hashes,
    }
    if dormant_server_components:
        manifest.update(dormant_server_components=True,
                        patch_order=list(patch_hashes),
                        wrapper_headers_sha256={"xsim-task-policy.h": TASK_POLICY_HEADER_SHA256})
    if not verify_only:
        (source_root / "sources.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify_build_mode(build_dir, dormant_server_components):
    """Reject an incompatible cache before source preparation or build effects."""
    cache = build_dir / "CMakeCache.txt"
    if not dormant_server_components and cache.exists():
        for line in cache.read_text().splitlines():
            if line.startswith("XSIM_DORMANT_SERVER_COMPONENTS:BOOL="):
                value = line.split("=", 1)[1].upper()
                if value not in ("OFF", "FALSE", "NO", "0", "", "NOTFOUND"):
                    raise ValueError("OFF mode cannot reuse an ON-configured build cache")


def build(source_root, build_dir, image, jobs, manifest, startup_loader_sha256=None, main_verdict_header=False):
    enabled = manifest.get("dormant_server_components", False)
    verify_build_mode(build_dir, enabled)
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
                 "-DDARLING_SUPPORT_SOURCE=/sources/support",
                 "-DXSIM_DORMANT_SERVER_COMPONENTS=" + ("ON" if enabled else "OFF")]
    if startup_loader_sha256 is not None:
        if len(startup_loader_sha256) != 64 or any(c not in "0123456789abcdef" for c in startup_loader_sha256):
            raise ValueError("startup loader SHA-256 must be lowercase hexadecimal")
        configure.append("-DXSIM_STARTUP_LOADER_SHA256=" + startup_loader_sha256)
    if main_verdict_header:
        configure.append("-DXSIM_MAIN_VERDICT_HEADER=/sources/main-verdict.hpp")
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
                      **manifest.get("wrapper_headers_sha256", {}),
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
    parser.add_argument("--dormant-server-components", action="store_true",
                        help="Compose reviewed dormant task/thread, launch, admission and receive modules; no runtime authority")
    parser.add_argument("--builder-image", default="xsim-native-builder:24.04")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    try:
        if args.build:
            verify_build_mode(args.build_dir.resolve(), args.dormant_server_components)
        manifest = prepare(args.source_root.resolve(), args.verify_only, args.dormant_server_components)
        if args.build:
            manifest = build(args.source_root.resolve(), args.build_dir.resolve(),
                             args.builder_image, args.jobs, manifest)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
