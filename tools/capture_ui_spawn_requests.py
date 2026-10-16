#!/usr/bin/env python3
"""Capture the actual spawn requests of the staged RunAtLoad UI jobs.

Runs beside an executing tools/run_simulator_bootstrap.py evidence directory
and attaches read-only hardware-breakpoint observers to original processes:

- launchd_sim itself, at the installed host adapter's posix_spawn entry and
  its return, for every trampoline spawn request it issues (this is the only
  place the Adaptive 0x600 request of runningboardd exists, because the
  adapter refuses it before any child is created);
- one original xpcproxy_sim child per requested label, at the original public
  posix_spawn call/return and the overlay adapter entry (the same site set
  that produced bootstrap-ui-v24b-spawn-request-capture-v1).

Nothing is written into any original process. Observers detach on the paired
return, on a bounded SIGINT, or when the runner finishes. Results are
execution observations of requests and return codes; they prove no daemon
main, no SpringBoard frame and no GUI.
"""

import argparse
import hashlib
import inspect
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO  # noqa: E402

RUNATLOAD_LABELS = ("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard")
XPCPROXY_PUBLIC_CALL = 0x100002E0A
XPCPROXY_PUBLIC_RETURN = 0x100002E0D
HOST_KERNEL = "/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib"
HOST_ADAPTER = "/usr/libexec/darling/usr/lib/system/libxsim_kernel.dylib"


class SpawnPairs:
    """Match returns by the entering thread and its exact saved return PC."""

    def __init__(self):
        self.pending = {}

    def begin(self, sequence, thread, address, stack, label):
        key = tuple(thread)
        if key in self.pending:
            raise RuntimeError("nested spawn entry on an already observed thread")
        self.pending[key] = {"sequence": sequence, "address": address, "stack": stack, "label": label}

    def finish(self, thread, address, stack):
        key = tuple(thread)
        pending = self.pending.get(key)
        if pending is None or pending["address"] != address or pending["stack"] != stack:
            return None
        return self.pending.pop(key)

    def waiting_at(self, address):
        return any(item["address"] == address for item in self.pending.values())


def paired_return(records, kind, request):
    """Only evidence explicitly paired to this same entering thread is a result."""
    stack = (request.get("registers") or {}).get("rsp")
    if not isinstance(stack, int):
        return None
    expected_stack = stack + (8 if kind == "adapter-return" else 0)
    return next((item for item in records if item.get("kind") == kind
                 and item.get("paired_same_thread") is True and item.get("thread") == request.get("thread")
                 and request.get("thread") is not None
                 and (item.get("registers") or {}).get("rsp") == expected_stack
                 and (kind != "adapter-return" or item.get("sequence") == request.get("sequence"))), None)


def capture_quality(summary, labels):
    errors = []
    launchd = summary.get("launchd") or {}
    if launchd.get("exit_code") not in (0, 124) or not launchd.get("gdb_summary"):
        errors.append("launchd observer did not finish with a valid summary")
    requests = launchd.get("requests", [])
    if not requests or not all(paired_return(launchd.get("returns", []), "adapter-return", request) for request in requests):
        errors.append("an observed launchd request has no paired same-thread return")
    stop_reason = (launchd.get("gdb_summary") or {}).get("stop_reason")
    if (stop_reason not in ("limit", "request-limit", "all-labels-observed")
            and not (stop_reason == "interrupted" and launchd.get("exit_code") == 124)):
        errors.append("launchd observer did not reach a normal bounded completion")
    for label in labels:
        item = (summary.get("xpcproxy") or {}).get(label) or {}
        records = item.get("records", [])
        requests = [record for record in records if record.get("kind") == "public-call"]
        paired = any(paired_return(records, "public-return", request) for request in requests)
        if (item.get("exit_code") not in (0, 124) or not requests
                or not any(record.get("kind") == "adapter-entry" for record in records)
                or any(record.get("read_error") or record.get("kind") == "read-error" for record in records)
                or not (paired or item.get("target_exec_observed") is True)):
            errors.append(label + " has no valid paired return or same-identity target mapping")
    return {"passed": not errors, "errors": errors}

