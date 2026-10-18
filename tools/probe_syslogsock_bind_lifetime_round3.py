#!/usr/bin/env python3
"""Round 3: discriminate the after-death bind EADDRINUSE 48 origin with
root-visible surveys on the owned kernel container.

Attempt 2 measured the full case matrix but its non-root surveys returned
EACCES on the probe-created root-owned 0700 var/tmp subtree, so the
filesystem node's post-death state was never observed. This round reuses the
same probe binary and prefix, surveys as root at every transition, removes
the truncated node as root, and rebinds the same name:
- if the rebind succeeds, the after-death EADDRINUSE was the real Linux
  bind(2) refusal against the stale truncated node (XNU bsd/kern/uipc_usrreq.c
  unp_bind returns EADDRINUSE for any existing name; unp_detach never unlinks);
- if the rebind still fails EADDRINUSE with no node and no live binding, the
  error is synthesized from Darling socket-layer state keyed to the name.
A 60-second delayed survey checks whether anything asynchronously removes the
node after the last probe exits, as happened between attempt-2's end and the
12:42 UTC root listing. No Apple file is modified."""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

CONTAINER = "xsim-native"
PREFIX = "/mnt/DATA/xsim-linux-cache/native-mach-lifetime-v44-prefix"
OVERLAY = "/mnt/DATA/xsim-linux-cache/ios26-mach-lifetime-v44-overlay"
PROBE_OUTPUT = Path(".cache/large/native-syslogsock-lifetime-probe-v1")
EVIDENCE = Path(".cache/evidence/native-syslogsock-bind-lifetime-v1/round-3")
PROBE_PROGRAM = ("/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/"
                 "native-syslogsock-lifetime-probe-v1/"
                 "syslogsock_lifetime_probe_sim")
ACCEPTED_PROVIDER = "/mnt/DATA/xsim-linux-cache/native-mach-lifetime-provider-v44"
ACCEPTED_PROVIDER_SHA = ("fd703e31d3ada01249d804bfece01ab535bf276d"
                         "f4de506a72ba50f5f758db87")
ORIGINAL_IMAGE_SHA = ("e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a"
                      "c6c1fd09dd8bf6eb5764a29")
SERVICE1 = "org.xsim.device.51ab6f0c-2d3e-4f50-9a6b-7c8d9e0f1a23.launchd_sim"
TRUNC1 = (PREFIX + "/private/var/tmp/" + SERVICE1 + "/syslogsock")[:103]
SERVER_PID = 128

SURVEY = r'''import json,pathlib,sys,hashlib
prefix=sys.argv[1]; names=sys.argv[2:]
def st(p):
    try:
        s=pathlib.Path(p).lstat()
        return dict(present=True,type=("dir" if __import__("stat").S_ISDIR(s.st_mode) else "socket" if __import__("stat").S_ISSOCK(s.st_mode) else "file" if __import__("stat").S_ISREG(s.st_mode) else oct(s.st_mode & 0o170000)),mode=oct(s.st_mode & 0o7777),inode=s.st_ino,uid=s.st_uid,gid=s.st_gid,ctime=s.st_ctime,mtime=s.st_mtime)
    except OSError as error:
        return dict(present=False,error=error.errno,error_text=str(error))
rows={"var_tmp":st(prefix+"/private/var/tmp"),"entries":{},"truncated_nodes":{},"service_dir_entries":{},"unix_table_matches":[]}
root=pathlib.Path(prefix+"/private/var/tmp")
try:
    for entry in sorted(root.iterdir()):
        rows["entries"][entry.name]=st(str(entry))
except OSError:pass
for name in names:
    rows["truncated_nodes"][name]=st(name)
    parent=pathlib.Path(name).parent
    try:
        rows["service_dir_entries"][str(parent)]=st(str(parent))
    except OSError:pass
try:
    for line in pathlib.Path("/proc/net/unix").read_text().splitlines():
        if any(n in line for n in names) or "syslogsock" in line:rows["unix_table_matches"].append(line)
except OSError as error:rows["unix_table_matches"]=[str(error)]
probe=sys.argv[len(sys.argv)-1]
try:
    rows["probe_sha256"]=hashlib.sha256(open(probe,"rb").read()).hexdigest()
except OSError as error:rows["probe_sha256_error"]=str(error)
print(json.dumps(rows))'''


def record(results, label, command, timeout=None, background=False):
    stamp = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    if background:
        process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        results.append({"label": label, "command": command,
                        "background_started": True, "utc": stamp,
                        "elapsed_seconds": time.monotonic() - started})
        return process
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=timeout)
        entry = {"label": label, "command": command, "utc": stamp,
                 "exit_code": result.returncode, "stdout": result.stdout,
                 "stderr": result.stderr,
                 "elapsed_seconds": time.monotonic() - started}
    except subprocess.TimeoutExpired as error:
        entry = {"label": label, "command": command, "utc": stamp,
                 "timeout_expired": True, "stdout": (error.stdout or b"").decode() if isinstance(error.stdout, bytes) else (error.stdout or ""),
                 "stderr": (error.stderr or b"").decode() if isinstance(error.stderr, bytes) else (error.stderr or ""),
                 "elapsed_seconds": time.monotonic() - started}
    results.append(entry)
    print(json.dumps(entry, indent=2)[:1500], flush=True)
    return entry


