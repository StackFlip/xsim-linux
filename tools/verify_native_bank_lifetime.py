#!/usr/bin/env python3
"""Prove BANK task-death and survivor ownership in one existing isolated server."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import selectors
import subprocess
import time
import uuid

from verify_native_bank import verify


def run(command):
    start=time.monotonic()
    result=subprocess.run(command,capture_output=True,text=True,timeout=40)
    return {'command':command,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'elapsed_seconds':time.monotonic()-start}


def server_pid(container,prefix):
    processes=run(['docker','exec',container,'ps','-e','-o','pid=,stat=,args='])
    matches=[int(line.split()[0]) for line in processes['stdout'].splitlines()
             if 'darlingserver '+prefix+' ' in line and not line.split()[1].startswith('Z')]
    if len(matches)!=1:raise RuntimeError('Expected one live server for explicit prefix: '+processes['stdout'])
    return matches[0]


def counters(container,pid):
    result=run(['docker','exec','--user','root',container,'timeout','--kill-after=5','20','gdb','-q','-batch',
                '-ex','set pagination off','-ex','attach '+str(pid),
                '-ex','printf "XSIM_BANK_COUNTERS %llu %llu %llu\\n", xsim_bank_created_values, xsim_bank_released_values, xsim_bank_live_values',
                '-ex','p values','-ex','p values ? values->holder->active : -1',
                '-ex','p values ? ((struct dtape_task*)((char*)values->holder - (long)&((struct dtape_task*)0)->xnu_task))->saved_pid : 0',
                '-ex','detach'])
    match=re.search(r'XSIM_BANK_COUNTERS (\d+) (\d+) (\d+)',result['stdout'])
    if not match or result['exit_code']:raise RuntimeError('Cannot read actual server counters: '+str(result))
    result['created'],result['released'],result['live']=map(int,match.groups())
    return result


def settled(container,pid):
    observations=[]
    for _ in range(5):
        value=counters(container,pid);observations.append(value)
        if value['live']==0 and value['created']==value['released']:return observations
        time.sleep(.1)
    raise RuntimeError('Voucher references did not settle: '+str(observations))


def main(args):
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    identity=['--user',args.user] if args.user else []
    base=['docker','exec',*identity,'--env','DPREFIX='+args.prefix,args.container,'timeout','--kill-after=5','30','darling','shell',args.binary]
    record={'container':args.container,'prefix':args.prefix,'gui_boot_verified':False,'passed':False}
    receiver=None;gate=output/'donor-exited';gate.unlink(missing_ok=True)
    try:
        pid=server_pid(args.container,args.prefix);record['server_pid']=pid
        record['initial_counters']=settled(args.container,pid)
        record['lifecycle']=run(base)
        if record['lifecycle']['exit_code']:raise RuntimeError('Lifecycle probe failed')
        record['orphan']=run([*base,'orphan'])
        if record['orphan']['exit_code'] or 'abandoned_bank_send_right=' not in record['orphan']['stdout']:raise RuntimeError('Unclean exit probe failed')
        record['after_abandoned_exit']=settled(args.container,pid)
        if not verify(args.container,args.prefix,args.binary,output/'roundtrip',args.user):raise RuntimeError('Independent process roundtrip failed')
        record['after_roundtrip']=settled(args.container,pid)
        name='org.xsim.bank.survivor.'+uuid.uuid4().hex
        relative=gate.relative_to(Path(__file__).resolve().parents[1])
        darwin_gate='/Volumes/SystemRoot/workspace/'+str(relative)
        command=[*base,'receive-survivor',name,darwin_gate]
        receiver=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        selector=selectors.DefaultSelector();selector.register(receiver.stdout,selectors.EVENT_READ)
        lines=[];ready=False;deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            if not selector.select(.1):
                if receiver.poll() is not None:break
                continue
            line=receiver.stdout.readline()
            if not line:break
            lines.append(line)
            if line.startswith('READY '):ready=True;break
        selector.close()
        if not ready:raise RuntimeError('Survivor receiver not ready')
        record['departed_sender']=run([*base,'send-exit',name])
        if record['departed_sender']['exit_code']:raise RuntimeError('Departed sender failed')
        donor=re.search(r'actual_sender_pid=(\d+)',record['departed_sender']['stdout'])
        if not donor:raise RuntimeError('Missing actual donor pid')
        record['departed_donor_pid']=int(donor.group(1))
        record['retained_after_donor_exit']=counters(args.container,pid)
        retained=record['retained_after_donor_exit']
        # GDB observations directly read actual task_t behind the sole retained value.
        if retained['live']!=1 or not re.search(r'\$2 = (?:false|0)',retained['stdout']) or not re.search(r'\$3 = '+donor.group(1)+r'\b',retained['stdout']):
            raise RuntimeError('Expected actual inactive donor identity retained by recipient')
        gate.write_text('Coordinator observed sender exit 0 and actual donor task inactive.\n')
        tail,errors=receiver.communicate(timeout=35)
        record['survivor_receiver']={'command':command,'exit_code':receiver.returncode,'stdout':''.join(lines)+tail,'stderr':errors}
        if receiver.returncode or 'departed_donor_survivor=1' not in record['survivor_receiver']['stdout']:raise RuntimeError('Survivor recipient failed')
        record['final_counters']=settled(args.container,pid)
        record['final_server_pid']=server_pid(args.container,args.prefix)
        if record['final_server_pid']!=pid:raise RuntimeError('Server restarted during lifetime proof')
        record['binary_sha256']=hashlib.sha256(Path('.cache/native-xpc-shmem/bank_voucher_probe').read_bytes()).hexdigest()
        record['passed']=True
    except Exception as error:
        record['error']=str(error)
    finally:
        if receiver and receiver.poll() is None:
            receiver.terminate();receiver.communicate(timeout=10)
        (output/'verification.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2));return 0 if record['passed'] else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container',required=True);parser.add_argument('--prefix',required=True)
    parser.add_argument('--user',help='Explicit Linux user who owns the Darling prefix')
    parser.add_argument('--binary',default='/Volumes/SystemRoot/workspace/.cache/native-xpc-shmem/bank_voucher_probe')
    parser.add_argument('--output',type=Path,default=Path('.cache/evidence/bank-voucher-lifetime'))
    raise SystemExit(main(parser.parse_args()))