GDB_COMMON = r'''
def read(address,size):return bytes(inf.read_memory(address,size))
def string(address):
 out=bytearray()
 for i in range(4096):
  b=read(address+i,1)
  if b==b'\0':return out.decode('utf8','replace')
  out+=b
 return out.decode('utf8','replace')
def strings(address,limit=32):
 out=[]
 for i in range(limit):
  pointer=struct.unpack('<Q',read(address+8*i,8))[0]
  if not pointer:break
  out.append(string(pointer))
 return out
def attrs(address,size):
 b=read(address,size);v=dict(address=address,size=size,bytes=b.hex())
 if size==184:
  fields=[('flags','H',0),('sigdefault','I',4),('sigmask','I',8),('pgroup','i',12),('binprefs','4i',16),('pcontrol','i',32),('apptype','i',36),('cpumonitor_percent','Q',40),('cpumonitor_interval','Q',48),('reserved','Q',56),('jetsam_flags','h',64),('priority','i',68),('memlimit_active','i',72),('memlimit_inactive','i',76),('qos_clamp','Q',80),('darwin_role','i',88),('thread_limit','i',92),('max_addr','Q',96),('no_smt','B',104),('tecs','B',105),('platform','i',108),('subcpuprefs','4i',112),('options','I',128),('dataless_iopolicy','i',132),('ports','Q',136),('mac_extensions','Q',144),('coalition_info','Q',152),('persona_info','Q',160),('posix_cred_info','Q',168),('subsystem_root_path','Q',176)]
  for name,fmt,off in fields:
   vals=struct.unpack_from('<'+fmt,b,off);v[name]=vals[0] if len(vals)==1 else vals
  if v['subsystem_root_path']:v['subsystem_root_string']=string(v['subsystem_root_path'])
 return v
def ports(address,size=None):
 if not address:return None
 allocated,count=struct.unpack('<ii',read(address,8));v=dict(address=address,allocated=allocated,count=count,supplied_size=size)
 if 0<=count<=128:
  b=read(address,8+24*count);v['bytes']=b.hex();v['actions']=[dict(zip(['type','mask','port','behavior','flavor','which'],struct.unpack_from('<5Ii',b,8+24*i))) for i in range(count)]
 return v
def registers():return {n:int(gdb.parse_and_eval('$'+n)) for n in ['rdi','rsi','rdx','rcx','r8','r9','rax','rip','rsp','rbp']}
'''

# Identical observation logic to the frozen observe-ui-spawn.gdb.in of
# bootstrap-ui-v24b-spawn-request-capture-v1, plus an explicit SIGINT policy.
XPCPROXY_TEMPLATE = r'''set pagination off
set confirm off
handle SIGINT stop print nopass
python
import gdb,json,pathlib,hashlib,struct
live=LIVE_DATA;sites=SITE_DATA;inf=gdb.selected_inferior();p=pathlib.Path('/proc')/str(live['pid']);s=p.joinpath('stat').read_text();assert s[s.rindex(')')+2:].split()[19]==live['starttime']
assert hashlib.sha256(pathlib.Path(live['apple_path']).read_bytes()).hexdigest()==live['apple_sha256']
assert live['apple_path'] in p.joinpath('maps').read_text()
for path,sha in live['providers'].items():assert hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()==sha
active=None
''' + GDB_COMMON + r'''class Point(gdb.Breakpoint):
 def __init__(self,site):
  assert read(site['address'],16).hex()==site['expected_bytes'];super().__init__('*'+hex(site['address']),type=gdb.BP_HARDWARE_BREAKPOINT);self.kind=site['kind'];self.site=site
 def stop(self):
  global active
  r=registers();tid=gdb.selected_thread().ptid;x=dict(kind=self.kind,registers=r,thread=tid)
  try:
   if live['apple_path'] not in p.joinpath('maps').read_text():
    print('XSIM_UI_SPAWN '+json.dumps(dict(kind='image-changed',registers=r,thread=tid)),flush=True);return True
   assert read(self.site['address'],16).hex()==self.site['expected_bytes']
   if self.kind=='public-call':
    active=(tid,r['rsp']);x['path']=string(r['rsi']);x['attrp']=r['rcx'];a=struct.unpack('<Q',read(r['rcx'],8))[0] if r['rcx'] else 0
    if a:x['attributes']=attrs(a,184);x['ports']=ports(x['attributes']['ports'])
    x['file_actions_pointer']=r['rdx']
    if r['rdx']:
     f=struct.unpack('<Q',read(r['rdx'],8))[0];x['file_actions_object']=f;x['file_actions_first256']=read(f,256).hex() if f else None
   elif self.kind in ['adapter-entry','legacy-backend-entry']:
    x['path']=string(r['rsi']);d=struct.unpack('<6Q',read(r['rdx'],48));x['description']=dict(zip(['attr_size','attr','file_size','files','port_size','ports'],d))
    if d[0] and d[0]<=4096:x['attributes']=attrs(d[1],d[0])
    if d[4]:x['ports']=ports(d[5],d[4])
    if d[2] and d[2]<=65536:x['file_actions_bytes']=read(d[3],d[2]).hex()
   elif self.kind=='public-return':x['paired_same_thread']=active==(tid,r['rsp']);x['result']=r['rax']&0xffffffff
  except Exception as e:x['read_error']=str(e)
  print('XSIM_UI_SPAWN '+json.dumps(x),flush=True);return self.kind=='public-return' and active==(tid,r['rsp'])
print('XSIM_UI_IDENTITY '+json.dumps(live));print('XSIM_UI_SITES '+json.dumps(sites))
for site in sites:Point(site)
end
continue
info registers
thread apply all bt 12
detach
'''

