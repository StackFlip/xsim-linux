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


def script(pid, sites=(), environment=False):
    commands=''.join('break *0x%x\ncommands\nsilent\ndisable $_hit_bpnum\nset $xsim_break_hit=1\npython capture("project_site_0x%x")\nend\n' % (site,site) for site in (() if environment else sites))
    if environment:
        commands = 'python\n' + environment_breakpoints(sites) + '\nend\n'
    return '''set architecture i386:x86-64
set pagination off
set confirm off
set print thread-events off
handle SIG35 nostop noprint pass
handle SIGTRAP stop print pass
python
import gdb,json,os,time
pid=PID
observer_state=dict(detach=False,event=None)
def stopped(event):
    observer_state['event']=event
gdb.events.stop.connect(stopped)

def capture(kind):
    print('XSIM_EXIT_OBSERVATION '+kind+' '+str(time.time()))
    for command in ['info registers','bt 32','x/128gx $rsp','x/s $rax','x/s $rsi','x/s $rdx','x/s $rcx','info proc mappings']:
        try: print(gdb.execute(command,to_string=True))
        except Exception as e: print(str(e))
    for name in ['stat','status','maps','environ','cmdline']:
        try: print('PROC '+name+' '+open('/proc/%d/'%pid+name,'rb').read().hex())
        except Exception as e: print(str(e))

end
attach PID
SITESpython
print('XSIM_ATTACHED',flush=True)
action='continue'
while gdb.selected_inferior().pid:
    gdb.set_convenience_variable('xsim_break_hit',gdb.Value(0))
    observer_state['event']=None
    gdb.execute(action)
    if observer_state['detach'] and gdb.selected_inferior().pid:
        gdb.execute('detach')
        print('XSIM_DETACHED',flush=True)
        break
    if gdb.selected_inferior().pid:
        hit=int(gdb.parse_and_eval('$xsim_break_hit'))
        if hit:
            action='signal 0'
        else:
            code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'))
            print('XSIM_SIGNAL '+str(signo)+' code='+str(code),flush=True)
            action='signal 0' if signo==5 and code in (2,4) else 'continue'
            if signo not in (5,35):
                capture('stopped')
                gdb.execute('detach')
                print('XSIM_DETACHED',flush=True)
                break
end
'''.replace('PID',str(pid)).replace('SITES',commands)


def environment_breakpoints(sites):
    """Read only key import, packing and the original xpcproxy exec reply."""
    return r'''
class EnvBreakpoint(gdb.Breakpoint):
    def __init__(self, address, register, blob=False):
        super().__init__('*0x%x' % address, type=gdb.BP_HARDWARE_BREAKPOINT)
        self.register, self.blob = register, blob
    def stop(self):
        gdb.set_convenience_variable('xsim_break_hit', gdb.Value(1))
        print('XSIM_ENV_HIT '+str(self.number), flush=True)
        try:
            address = int(gdb.parse_and_eval('$'+self.register))
            inferior = gdb.selected_inferior()
            if self.blob:
                header = bytes(inferior.read_memory(address, 156))
                size = int.from_bytes(header[:4], 'little')
                if not 156 <= size <= 1048576: return True
                raw = bytes(inferior.read_memory(address, size))
                if b'ls-client-logged-sim' not in raw: return True
                print('XSIM_ENV_BLOB '+raw.hex())
            else:
                raw = bytes(inferior.read_memory(address, 23))
                if not raw.startswith(b'XSIM_RUNTIME_HOST_INIT'): return True
            capture('environment_site_0x%x' % int(self.location[1:],16))
            gdb.set_convenience_variable('xsim_break_hit', gdb.Value(1))
            if self.blob:
                observer_state['detach'] = True
            return True
        except Exception as error:
            print('ENV_READ_ERROR '+repr(error))
            return True
''' + '\n'.join('EnvBreakpoint(%d, %r, %r)' % tuple(row) for row in sites)


def observe(pid, output, timeout=180, sites_override=None, environment=False):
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
    source=output/'observer.gdb';source.write_text(script(pid,sites,environment))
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


def require_environment_capture():
    raise RuntimeError('environment observer failed multithreaded Darling captures; three attempts exhausted in display-client-environment-20261028-r1')


def watch(target,output,environment=False):
    if environment: require_environment_capture()
    start=time.monotonic()
    while time.monotonic()-start<180:
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():continue
            try:
                argv=(p/'cmdline').read_bytes().split(b'\0')[0].decode()
                maps=(p/'maps').read_text()
                if (argv==target or (environment and argv=='launchd_sim')) and (environment or 'XsimRuntimeHostInitSim.dylib' in maps):
                    if environment:
                        image=Path(target.removeprefix('/Volumes/SystemRoot'))
                        if hashlib.sha256(image.read_bytes()).hexdigest() != '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3':
                            raise ValueError('original launchd image mismatch')
                        base=next(int(line.split('-')[0],16) for line in maps.splitlines() if str(image.resolve()) in line and int(line.split()[2],16)==16384)
                        sites=[(base+0x3696,'rsi',False),(base+0x1dc72,'rdi',True)]
                        return observe(int(p.name),output,sites_override=sites,environment=True)
                    return observe(int(p.name),output)
            except (OSError,UnicodeError):pass
        time.sleep(.005)
    raise RuntimeError('no matching executed client with mapped frozen initializer')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--environment',action='store_true');parser.add_argument('--pid',type=int);parser.add_argument('--target');parser.add_argument('--output',required=True);a=parser.parse_args()
    raise SystemExit(observe(a.pid,a.output) if a.pid else watch(a.target,a.output,a.environment))
