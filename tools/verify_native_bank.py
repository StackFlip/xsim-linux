#!/usr/bin/env python3
"""Check real independent Darwin BANK-voucher transport in an explicit prefix."""
import argparse
import hashlib
import json
from pathlib import Path
import selectors
import subprocess
import time
import uuid


def verify(container,prefix,binary,output,user=None):
    output.mkdir(parents=True,exist_ok=True)
    name='org.xsim.bank.'+uuid.uuid4().hex
    identity=['--user',user] if user else []
    base=['docker','exec',*identity,'--env','DPREFIX='+prefix,container,'timeout','--kill-after=5','30','darling','shell',binary]
    start=time.monotonic()
    receiver=subprocess.Popen([*base,'receive',name],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    lines=[];ready=False
    selector=selectors.DefaultSelector();selector.register(receiver.stdout,selectors.EVENT_READ)
    deadline=start+10
    while time.monotonic()<deadline:
        if not selector.select(.1):
            if receiver.poll() is not None:break
            continue
        line=receiver.stdout.readline()
        if not line:break
        lines.append(line)
        if line.startswith('READY '):ready=True;break
    selector.close()
    sender=None
    if ready:
        sender=subprocess.run([*base,'send',name],capture_output=True,text=True,timeout=35)
    else:
        receiver.terminate()
    tail,errors=receiver.communicate(timeout=35)
    record={'container':container,'prefix':prefix,'service':name,'binary':binary,'commands':{'receiver':[*base,'receive',name],'sender':[*base,'send',name]},
            'elapsed_seconds':time.monotonic()-start,'ready':ready,'receiver':{'exit_code':receiver.returncode,'stdout':''.join(lines)+tail,'stderr':errors},
            'sender':{'exit_code':sender.returncode,'stdout':sender.stdout,'stderr':sender.stderr} if sender else None,
            'gui_boot_verified':False}
    record['passed']=bool(ready and sender and sender.returncode==0 and receiver.returncode==0 and 'cross_process_bank_roundtrip=1' in sender.stdout and 'real_recipient_redeem=1' in record['receiver']['stdout'])
    (output/'verification.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2));return record['passed']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container',required=True)
    parser.add_argument('--user',help='Explicit Linux user who owns the Darling prefix')
    parser.add_argument('--prefix',required=True)
    parser.add_argument('--binary',default='/Volumes/SystemRoot/workspace/.cache/native-xpc-shmem/bank_voucher_probe')
    parser.add_argument('--output',type=Path,default=Path('.cache/evidence/bank-voucher-cross-process'))
    args=parser.parse_args();raise SystemExit(0 if verify(args.container,args.prefix,args.binary,args.output,args.user) else 1)