# launchd_sim issues its trampoline spawns through the host adapter. The
# observer records each request at the adapter entry, then its return value
# through a hardware breakpoint at the recorded return address. Shared return
# PCs retain the breakpoint until every matching thread has returned.
LAUNCHD_TEMPLATE = r'''set pagination off
set confirm off
handle SIGINT stop print nopass
python
import gdb,json,pathlib,hashlib,struct,time
live=LIVE_DATA;sites=SITE_DATA;limit=LIMIT_DATA;inf=gdb.selected_inferior();p=pathlib.Path('/proc')/str(live['pid']);s=p.joinpath('stat').read_text();assert s[s.rindex(')')+2:].split()[19]==live['starttime']
assert hashlib.sha256(pathlib.Path(live['apple_path']).read_bytes()).hexdigest()==live['apple_sha256']
assert live['apple_path'] in p.joinpath('maps').read_text()
for path,sha in live['providers'].items():assert hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()==sha
''' + GDB_COMMON + inspect.getsource(SpawnPairs) + r'''last=[]
def on_stop(event):last.append(event)
gdb.events.stop.connect(on_stop)
site={s['kind']:s for s in sites}
for s in sites:assert read(s['address'],16).hex()==s['expected_bytes']
entry=gdb.Breakpoint('*'+hex(site['adapter-entry']['address']),type=gdb.BP_HARDWARE_BREAKPOINT)
legacy=gdb.Breakpoint('*'+hex(site['legacy-backend-entry']['address']),type=gdb.BP_HARDWARE_BREAKPOINT)
def emit(x):print('XSIM_LAUNCHD_SPAWN '+json.dumps(x),flush=True)
print('XSIM_UI_IDENTITY '+json.dumps(live));print('XSIM_UI_SITES '+json.dumps(sites),flush=True)
requests=[];pairs=SpawnPairs();return_points={};labels={};deadline=time.monotonic()+limit['seconds'];stop_reason='limit'
while time.monotonic()<deadline:
 if len(requests)>=limit['max_requests'] and not pairs.pending:stop_reason='request-limit';break
 last.clear()
 try:gdb.execute('continue',to_string=True)
 except KeyboardInterrupt:stop_reason='interrupted';break
 except gdb.error as error:stop_reason='continue-error: '+str(error);break
 event=last[-1] if last else None
 if not isinstance(event,gdb.BreakpointEvent):
  stop_reason='signal' if isinstance(event,gdb.SignalEvent) else 'unexpected-stop';emit(dict(kind='stop',reason=stop_reason,detail=getattr(event,'stop_signal',None)));break
 numbers=[b.number for b in event.breakpoints];r=registers();tid=gdb.selected_thread().ptid
 try:
  if entry.number in numbers:
   if len(requests)>=limit['max_requests']:
    emit(dict(kind='entry-not-recorded',reason='request-limit',thread=tid));continue
   x=dict(kind='adapter-entry',sequence=len(requests),registers=r,thread=tid,path=string(r['rsi']),argv=strings(r['rcx']))
   d=struct.unpack('<6Q',read(r['rdx'],48));x['description']=dict(zip(['attr_size','attr','file_size','files','port_size','ports'],d))
   if d[0] and d[0]<=4096:x['attributes']=attrs(d[1],d[0])
   if d[4]:x['ports']=ports(d[5],d[4])
   if d[2] and d[2]<=65536:x['file_actions_bytes']=read(d[3],d[2]).hex()
   x['return_address']=struct.unpack('<Q',read(r['rsp'],8))[0]
   address=x['return_address']
   if address not in return_points:
    if len(return_points)>=2:raise RuntimeError('hardware return-breakpoint capacity exceeded')
    return_points[address]=gdb.Breakpoint('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT)
   pairs.begin(x['sequence'],tid,address,r['rsp']+8,x['argv'][1] if len(x['argv'])>1 else None);requests.append(x)
  elif legacy.number in numbers:
   x=dict(kind='legacy-backend-entry',registers=r,thread=tid,path=string(r['rsi']))
  else:
   matched=pairs.finish(tid,r['rip'],r['rsp'])
   x=dict(kind='adapter-return',registers=r,thread=tid,result=r['rax']&0xffffffff,sequence=matched['sequence'] if matched else None,paired_same_thread=matched is not None)
   if matched and matched['label']:labels.setdefault(matched['label'],[]).append(x['result'])
   if matched and not pairs.waiting_at(r['rip']):return_points.pop(r['rip']).delete()
 except Exception as error:
  emit(dict(kind='read-error',error=str(error),registers=r));stop_reason='observer-error';break
 emit(x)
 if limit['labels'] and all(label in labels for label in limit['labels']):stop_reason='all-labels-observed';break
print('XSIM_LAUNCHD_SUMMARY '+json.dumps(dict(requests=len(requests),labels=labels,stop_reason=stop_reason)),flush=True)
for b in list(gdb.breakpoints() or []):b.delete()
end
detach
'''


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def label_of(command):
    """Original xpcproxy children carry the job label as their only argument."""
    parts = command.split()
    if len(parts) >= 2 and parts[0] == "xpcproxy_sim":
        return parts[1]
    return None


