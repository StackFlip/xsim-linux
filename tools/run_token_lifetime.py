"""Owned token-service lifetimes with preflight and five-start limit."""
import json
import re
import subprocess
import sys
import time
from tools import build_token_server as build, run_v1_base as base
CONTAINER='xsim-clean-token-claude'
def other_live():
 names=subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).splitlines()
 found=[]
 for name in names:
  if name.startswith('xsim-') and name!=CONTAINER:
   text=subprocess.check_output(['docker','top',name,'-eo','pid,comm'],text=True)
   if any(line.split() and line.split()[-1] in ('darlingserver','launchd','launchd_sim') for line in text.splitlines()):found.append(name)
 return found

# r3 used the frozen copy in 'observer'; later lifetimes use 'observer2' (probes).
OBSERVER=build.ROOT/'observer2'
def crash_observer(name,count=3):
 """Frozen icon crash observer (tools/icon_crash_*.py, qualified by
 tests/test_icon_crash_observer.py) run as root inside the owned container."""
 out=build.ROOT/(name+'-crash')
 return out,['docker','exec','--user','root','--env','PYTHONPATH='+str(OBSERVER),CONTAINER,
  'python3','-B',str(OBSERVER/'tools/icon_crash_launch_observer.py'),str(out),str(count)]

def starts(evidence=None):
 # Only rN-launch.json is a controller start; rN-floor-launch.json is the
 # disk-floor receipt taken just before it and must not count.
 return sorted(p.name for p in (evidence or build.EVIDENCE).glob('r*-launch.json') if re.fullmatch(r'r\d+-launch\.json',p.name))

def run(name,variant,observe=False):
 if variant not in build.VARIANTS or not name.startswith('r') or not name[1:].isdigit():raise ValueError('rN shadow|candidate')
 if len(starts())>=5:raise ValueError('five starts exhausted')
 base.EVIDENCE=build.EVIDENCE;base.BASE=build.ROOT;base.BUILD=build.ROOT/('b-'+variant);base.CONTAINER=CONTAINER
 base.common.EVIDENCE=build.EVIDENCE
 def wait():
  while True:
   names=other_live()
   if not names:return
   base.common.note('waiting for other owners '+repr(names));time.sleep(20)
 wait()
 original=base.common.command
 observer={}
 def command(label,args,**kwargs):
  if label==name+'-launch':
   wait()
   original(name+'-memory',['free','-b'])
   original(name+'-other-containers',['docker','ps'])
   original(name+'-final-floor',[sys.executable,'tools/disk_floor.py'])
   if observe:
    out,argv=crash_observer(name)
    observer['out']=out
    observer['log']=(build.EVIDENCE/(name+'-crash-observer.log')).open('w')
    observer['proc']=subprocess.Popen(argv,stdout=observer['log'],stderr=subprocess.STDOUT)
    base.common.note(name+' crash observer started: '+repr(argv))
  if label.endswith('-final-top') and observer:
   proc=observer.pop('proc')
   subprocess.run(['docker','exec','--user','root',CONTAINER,'touch',str(observer['out']/'stop')],check=False)
   try:status=proc.wait(timeout=120)
   except subprocess.TimeoutExpired:
    proc.terminate();status=proc.wait(timeout=30)
   observer['log'].close()
   base.common.note(name+' crash observer exit '+str(status))
  return original(label,args,**kwargs)
 base.common.command=command
 def sampler():
  args=base.helper('xsim-token-cpu-claude');args[-1:-1]=['-v',str(base.REPO)+':'+str(base.REPO)];return args
 base.sampler_command=sampler
 return base.run(name)
if __name__=='__main__':run(sys.argv[1],sys.argv[2],observe=sys.argv[3:]==['crash'])
