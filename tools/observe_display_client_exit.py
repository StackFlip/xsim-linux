"""Observe a single already-executed client; never change its arguments or environment."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import signal
from types import SimpleNamespace
import time


def script(pid, sites=()):
    commands=''.join('break *0x%x\ncommands\nsilent\ndisable $_hit_bpnum\nset $xsim_break_hit=1\npython capture("project_site_0x%x")\nend\n' % (site,site) for site in sites)
    return '''set architecture i386:x86-64
set pagination off
set confirm off
set print thread-events off
handle SIG35 nostop noprint pass
handle SIGTRAP nostop noprint pass
python
import gdb,json,os,time
pid=PID

def capture(kind):
    print('XSIM_EXIT_OBSERVATION '+kind+' '+str(time.time()))
    for command in ['info registers','bt 32','x/128gx $rsp','x/s $rax','info proc mappings']:
        try: print(gdb.execute(command,to_string=True))
        except Exception as e: print(str(e))
    for name in ['stat','status','maps','environ','cmdline']:
        try: print('PROC '+name+' '+open('/proc/%d/'%pid+name,'rb').read().hex())
        except Exception as e: print(str(e))

end
attach PID
SITESpython
action='continue'
while gdb.selected_inferior().pid:
    gdb.set_convenience_variable('xsim_break_hit',gdb.Value(0))
    gdb.execute(action)
    if gdb.selected_inferior().pid:
        action='signal 0' if int(gdb.parse_and_eval('$xsim_break_hit')) else 'continue'
        capture('stopped')
end
'''.replace('PID',str(pid)).replace('SITES',commands)


def observe(pid, output, timeout=180, sites_override=None):
    if ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0):
        raise OSError(ctypes.get_errno(),'PR_SET_CHILD_SUBREAPER')
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    proc=Path('/proc')/str(pid)
    before=(proc/'stat').read_text().rsplit(')',1)[1].split()[19]
    (output/'before.json').write_text(json.dumps(dict(pid=pid,birth=before,argv=(proc/'cmdline').read_bytes().hex(),maps=(proc/'maps').read_text(),unix=time.time()),indent=2))
    sites=[]
    for line in (proc/'maps').read_text().splitlines():
        parts=line.split()
        if 'XsimRuntimeHostInitSim.dylib' in line and int(parts[2],16)==0:
            image=Path(parts[-1])
            if hashlib.sha256(image.read_bytes()).hexdigest()!='400bbfd7e06add45e2e429fdaa960d5aed2c4c0d9fcd43c7d21cf828d081532e':
                raise ValueError('initializer differs from the frozen disassembly')
            base=int(parts[0].split('-')[0],16);sites=[base+v for v in (0xea0,0xf20,0xf35)];break
    if sites_override is not None: sites=sites_override
    source=output/'observer.gdb';source.write_text(script(pid,sites))
    start=time.time()
    with (output/'stdout').open('w') as out,(output/'stderr').open('w') as err:
        try:
            result=subprocess.run(['gdb','-q','-nx','-batch','-x',str(source)],stdout=out,stderr=err,timeout=timeout)
        except subprocess.TimeoutExpired:
            result=SimpleNamespace(returncode=-signal.SIGKILL)
            err.write('observer deadline; subprocess.run killed and waited for debugger\n')
    reaped=[]
    for child in Path('/proc').iterdir():
        if not child.name.isdigit():continue
        try:
            fields=(child/'stat').read_text().rsplit(')',1)[1].split()
            if int(fields[1])==os.getpid() and (child/'comm').read_text().strip()=='gdb':
                if fields[0]!='Z':os.kill(int(child.name),signal.SIGTERM)
                reaped.append(os.waitpid(int(child.name),0))
        except (OSError,ValueError):pass
    (output/'debugger-helper-waits.json').write_text(json.dumps(reaped))
    (output/'result.json').write_text(json.dumps(dict(command=['gdb','-q','-nx','-batch','-x',str(source)],exit_code=result.returncode,started_unix=start,finished_unix=time.time(),observer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),indent=2))
    return result.returncode


def watch(target,output):
    start=time.monotonic()
    while time.monotonic()-start<180:
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():continue
            try:
                argv=(p/'cmdline').read_bytes().split(b'\0')[0].decode()
                maps=(p/'maps').read_text()
                if argv==target and 'XsimRuntimeHostInitSim.dylib' in maps:
                    return observe(int(p.name),output)
            except (OSError,UnicodeError):pass
        time.sleep(.005)
    raise RuntimeError('no matching executed client with mapped frozen initializer')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--pid',type=int);parser.add_argument('--target');parser.add_argument('--output',required=True);a=parser.parse_args()
    raise SystemExit(observe(a.pid,a.output) if a.pid else watch(a.target,a.output))