def mapping_base(maps, suffix):
    """Load base of the executable mapping whose path ends with suffix."""
    for line in maps.splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) == 6 and "r-xp" in fields[1] and fields[5].rstrip().endswith(suffix):
            start = int(fields[0].split("-")[0], 16)
            return start - int(fields[2], 16), fields[5].rstrip()
    return None, None


def site(kind, image, vm, base):
    offset = image.file_offset(vm)
    return dict(kind=kind, original_vm=vm, address=base + vm, expected_bytes=image.data[offset:offset + 16].hex())


def xpcproxy_sites(maps, apple_image, adapter, kernel):
    """Public call/return in the original image, overlay adapter and host kernel entries."""
    adapter_base, adapter_path = mapping_base(maps, "/usr/lib/system/libxsim_kernel.dylib")
    kernel_base, _ = mapping_base(maps, "/usr/lib/system/libsystem_kernel.dylib")
    if adapter_base is None or kernel_base is None:
        return None, None
    return [site("public-call", apple_image, XPCPROXY_PUBLIC_CALL, 0),
            site("public-return", apple_image, XPCPROXY_PUBLIC_RETURN, 0),
            site("adapter-entry", adapter, adapter.symbols["_xsim_sys_posix_spawn"], adapter_base),
            site("legacy-backend-entry", kernel, kernel.symbols["_sys_posix_spawn"], kernel_base)], adapter_path


