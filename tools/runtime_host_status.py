"""Read the injected runtime-host initializer's status globals without stopping the task.

XsimRuntimeHostInitSim.dylib keeps ``ready``, ``last_result`` and
``attempted`` as static ints in its zero-fill __DATA segment
(native/display/runtime_host_init.c:18). Original backboardd and SpringBoard
load it through DYLD_INSERT_LIBRARIES; its constructor exits 78 on failure.
This reader resolves those symbols from the frozen dylib bytes, finds the
image base from the task's offset-0 file mapping, and reads the three words
through /proc/<pid>/mem. It never attaches, stops, or signals the process and
it checks the pid/starttime identity before and after the read.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
STATUS_SYMBOLS = ("_ready", "_attempted", "_last_result")
IMAGE_SUFFIX = "/XsimRuntimeHostInitSim.dylib"


def status_offsets(dylib_bytes):
    """Unslid addresses of the status globals from the frozen 64-bit Mach-O."""
    sys.path.insert(0, str(ROOT))
    from xsim.macho import MachO
    image = MachO(dylib_bytes)
    text = next(s for s in image.segments if s.name == "__TEXT")
    if text.file_offset != 0:
        raise ValueError("runtime-host dylib __TEXT does not start at file offset 0")
    missing = [name for name in STATUS_SYMBOLS if name not in image.symbols]
    if missing:
        raise ValueError("runtime-host dylib lacks status symbols: " + ",".join(missing))
    return {name: image.symbols[name] - text.address for name in STATUS_SYMBOLS}


# Runs inside the owner's container as root: argv pid starttime suffix offsets-json.
READER = r'''import json,struct,sys
pid,starttime,suffix,offsets=int(sys.argv[1]),sys.argv[2],sys.argv[3],json.loads(sys.argv[4])
def ident():
 try:
  s=open('/proc/%d/stat'%pid).read();f=s[s.rindex(')')+2:].split();return dict(starttime=f[19],state=f[0])
 except OSError as e:return dict(error=str(e))
out=dict(pid=pid,starttime=starttime,before=ident())
if out['before'].get('starttime')!=starttime or out['before'].get('state')=='Z':
 out['result']='identity-mismatch-or-exited';print(json.dumps(out));sys.exit()
try:maps=open('/proc/%d/maps'%pid).read().splitlines()
except OSError as e:out.update(result='maps-error',error=str(e));print(json.dumps(out));sys.exit()
rows=[l for l in maps if l.endswith(suffix)]
out['image_mappings']=rows
base=next((int(l.split()[0].split('-')[0],16) for l in rows if int(l.split()[2],16)==0),None)
if base is None:
 out['result']='image-not-mapped';print(json.dumps(out));sys.exit()
out['base']=base;out['values']={};out['addresses']={}
try:
 with open('/proc/%d/mem'%pid,'rb',buffering=0) as mem:
  for name,offset in offsets.items():
   mem.seek(base+offset);raw=mem.read(4);out['addresses'][name]=base+offset;out['values'][name]=struct.unpack('<i',raw)[0]
 out['result']='read'
except OSError as e:out.update(result='mem-error',error=str(e))
out['after']=ident();out['same_identity_after']=out['after'].get('starttime')==starttime
print(json.dumps(out))'''


def interpret(values):
    """The constructor contract: ready=1/attempted=1/last_result=0 is ready_mask 7."""
    if not values:
        return "unread"
    if values.get("ready") == 1 and values.get("attempted") == 1 and values.get("last_result") == 0:
        return "constructor-ready-mask-7"
    if values.get("attempted") == 0:
        return "constructor-not-attempted"
    return "constructor-failed-result-%s" % values.get("last_result")


def main():
    dylib = Path(sys.argv[1])
    print(json.dumps(status_offsets(dylib.read_bytes())))


if __name__ == "__main__":
    main()
