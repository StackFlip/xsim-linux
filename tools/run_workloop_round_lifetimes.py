"""Bounded round-eight schedule; stop on new faults or unannounced work."""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import workloop_wait_round as r
from tools.summarize_workloop_round import summarize
from tools import run_image_cache_lifetime as common
# A stopped on the oversized-message no-spin gate; measure B independently.
JOBS=(('b1','b-first',True),('b1','b-second',True),('b1','b-off',False))

def problems(s):
    issues=[]
    if 'times' not in s:issues.append('missing recognition boundaries')
    if s['result'].get('reason')!='second-boot Settings first frame' or s['result'].get('exit_code')!=0:issues.append('recognition result failed')
    if not all(s['initializers'].values()):issues.append('missing ready_mask=7')
    if s['unannounced']:issues.append('safety timeout discovered work')
    for row in s['fatal_lines']:
        if any(sig in row['line'] for sig in ('SIGSEGV','SIGILL','SIGABRT','SIGBUS','SIGFPE')) and 'iconservices' not in row['line']:
            issues.append('fatal: '+row['line'])
    if s.get('server',{}).get('overflow') or s.get('server',{}).get('dropped'):issues.append('incomplete timing record')
    return issues

def run():
    common.EVIDENCE=r.EVIDENCE
    os.environ['XSIM_TIMING_WRAPPER']=str(r.ROOT/'tools/workloop_wait_round.py')
    os.environ['XSIM_TIMING_START_LIMIT']='7'
    for variant,name,enabled in JOBS:
        os.environ['XSIM_R8_VARIANT']=variant;r.configure(variant)
        r.runner.run(name,enabled)
        s=summarize(name);issues=problems(s)
        common.note(name+' measured summary '+json.dumps(dict(times=s.get('times'),unannounced=len(s['unannounced']),issues=issues)))
        if issues:raise RuntimeError('stopping changed adapter: '+repr(issues))
if __name__=='__main__':run()
