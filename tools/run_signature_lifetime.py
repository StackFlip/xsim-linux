"""Own v1 signature-round lifetimes, using the existing qualified controller."""
import json
import subprocess
import sys
import time
from pathlib import Path
from tools import run_v1_base as base
from tools import build_signature_server as build

CONTAINER='xsim-clean-signature-p1'


def other_live():
    names=subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).splitlines()
    found=[]
    for name in names:
        if name.startswith('xsim-') and name!=CONTAINER:
            text=subprocess.check_output(['docker','top',name,'-eo','pid,comm'],text=True)
            if any(line.split() and line.split()[-1] in ('darlingserver','launchd','launchd_sim') for line in text.splitlines()):
                found.append(name)
    return found


def run(name,variant):
    if variant not in ('control','shadow','candidate','shadow2','candidate2','shadow3','candidate3','shadow4','candidate4') or not name.startswith('r') or not name[1:].isdigit():
        raise ValueError('expected rN and control, shadow or candidate')
    base.EVIDENCE=build.EVIDENCE
    base.BASE=build.ROOT
    base.BUILD=build.BASE if variant=='control' else build.ROOT/('b-'+variant)
    base.CONTAINER=CONTAINER
    def sampler():
        args=base.helper("xsim-signature-cpu")
        args[-1:-1]=["-v",str(base.REPO)+":"+str(base.REPO)]
        return args
    base.sampler_command=sampler
    original=base.common.command
    def command(label,args,**kwargs):
        if label.endswith('-launch'):
            while True:
                names=other_live()
                if not names:break
                base.common.note('waiting for other owners: '+repr(names))
                time.sleep(20)
        return original(label,args,**kwargs)
    base.common.command=command
    return base.run(name)


if __name__=='__main__':run(sys.argv[1],sys.argv[2])
