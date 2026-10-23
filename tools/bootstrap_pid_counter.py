"""Read the owned PID namespace counter without an outer-PID estimate."""


READ_COUNTER = r'''from pathlib import Path
import json,subprocess,sys
pid,start=sys.argv[1:]
p=Path('/proc')/pid
def identity():
 raw=(p/'stat').read_text();f=raw[raw.rindex(')')+2:].split()
 assert f[19]==start and f[0]!='Z','namespace leader changed'
 return f[19]
identity()
command=['nsenter','--target',pid,'--pid','--','/bin/cat','/proc/sys/kernel/ns_last_pid']
r=subprocess.run(command,capture_output=True,text=True,timeout=10)
identity()
assert r.returncode==0,r.stderr
print(json.dumps(dict(namespace_leader=int(pid),starttime=start,command=command,
                     exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,
                     ns_last_pid=int(r.stdout.strip()))))
'''
