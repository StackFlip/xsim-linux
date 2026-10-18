#!/usr/bin/env python3
"""Stage a fresh-parent_service control copy of an existing UI configuration.

Diagnostic control for the system-logger bind: original launchd_sim binds
/private/var/tmp/<parent_service>/syslogsock, and Darling truncates the
expanded host path to 103 bytes, so a node left from a previous run under the
same truncated name makes every later bind fail (kernel evidence
native-syslogsock-bind-lifetime-evidence-v1). This copies every generated file
of the source configuration byte for byte, substituting only the
parent_service label (XPC_SIMULATOR_LAUNCHD_NAME, parent Label/MachServices)
and the configuration's own path. SIMULATOR_UDID, data root, runtime overlay,
prefix, jobs, adapters and providers stay identical. It is a namespace
control, not a socket-path backend fix.
"""
import argparse
import hashlib
import json
from pathlib import Path
import uuid

CACHE = Path("/mnt/DATA/xsim-linux-cache")
DARWIN_SUN_PATH = 104   # struct sockaddr_un.sun_path on Darwin
LINUX_COPY_LIMIT = 103  # Darling duct.c strncpy(sizeof(sun_path)-1)


def socket_paths(prefix, label):
    guest = "/private/var/tmp/" + label + "/syslogsock"
    host = prefix + guest
    return dict(guest=guest, guest_bytes=len(guest.encode()), fits_darwin=len(guest.encode()) < DARWIN_SUN_PATH,
                host=host, host_bytes=len(host.encode()), host_truncated=host[:LINUX_COPY_LIMIT],
                truncated=len(host.encode()) > LINUX_COPY_LIMIT)


def stage(source, output, label):
    source, output = source.resolve(), output.resolve()
    manifest = json.loads((source / "manifest.json").read_text())
    old_label = manifest["parent_service"]
    old_conf, new_conf = "/Volumes/SystemRoot" + str(source), "/Volumes/SystemRoot" + str(output)
    if output.exists():
        raise ValueError("control configuration already exists: " + str(output))
    if output.parent.parent.parent != CACHE or not output.parent.parent.name.startswith("device26-bootstrap-"):
        raise ValueError("control configuration escapes the bootstrap domain")
    generated = {}
    for name, digest in manifest["generated_files"].items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("source configuration changed: " + name)
        text = data.decode()
        replaced = text.replace(old_conf, new_conf).replace(old_label, label)
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(replaced)
        path.chmod(0o555 if name.endswith(".sh") else 0o444)
        generated[name] = hashlib.sha256(replaced.encode()).hexdigest()
    old_paths, new_paths = socket_paths(manifest["prefix"], old_label), socket_paths(manifest["prefix"], label)
    if old_paths["host_truncated"] == new_paths["host_truncated"]:
        raise ValueError("fresh label collides with the old label after 103-byte truncation")
    control = dict(source_configuration=str(source), source_manifest_sha256=hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest(),
                   old_parent_service=old_label, new_parent_service=label, simulator_udid_unchanged=manifest["device_udid"],
                   old_socket=old_paths, new_socket=new_paths,
                   substitutions={"parent_service": [old_label, label], "configuration": [old_conf, new_conf]},
                   purpose="namespace control for first-successful syslogsock bind; not a socket backend fix")
    manifest.update(configuration=str(output), parent_service=label, generated_files=generated, fresh_parent_service_control=control)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "manifest.json").chmod(0o444)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", help="defaults to org.xsim.device.<fresh uuid4>.launchd_sim")
    args = parser.parse_args()
    label = args.label or "org.xsim.device." + str(uuid.uuid4()) + ".launchd_sim"
    print(json.dumps(stage(args.source, args.output, label)["fresh_parent_service_control"], indent=2))


if __name__ == "__main__":
    main()
