#!/usr/bin/env python3
"""Passive validator lifetime samples and exact isolated validator replay.

No ptrace, signals or guest-memory reads. Samples are observations, not wait
returns; only the direct child's Popen wait status is authoritative.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

TC=Path('/mnt/DATA/xsim-linux-cache/evidence/native-lsd-embedded-info-verifier-20261024-r1/toolchain-v2')
MANIFEST='69d8458f78577f9c07d72ea2e12afc92f1708489395062cfd8f53a2ed7d605fc'
IMAGE='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
ROOT_CERT='/mnt/DATA/xsim-linux-cache/native-apple-software-signing-v55-inputs-r1/AppleIncRootCertificate.cer'

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def invocation(image):
    args=[str(TC/'lib/native/ld-linux-x86-64.so.2'),'--library-path',str(TC/'lib/native'),str(TC/'bin/python3.12'),'-S','-B','-P',str(TC/'tools/validate_apple_software_signing_v2.py'),'--image',str(image),'--root',ROOT_CERT,'--evaluation-time','2026-10-20T15:52:37.504747+00:00','--toolchain-manifest',str(TC/'snapshot.json'),'--representation','standalone-file']
    env=dict(LC_ALL='C',PYTHONUTF8='1',PYTHONCOERCECLOCALE='0',PYTHONHASHSEED='0',PYTHONHOME=str(TC),PYTHONPATH=str(TC)+':'+str(TC/'lib/python3.12/site-packages'),OPENSSL_CONF=str(TC/'config/openssl.cnf'),OPENSSL_MODULES=str(TC/'lib/native'))
    return args,env

def sample(pid,proc=Path('/proc')):
    p=proc/str(pid);before=(p/'stat').read_text();fields=before[before.rindex(')')+2:].split()
    row=dict(pid=int(pid),start=fields[19],ppid=int(fields[1]),state=fields[0],unix_time=time.time())
    for name in ['cmdline','environ','status','maps','wchan','syscall']:
        try:row[name]=(p/name).read_bytes().decode(errors='replace')
        except OSError as e:row[name+'_error']=str(e)
    for name in ['exe','cwd']:
        try:row[name]=os.readlink(p/name)
        except OSError as e:row[name+'_error']=str(e)
    row['fds']={}
    for fd in (p/'fd').iterdir():
        try:row['fds'][fd.name]=os.readlink(fd)
        except OSError:pass
    row['tasks']={}
    for task in (p/'task').iterdir():
        try:row['tasks'][task.name]={n:(task/n).read_text() for n in ['stat','syscall','wchan','children']}
        except OSError:pass
    after=(p/'stat').read_text();assert after[after.rindex(')')+2:].split()[19]==row['start']
    return row

def watch(stop,out,server):
    with Path(out).open('x') as f:
        while not stop.is_set():
            for p in Path('/proc').iterdir():
                if not p.name.isdigit():continue
                try:
                    argv=(p/'cmdline').read_bytes()
                    if str(TC).encode() not in argv and (p/'comm').read_text().strip()!='darlingserver':continue
                    row=sample(p.name)
                    if row['ppid']!=server:continue
                    row['executable_sha256']=sha(p/'exe')
                    f.write(json.dumps(row)+'\n');f.flush()
                except (OSError,AssertionError):continue
            stop.wait(.2)

def replay(image,out):
    assert sha(TC/'snapshot.json')==MANIFEST
    assert sha(image)==IMAGE
    out=Path(out);out.mkdir(exist_ok=False)
    args,env=invocation(image)
    receipt=dict(argv=args,environment=env,image_sha256=sha(image),manifest_sha256=MANIFEST,unix_time=time.time())
    started=time.monotonic()
    with (out/'stdout.json').open('xb') as stdout,(out/'stderr').open('xb') as stderr,(out/'samples.jsonl').open('x') as samples:
        child=subprocess.Popen(args,env=env,stdout=stdout,stderr=stderr)
        receipt['child_pid']=child.pid
        while child.poll() is None and time.monotonic()-started<60:
            try:samples.write(json.dumps(sample(child.pid))+'\n');samples.flush()
            except (OSError,AssertionError):pass
            time.sleep(.2)
        receipt['timed_out']=child.poll() is None
        if receipt['timed_out']:child.kill()
        receipt['wait_returncode']=child.wait()
    receipt['elapsed']=time.monotonic()-started
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('--image',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();replay(a.image,a.output)
if __name__=='__main__':main()