def wait_background(results, label, process, timeout):
    stamp = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        entry = {"label": label, "utc": stamp,
                 "background_exit_code": process.returncode,
                 "stdout": stdout, "stderr": stderr,
                 "elapsed_seconds": time.monotonic() - started}
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        entry = {"label": label, "utc": stamp, "timeout_expired": True,
                 "background_exit_code": process.returncode,
                 "stdout": stdout, "stderr": stderr,
                 "elapsed_seconds": time.monotonic() - started}
    results.append(entry)
    print(json.dumps(entry, indent=2)[:1500], flush=True)
    return entry


def darling(case, *arguments):
    return ["docker", "exec", "--user", "root",
            "--env", "DPREFIX=" + PREFIX, CONTAINER,
            "timeout", "--kill-after=5", "120", "darling", "shell", "env",
            "DYLD_ROOT_PATH=/Volumes/SystemRoot" + OVERLAY,
            "IPHONE_SIMULATOR_ROOT=/Volumes/SystemRoot" + OVERLAY,
            "SIMULATOR_ROOT=/Volumes/SystemRoot" + OVERLAY,
            "HOME=/private/tmp", "CFFIXED_USER_HOME=/private/tmp",
            "TMPDIR=/private/tmp/", PROBE_PROGRAM, case, *list(arguments)]


def survey(results, label):
    script = "import sys;exec(%r)" % SURVEY
    return record(results, "survey-" + label,
                  ["docker", "exec", "--user", "root", CONTAINER, "python3",
                   "-c", script, PREFIX, TRUNC1,
                   "/mnt/DATA/xsim-linux-cache/native-syslogsock-lifetime-"
                   "probe-v1/syslogsock_lifetime_probe_sim"], timeout=60)


def server_identity(results, label):
    script = ("import json,hashlib,pathlib\n"
              "stat=open('/proc/%d/stat').read().split()\n" % SERVER_PID +
              "exe=pathlib.Path('/proc/%d/exe').resolve()\n" % SERVER_PID +
              "print(json.dumps(dict(pid=%d,starttime_ticks=stat[21],"
              "executable=str(exe),executable_sha256=hashlib.sha256("
              "exe.read_bytes()).hexdigest(),alive=True)))" % SERVER_PID)
    return record(results, "server-identity-" + label,
                  ["docker", "exec", "--user", "root", CONTAINER, "python3",
                   "-c", script], timeout=30)


def main():
    results = []
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    server_identity(results, "before")
    survey(results, "pre-existing-state")
    record(results, "root-clean-var-tmp",
           ["docker", "exec", "--user", "root", CONTAINER, "rm", "-rf",
            PREFIX + "/private/var/tmp"], timeout=30)
    survey(results, "clean")
    holder = record(results, "case-first-hold90", darling("first", "90"),
                    background=True)
    time.sleep(25)
    survey(results, "holder-alive")
    wait_background(results, "case-first-exit", holder, timeout=150)
    survey(results, "holder-just-died")
    record(results, "case-afterdeath-eaddrinuse", darling("afterdeath"),
           timeout=150)
    survey(results, "node-present-after-eaddrinuse")
    record(results, "root-remove-truncated-node",
           ["docker", "exec", "--user", "root", CONTAINER, "rm", "-f",
            TRUNC1], timeout=30)
    survey(results, "node-removed")
    record(results, "case-afterdeath-rebind-after-removal",
           darling("afterdeath"), timeout=150)
    survey(results, "rebind-created-node")
    time.sleep(60)
    survey(results, "sixty-seconds-after-rebind-exit")
    record(results, "root-cleanup",
           ["docker", "exec", "--user", "root", CONTAINER, "rm", "-rf",
            PREFIX + "/private/var/tmp"], timeout=30)
    survey(results, "final-clean")
    server_identity(results, "after")
    summary = {
        "round": 3,
        "purpose": "root-visible node lifetime and removal-rebind "
                   "discrimination of the after-death EADDRINUSE 48",
        "container": CONTAINER,
        "prefix": PREFIX,
        "overlay": OVERLAY,
        "service1": SERVICE1,
        "truncated_node_path_1": TRUNC1,
        "accepted_provider_snapshot": ACCEPTED_PROVIDER,
        "accepted_provider_snapshot_sha256": ACCEPTED_PROVIDER_SHA,
        "original_apple_image_sha256": ORIGINAL_IMAGE_SHA,
        "runtime_apple_files_modified": False,
        "server_pid": SERVER_PID,
        "probe_program": PROBE_PROGRAM,
        "steps": results,
    }
    (EVIDENCE / "commands.json").write_text(json.dumps(summary, indent=2) +
                                            "\n")
    print("evidence:", EVIDENCE / "commands.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
