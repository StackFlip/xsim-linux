#!/usr/bin/env python3
"""Measure the installed bind translation's original system-logger socket
contract and holder lifetime on the owned kernel container.

Reproduces original launchd_sim's exact bind contract (AF_UNIX SOCK_DGRAM,
BSD sockaddr 106, service-shaped absolute guest path, unlink-then-bind)
through the installed accepted provider bytes, then measures, on one live
server: first bind, second bind while the holder is alive, bind after the
holder's death with the node left in place, bind after the original full
guest-path unlink, host-side removal of the truncated converted node, the
rebind after that removal, and a fresh unique name. Every command, exit code,
stream, elapsed time, server identity and filesystem survey is recorded.
No Apple file is modified; the probe is our own diagnostic program."""
import json
import subprocess
import sys
import time
from pathlib import Path

CONTAINER = "xsim-native"
PREFIX = "/mnt/DATA/xsim-linux-cache/native-mach-lifetime-v44-prefix"
OVERLAY = "/mnt/DATA/xsim-linux-cache/ios26-mach-lifetime-v44-overlay"
PROBE_OUTPUT = Path(".cache/large/native-syslogsock-lifetime-probe-v1")
EVIDENCE = Path(".cache/evidence/native-syslogsock-bind-lifetime-v1")
# The probe must be referenced through a real directory the guest can see:
# /workspace/.cache/large is an absolute symlink to /mnt/DATA/xsim-linux-cache,
# which does not exist inside the Darling prefix, so guest path resolution of
# that symlink fails (attempt 1, exit 127). /Volumes/SystemRoot/mnt/... is the
# container-root escape hatch previous probes used successfully.
PROBE_PROGRAM = ("/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/"
                 "native-syslogsock-lifetime-probe-v1/"
                 "syslogsock_lifetime_probe_sim")
ACCEPTED_PROVIDER = "/mnt/DATA/xsim-linux-cache/native-mach-lifetime-provider-v44"
ACCEPTED_PROVIDER_SHA = ("fd703e31d3ada01249d804bfece01ab535bf276d"
                         "f4de506a72ba50f5f758db87")
ORIGINAL_IMAGE_SHA = ("e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a"
                      "c6c1fd29dd8bf6eb5764a29")
SERVICE1 = "org.xsim.device.51ab6f0c-2d3e-4f50-9a6b-7c8d9e0f1a23.launchd_sim"
SERVICE2 = "org.xsim.device.63c1d2e3-4f50-6a7b-8c9d-0e1f2a3b4c5d.launchd_sim"
TRUNC1 = (PREFIX + "/private/var/tmp/" + SERVICE1 + "/syslogsock")[:103]
TRUNC2 = (PREFIX + "/private/var/tmp/" + SERVICE2 + "/syslogsock")[:103]
SERVER_PID = 128


def record(results, label, command, timeout=None, background=False):
    started = time.monotonic()
    if background:
        process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True)
        results.append({"label": label, "command": command,
                        "background_started": True,
                        "elapsed_seconds": time.monotonic() - started})
        return process
    result = subprocess.run(command, capture_output=True, text=True,
                            timeout=timeout)
    entry = {"label": label, "command": command, "exit_code": result.returncode,
             "stdout": result.stdout, "stderr": result.stderr,
             "elapsed_seconds": time.monotonic() - started}
    results.append(entry)
    print(json.dumps(entry, indent=2)[:2000])
    return entry


def wait_background(results, label, process, timeout):
    started = time.monotonic()
    stdout, stderr = process.communicate(timeout=timeout)
    entry = {"label": label, "background_exit_code": process.returncode,
             "stdout": stdout, "stderr": stderr,
             "elapsed_seconds": time.monotonic() - started}
    results.append(entry)
    print(json.dumps(entry, indent=2)[:2000])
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


SURVEY = r'''import json,pathlib,sys
prefix=sys.argv[1]; names=sys.argv[2:]
root=pathlib.Path(prefix)/'private/var/tmp'
rows={}
try:
 rows['var_tmp_entries']=[]
 for entry in sorted(root.iterdir()):
  try:
   s=entry.lstat()
   rows['var_tmp_entries'].append(dict(path=str(entry),mode=oct(s.st_mode),inode=s.st_ino,uid=s.st_uid,gid=s.st_gid,ctime=s.st_ctime,mtime=s.st_mtime))
  except OSError:pass
except OSError as error:rows['var_tmp_error']=str(error)
rows['truncated_nodes']={}
for name in names:
 try:
  s=pathlib.Path(name).lstat();rows['truncated_nodes'][name]=dict(mode=oct(s.st_mode),inode=s.st_ino,uid=s.st_uid,gid=s.st_gid,ctime=s.st_ctime,mtime=s.st_mtime)
 except OSError as error:rows['truncated_nodes'][name]=str(error)
unix=[]
try:
 for line in pathlib.Path('/proc/net/unix').read_text().splitlines():
  if any(n in line for n in names) or 'syslogsock' in line:unix.append(line)
except OSError as error:unix=[str(error)]
rows['unix_table_matches']=unix
print(json.dumps(rows))'''


