#!/usr/bin/env python3
"""Capture a real signal fault in an unchanged owned IOSurface host child."""
from __future__ import annotations
import argparse
import json
import re
import time
from pathlib import Path
from verify_display_provenance import Capture, CONTAINER, LARGE, LIVE_HOSTS, guest


FAULT_GDB = """set pagination off
set confirm off
set print thread-events off
set follow-fork-mode child
set detach-on-fork on
handle SIGUSR1 nostop noprint pass
handle SIGUSR2 nostop noprint pass
handle SIGSTOP nostop noprint nopass
handle SIGSEGV stop print pass
signal SIGCONT
info threads
thread apply all bt 24
info registers
info proc mappings
python
import gdb,hashlib,os,struct
inferior=gdb.selected_inferior()
print('ACTUAL_FAULT_LINUX_PID',inferior.pid)
for name in ('rip','rsp','rbp','fs_base','gs_base'):
 try: print('ACTUAL_FAULT_REGISTER',name,hex(int(gdb.parse_and_eval('$'+name))))
 except Exception as error: print('REGISTER_READ_ERROR',name,str(error))
try:
 base=int(gdb.parse_and_eval('$gs_base'))
 for i in (0,4,27):print('ACTUAL_GS_SLOT',i,hex(int.from_bytes(inferior.read_memory(base+8*i,8).tobytes(),'little')))
except Exception as error: print('GS_READ_ERROR',str(error))
try:
 frame=int(gdb.parse_and_eval('$rbp'))
 for i in range(32):
  nxt,ret=struct.unpack('<QQ',inferior.read_memory(frame,16).tobytes())
  print('ACTUAL_FRAME_POINTER',i,hex(frame),hex(ret))
  if nxt<=frame or nxt-frame>1048576:break
  frame=nxt
except Exception as error:print('FRAME_READ_ERROR',str(error))
paths=set()
for line in open('/proc/%d/maps'%inferior.pid):
 fields=line.split()
 if len(fields)>=6 and fields[-1].startswith('/') and fields[-1] not in paths:
  path=fields[-1];paths.add(path)
  try:
   resolved=path if os.path.exists(path) else '/proc/%d/root'%inferior.pid+path
   with open(resolved,'rb') as stream:print('ACTUAL_MAPPED_IMAGE_SHA256',path,hashlib.file_digest(stream,'sha256').hexdigest())
  except Exception as error:print('IMAGE_HASH_ERROR',path,str(error))
end
detach
quit
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prefix", "overlay", "device", "provider", "source", "provenance", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    for key, name in (("base", "display-host-provider-v2a"), ("string-wire", "display-host-string-wire-v1"), ("context", "display-nextstage-tools-v1")):
        parser.add_argument("--"+key, type=Path, default=LARGE / name / "snapshot.json")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id): parser.error("run-id contains unsupported characters")
    capture = Capture(args)
    try:
        capture.guard()
        base, provenance = capture.paths["base"].parent, capture.paths["provenance"].parent
        observer = guest(provenance / "host-process-observer")
        host = guest(base / "iosurface-remote-server")
        insert = ":".join(guest(base / name) for name in ("XsimUlock.dylib", "XsimXPCShmem.dylib"))
        insert += ":"+guest(capture.paths["string_wire"].parent / "XsimXPCStringWire.dylib")
        env = ["XSIM_HOST_BOOTSTRAP_CONTEXT=inherited", "XSIM_HOST_XPC_STRING_WIRE=1", "DYLD_FORCE_FLAT_NAMESPACE=1",
               "DYLD_FRAMEWORK_PATH="+guest(base), "DYLD_INSERT_LIBRARIES="+insert]
        capture.submit("IOSurfaceFault", env, [observer, "--observe-paused", host, "--service", "com.apple.IOSurface.Remote"])
        deadline = time.monotonic()+10
        pid = None
        while time.monotonic()<deadline:
            result = capture.run("find-paused-"+str(len(capture.records)), ["docker", "exec", "--user", "root", CONTAINER, "perl", "-e", LIVE_HOSTS, observer])
            states = json.loads(result.stdout) if not result.returncode else {}
            found = states.get(observer, [])
            if len(found)==1 and "State:\tT" in found[0]["status"]:
                pid = int(found[0]["pid"])
                capture.result["actual_paused_observer"] = found[0]
                break
            time.sleep(.05)
        if pid is None: raise RuntimeError("No unique stopped owned observer found; debugger was not launched")
        script = capture.out / "fault.gdb"
        script.write_text(FAULT_GDB)
        capture.guard()
        result = capture.run("actual-host-fault", ["docker", "exec", "--user", "root", CONTAINER, "timeout", "--kill-after=5", "45",
                        "gdb", "-nx", "-batch", "-p", str(pid), "-x", "/workspace/"+str(script.relative_to(Path(__file__).resolve().parent.parent))], 52)
        host_hash = json.loads(capture.paths["base"].read_text())["files"]["iosurface-remote-server"]
        if ("received signal SIGSEGV" not in result.stdout or "ACTUAL_FAULT_LINUX_PID" not in result.stdout or
                "ACTUAL_MAPPED_IMAGE_SHA256 "+str(base / "iosurface-remote-server")+" "+host_hash not in result.stdout):
            raise RuntimeError("Actual child SIGSEGV was not captured")
        capture.result["actual_fault_captured"] = True
        capture.result["scope"] = "Original frozen host child fault after inherited managed spawn; source-owned parent was paused solely to follow actual fork; no code breakpoint or worker-state changes"
    except Exception as error:
        capture.result["failure"] = str(error)
    finally:
        capture.finish()
    print(json.dumps({"evidence": str(capture.out), "failure": capture.result.get("failure"), "actual_fault_captured": capture.result.get("actual_fault_captured", False)}))
    if "failure" in capture.result: raise SystemExit(1)


if __name__ == "__main__":
    main()