def launchd_sites(maps, adapter, kernel):
    adapter_base, adapter_path = mapping_base(maps, "/usr/lib/system/libxsim_kernel.dylib")
    kernel_base, _ = mapping_base(maps, "/usr/lib/system/libsystem_kernel.dylib")
    if adapter_base is None or kernel_base is None:
        return None, None
    return [site("adapter-entry", adapter, adapter.symbols["_xsim_sys_posix_spawn"], adapter_base),
            site("legacy-backend-entry", kernel, kernel.symbols["_sys_posix_spawn"], kernel_base)], adapter_path


def render(template, live, sites, limit=None):
    text = template.replace("LIVE_DATA", repr(live)).replace("SITE_DATA", repr(sites))
    return text.replace("LIMIT_DATA", repr(limit)) if limit is not None else text


def parse_records(stdout):
    records = {"identity": None, "sites": None, "records": [], "summary": None}
    for line in stdout.splitlines():
        for prefix, key in (("XSIM_UI_IDENTITY ", "identity"), ("XSIM_UI_SITES ", "sites"),
                            ("XSIM_LAUNCHD_SUMMARY ", "summary")):
            if line.startswith(prefix):
                records[key] = json.loads(line[len(prefix):])
                break
        else:
            for prefix in ("XSIM_UI_SPAWN ", "XSIM_LAUNCHD_SPAWN "):
                if line.startswith(prefix):
                    records["records"].append(json.loads(line[len(prefix):]))
    return records


def apple_mapping(maps, suffix):
    for line in maps.splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) == 6 and fields[5].rstrip().endswith(suffix):
            return fields[5].rstrip()
    return None