def survey(results, label):
    script = ("import sys;exec(%r)" % SURVEY)
    return record(results, "survey-" + label,
                  ["docker", "exec", CONTAINER, "python3", "-c", script,
                   PREFIX, TRUNC1, TRUNC2], timeout=60)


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
    if PROBE_OUTPUT.exists():
        print("probe output already present; reusing", PROBE_OUTPUT)
    else:
        record(results, "build-probe",
               [sys.executable, "tools/build_watchports_probe.py",
                "--runtime-root",
                ".cache/large/runtime26-mount/root/Library/Developer/"
                "CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/"
                "Contents/Resources/RuntimeRoot",
                "--output", str(PROBE_OUTPUT), "--source",
                "native/syslogsock_lifetime_probe.c", "--name",
                "syslogsock_lifetime_probe"], timeout=300)
    server_identity(results, "before")
    survey(results, "clean")
    holder = record(results, "case-first-hold90",
                    darling("first", "90"), background=True)
    time.sleep(28)
    survey(results, "holder-alive")
    record(results, "case-second-while-alive", darling("second"),
           timeout=150)
    survey(results, "after-second")
    wait_background(results, "case-first-exit", holder, timeout=150)
    survey(results, "after-holder-death")
    record(results, "case-afterdeath-straced",
           ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + PREFIX,
            CONTAINER, "timeout", "--kill-after=5", "150", "strace", "-f",
            "-o", "/tmp/syslogsock-bind-trace.txt", "-e",
            "trace=bind,unlink,unlinkat,mkdir,mkdirat",
            "darling", "shell", "env",
            "DYLD_ROOT_PATH=/Volumes/SystemRoot" + OVERLAY,
            "IPHONE_SIMULATOR_ROOT=/Volumes/SystemRoot" + OVERLAY,
            "SIMULATOR_ROOT=/Volumes/SystemRoot" + OVERLAY,
            "HOME=/private/tmp", "CFFIXED_USER_HOME=/private/tmp",
            "TMPDIR=/private/tmp/", PROBE_PROGRAM, "afterdeath"],
           timeout=170)
    record(results, "strace-trace-copy",
           ["docker", "exec", CONTAINER, "cat",
            "/tmp/syslogsock-bind-trace.txt"], timeout=30)
    record(results, "case-guestunlink", darling("guestunlink"), timeout=150)
    survey(results, "after-guestunlink")
    record(results, "host-remove-truncated-node",
           ["docker", "exec", CONTAINER, "rm", "-f", TRUNC1], timeout=30)
    survey(results, "truncated-removed")
    record(results, "case-rebind-after-removal", darling("rebind"),
           timeout=150)
    survey(results, "after-rebind")
    record(results, "case-fresh-unique", darling("fresh"), timeout=150)
    survey(results, "after-fresh")
    record(results, "host-cleanup",
           ["docker", "exec", CONTAINER, "rm", "-rf", TRUNC1, TRUNC2,
            PREFIX + "/private/var/tmp/" + SERVICE1,
            PREFIX + "/private/var/tmp/" + SERVICE2], timeout=30)
    survey(results, "final-clean")
    server_identity(results, "after")
    summary = {
        "container": CONTAINER,
        "prefix": PREFIX,
        "overlay": OVERLAY,
        "service1": SERVICE1,
        "service2": SERVICE2,
        "truncated_node_path_1": TRUNC1,
        "truncated_node_path_2": TRUNC2,
        "accepted_provider_snapshot": ACCEPTED_PROVIDER,
        "accepted_provider_snapshot_sha256": ACCEPTED_PROVIDER_SHA,
        "original_apple_image_sha256": ORIGINAL_IMAGE_SHA,
        "runtime_apple_files_modified": False,
        "server_pid": SERVER_PID,
        "steps": results,
    }
    (EVIDENCE / "commands.json").write_text(json.dumps(summary, indent=2) +
                                             "\n")
    print("evidence:", EVIDENCE / "commands.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())