"""Owned token-service lifetimes with preflight and five-start limit."""
import json
import subprocess
import sys
import time
from tools import build_token_server as build, run_v1_base as base
CONTAINER='xsim-clean-token-r1'
def other_live():
 names=subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).splitlines()
 found=[]
 for name in names:
  if name.startswith('xsim-') and name!=CONTAINER:
   text=subprocess.check_output(['docker','top',name,'-eo','pid,comm'],text=True)
   if any(line.split() and line.split()[-1] in ('darlingserver','launchd','launchd_sim') for line in text.splitlines()):found.append(name)
 return found

def run(name,variant):
 if variant not in ('shadow2','candidate','candidate2') or not name.startswith('r') or not name[1:].isdigit():raise ValueError('rN shadow|candidate')
 if len(list(build.EVIDENCE.glob('r*-launch.json')))>=5:raise ValueError('five starts exhausted')
 base.EVIDENCE=build.EVIDENCE;base.BASE=build.ROOT;base.BUILD=build.ROOT/('b-'+variant);base.CONTAINER=CONTAINER
 base.common.EVIDENCE=build.EVIDENCE
 def wait():
  while True:
   names=other_live()
   if not names:return
   base.common.note('waiting for other owners '+repr(names));time.sleep(20)
 wait()
 original=base.common.command
 def command(label,args,**kwargs):
  if label.endswith('-launch'):
   wait()
   original(name+'-memory',['free','-b'])
   original(name+'-other-containers',['docker','ps'])
   original(name+'-final-floor',[sys.executable,'tools/disk_floor.py'])
  return original(label,args,**kwargs)
 base.common.command=command
 def sampler():
  args=base.helper('xsim-token-cpu');args[-1:-1]=['-v',str(base.REPO)+':'+str(base.REPO)];return args
 base.sampler_command=sampler
 return base.run(name)
if __name__=='__main__':run(sys.argv[1],sys.argv[2])