class Capture:
    def __init__(self, runner_evidence, output, provider, overlay, runtime_root, prefix,
                 launchd_seconds, xpcproxy_seconds, deadline_seconds, labels):
        self.runner_evidence = runner_evidence
        self.output = output
        self.provider = provider
        self.manifest = json.loads((provider / "snapshot.json").read_text())
        self.overlay = overlay
        self.runtime_root = runtime_root
        self.prefix = prefix
        self.launchd_seconds = launchd_seconds
        self.xpcproxy_seconds = xpcproxy_seconds
        self.deadline = time.monotonic() + deadline_seconds
        self.labels = labels
        self.apple_image = MachO.open(runtime_root / "usr/libexec/xpcproxy_sim")
        self.sim_adapter = MachO.open(provider / "libxsim_kernel_sim.dylib")
        self.host_adapter = MachO.open(provider / "libxsim_kernel.dylib")
        self.kernel = MachO.open(provider / "libsystem_kernel.dylib")
        self.hashes = {name: sha256(runtime_root / name) for name in ("usr/libexec/xpcproxy_sim", "sbin/launchd_sim")}
        self.lock = threading.Lock()
        self.summary = {"runner_evidence": str(runner_evidence), "provider_snapshot_sha256": sha256(provider / "snapshot.json"),
                        "original_apple_images_sha256": self.hashes, "launchd": None, "xpcproxy": {},
                        "xpcproxy_expected_labels": list(labels),
                        "limitations": "Requests and return codes only; no daemon main, frame or GUI is proved."}
        self.threads = []
        self.seen = {}

    def write_summary(self):
        with self.lock:
            (self.output / "capture-summary.json").write_text(json.dumps(self.summary, indent=2) + "\n")

    def samples(self):
        files = sorted(self.runner_evidence.glob("processes-observed-*.json"),
                       key=lambda file: int(file.stem.rsplit("-", 1)[1]))
        if not files:
            return None, []
        try:
            return int(files[-1].stem.rsplit("-", 1)[1]), json.loads(files[-1].read_text())
        except (ValueError, OSError):
            return None, []

    def gdb(self, name, pid, script_text, seconds):
        script = self.output / ("observe-" + name + ".gdb")
        script.write_text(script_text)
        command = ["docker", "exec", "--user", "root", "xsim-bootstrap", "timeout", "--signal=INT", "--kill-after=3",
                   str(seconds), "gdb", "-q", "-nx", "-batch", "-p", str(pid), "-x",
                   "/workspace/" + str(script.relative_to(ROOT))]
        started = time.monotonic()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=seconds + 20)
            record = dict(command=command, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr)
        except subprocess.TimeoutExpired as error:
            record = dict(command=command, exit_code=None, stdout=(error.stdout or b"").decode(errors="replace")
                          if isinstance(error.stdout, bytes) else (error.stdout or ""),
                          stderr=(error.stderr or b"").decode(errors="replace")
                          if isinstance(error.stderr, bytes) else (error.stderr or ""))
        record["elapsed_seconds"] = time.monotonic() - started
        record["parsed"] = parse_records(record["stdout"])
        (self.output / (name + "-spawn-requests.json")).write_text(json.dumps(record, indent=2) + "\n")
        return record

    def observe_launchd(self, live):
        sites, adapter_path = launchd_sites(live["maps"], self.host_adapter, self.kernel)
        if sites is None:
            return None
        apple_path = apple_mapping(live["maps"], "/RuntimeRoot/sbin/launchd_sim")
        identity = dict(pid=live["pid"], starttime=live["starttime"], command=live["command"].strip(), apple_path=apple_path,
                        apple_sha256=self.hashes["sbin/launchd_sim"], kernel_sha256=self.manifest["files"]["libsystem_kernel.dylib"],
                        providers={HOST_KERNEL: self.manifest["files"]["libsystem_kernel.dylib"],
                                   HOST_ADAPTER: self.manifest["files"]["libxsim_kernel.dylib"]},
                        mapped_adapter=adapter_path)
        (self.output / "launchd-live.json").write_text(json.dumps(live, indent=2) + "\n")
        limit = dict(seconds=self.launchd_seconds, max_requests=24, labels=list(self.labels))
        record = self.gdb("launchd", live["pid"], render(LAUNCHD_TEMPLATE, identity, sites, limit), self.launchd_seconds)
        record["identity"] = identity
        with self.lock:
            self.summary["launchd"] = {key: record[key] for key in ("command", "exit_code", "elapsed_seconds", "identity")}
            self.summary["launchd"]["requests"] = [r for r in record["parsed"]["records"] if r.get("kind") == "adapter-entry"]
            self.summary["launchd"]["returns"] = [r for r in record["parsed"]["records"] if r.get("kind") == "adapter-return"]
            self.summary["launchd"]["gdb_summary"] = record["parsed"]["summary"]
        self.write_summary()
        return record

    def observe_xpcproxy(self, label, live):
        sites, adapter_path = xpcproxy_sites(live["maps"], self.apple_image, self.sim_adapter, self.kernel)
        if sites is None:
            return None
        apple_path = apple_mapping(live["maps"], "/usr/libexec/xpcproxy_sim")
        identity = dict(pid=live["pid"], starttime=live["starttime"], command=live["command"].strip(), apple_path=apple_path,
                        apple_sha256=self.hashes["usr/libexec/xpcproxy_sim"], kernel_sha256=self.manifest["files"]["libsystem_kernel.dylib"],
                        providers={HOST_KERNEL: self.manifest["files"]["libsystem_kernel.dylib"],
                                   adapter_path: self.manifest["files"]["libxsim_kernel_sim.dylib"]})
        (self.output / ("xpcproxy-" + label + "-live.json")).write_text(json.dumps(live, indent=2) + "\n")
        record = self.gdb("xpcproxy-" + label, live["pid"], render(XPCPROXY_TEMPLATE, identity, sites), self.xpcproxy_seconds)
        record["identity"] = identity
        with self.lock:
            self.summary["xpcproxy"][label] = {key: record[key] for key in ("command", "exit_code", "elapsed_seconds", "identity")}
            self.summary["xpcproxy"][label]["records"] = record["parsed"]["records"]
        self.write_summary()
        return record

    def start(self, name, target, *arguments):
        thread = threading.Thread(target=target, args=arguments, name=name, daemon=True)
        thread.start()
        self.threads.append(thread)

    def run(self):
        launchd_started, started_labels = False, set()
        wanted = set(self.labels)
        while time.monotonic() < self.deadline:
            if (self.runner_evidence / "verification.json").exists():
                self.summary["stop_reason"] = "runner-finished"
                break
            index, rows = self.samples()
            if index is None:
                time.sleep(0.25)
                continue
            for live in rows:
                if (not launchd_started and "/RuntimeRoot/sbin/launchd_sim" in live["maps"]
                        and launchd_sites(live["maps"], self.host_adapter, self.kernel)[0] is not None):
                    launchd_started = True
                    self.start("launchd", self.observe_launchd, live)
                label = label_of(live["command"])
                if label in wanted and label not in started_labels and "State:\tZ" not in live["status"]:
                    if xpcproxy_sites(live["maps"], self.apple_image, self.sim_adapter, self.kernel)[0] is None:
                        continue
                    key = (label, live["pid"], live["starttime"])
                    first = self.seen.setdefault(key, index)
                    # Attach only to a child that is at most one sample old so
                    # the public call has not yet been reached.
                    if index - first <= 1:
                        started_labels.add(label)
                        self.start(label, self.observe_xpcproxy, label, live)
            if launchd_started and started_labels == wanted and not any(t.is_alive() for t in self.threads):
                self.summary["stop_reason"] = "all-observers-finished"
                break
            time.sleep(0.25)
        else:
            self.summary["stop_reason"] = "deadline"
        for thread in self.threads:
            thread.join(timeout=max(self.launchd_seconds, self.xpcproxy_seconds) + 30)
        self.summary["launchd_observed"] = launchd_started
        self.summary["xpcproxy_observed_labels"] = sorted(started_labels)
        self.summary["xpcproxy_unobserved_labels"] = sorted(wanted - started_labels)
        targets = {"com.apple.SpringBoard": "System/Library/CoreServices/SpringBoard.app/SpringBoard",
                   "com.apple.backboardd": "usr/libexec/backboardd", "com.apple.runningboardd": "usr/libexec/runningboardd"}
        for label, item in self.summary["xpcproxy"].items():
            identity = item["identity"]
            item["target_exec_observed"] = False
            for sample in self.runner_evidence.glob("processes-observed-*.json"):
                try:
                    rows = json.loads(sample.read_text())
                except (OSError, json.JSONDecodeError):
                    continue
                for row in rows:
                    if row["pid"] == identity["pid"] and row["starttime"] == identity["starttime"]:
                        if label in targets and any(line.rstrip().endswith("/RuntimeRoot/" + targets[label]) for line in row["maps"].splitlines()):
                            item["target_exec_observed"] = True
        self.summary["quality"] = capture_quality(self.summary, self.labels)
        self.write_summary()
        return self.summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner-evidence", type=Path, required=True, help="Evidence directory of the executing runner")
    parser.add_argument("--output", type=Path, required=True, help="New directory under .cache/evidence for capture files")
    parser.add_argument("--provider-snapshot", type=Path, required=True)
    parser.add_argument("--overlay", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--launchd-seconds", type=int, default=75)
    parser.add_argument("--xpcproxy-seconds", type=int, default=60)
    parser.add_argument("--deadline-seconds", type=int, default=240)
    parser.add_argument("--label", action="append", help="xpcproxy labels to observe; default backboardd and SpringBoard")
    args = parser.parse_args()
    output = args.output.absolute()
    roots = ((ROOT / ".cache").resolve(), (ROOT / ".cache/large").resolve())
    if not output.is_relative_to(ROOT / ".cache") or not any(output.resolve().is_relative_to(root) for root in roots) or output.exists():
        parser.error("output must be a new directory under .cache")
    output.mkdir(parents=True)
    labels = tuple(args.label) if args.label else ("com.apple.backboardd", "com.apple.SpringBoard")
    started = time.monotonic()
    capture = Capture(args.runner_evidence.resolve(), output, args.provider_snapshot.resolve(), args.overlay.resolve(),
                      args.runtime_root.resolve(), args.prefix, args.launchd_seconds, args.xpcproxy_seconds,
                      args.deadline_seconds, labels)
    capture.summary["command"] = sys.argv
    summary = capture.run()
    summary["elapsed_seconds"] = time.monotonic() - started
    capture.write_summary()
    print(json.dumps({key: summary.get(key) for key in ("stop_reason", "launchd_observed", "xpcproxy_observed_labels",
                                                         "xpcproxy_unobserved_labels", "elapsed_seconds")}, indent=2))
    return 0 if summary["quality"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
