#!/usr/bin/env python3
"""Passive identity collection and qualified hardware sites in original SimulatorHID."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

SITES={'decode':0x5e3c,'service':0x9b91,'dispatch':0x814d}

def census():
    rows=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            fields=(p/'stat').read_text().rsplit(')',1)[1].split(); maps=(p/'maps').read_text()
            if fields[0]=='Z' or '/RuntimeRoot/' not in maps:continue
            rows.append(dict(pid=int(p.name),birth=fields[19],argv=(p/'cmdline').read_bytes().decode().replace('\0',' '),maps=maps,status=(p/'status').read_text(),namespace=os.readlink(p/'ns/pid')))
        except (FileNotFoundError,ProcessLookupError):pass
    return rows

def identity(pid,birth):
    p=Path('/proc')/str(pid)
    assert (p/'stat').read_text().rsplit(')',1)[1].split()[19]==birth
    row=next(r for r in census() if r['pid']==pid)
    assert row['argv'].strip().endswith('/usr/libexec/backboardd')
    return row

def passive_identity(row):
    """Authenticate mapped backboardd bytes and lifetime without attaching."""
    from observer_mapped_image import checked_image_site
    row=identity(row['pid'],row['birth']);p=Path('/proc')/str(row['pid'])
    line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
    address=int(line.split('-')[0],16)
    image=p/'root'/line.split(maxsplit=5)[5].lstrip('/')
    digest=hashlib.sha256(image.read_bytes()).hexdigest()
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(a,n):mem.seek(a);return mem.read(n)
        row['original_backboardd_proof']=checked_image_site(row['pid'],row['maps'],'/RuntimeRoot/usr/libexec/backboardd',address,digest,read)
    assert identity(row['pid'],row['birth'])['namespace']==row['namespace']
    return row

def arm(sites):
    """Runs in GDB. Hardware breakpoints preserve Apple text bytes."""
    import gdb
    class Site(gdb.Breakpoint):
        def __init__(self,name,address):
            self.label=name
            super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=False)
        def stop(self):
            gdb.write('HID_SITE '+self.label+'\n')
            gdb.execute('info registers rip rdi rsi rdx rcx rax')
            gdb.execute('bt 12')
            return False
    for name,address in sites.items():Site(name,address)
    gdb.write('HID_OBSERVER_ARMED\n')

def gdb_command(pid,sites):
    module=Path(__file__).resolve()
    return ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off','-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass','-ex',"python import sys;sys.path.insert(0,"+repr(str(module.parent))+");import observe_display_backboardd_hid as h;h.arm("+repr(sites)+")",'-ex','continue','-ex','thread apply all bt 10','-ex','detach']

def attach(pid,birth):
    from observer_mapped_image import checked_image_site
    row=identity(pid,birth);p=Path('/proc')/str(pid)
    line=next(x for x in row['maps'].splitlines() if '/SimulatorHID.framework/SimulatorHID' in x and 'r-x' in x)
    base=int(line.split('-')[0],16)
    canonical=Path(line.split(maxsplit=5)[5]); digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
    sites={n:base+v for n,v in SITES.items()}
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(address,count):mem.seek(address);return mem.read(count)
        row['proof']={n:checked_image_site(pid,row['maps'],'/SimulatorHID.framework/SimulatorHID',v,digest,read) for n,v in sites.items()}
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(address,count):mem.seek(address);return mem.read(count)
        line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
        address=int(line.split('-')[0],16);canonical=Path(line.split(maxsplit=5)[5]);digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
        row['original_backboardd_proof']=checked_image_site(pid,row['maps'],'/RuntimeRoot/usr/libexec/backboardd',address,digest,read)
    assert identity(pid,birth)['namespace']==row['namespace']
    print(json.dumps(row),flush=True)
    return subprocess.call(gdb_command(pid,sites))

def initialization_command(pid, entry):
    from observe_display_hid_registrar import gdb_command as command
    return [arg.replace('r.selection_trace()', 'r.selection_trace('+repr([(entry,'backboardd_main')])+')') for arg in command(pid,True)]


def initialize(pid,birth):
    import signal
    from observe_display_hid_parent import main_address
    token=os.pidfd_open(pid)
    try:
        row=identity(pid,birth)
        signal.pidfd_send_signal(token,signal.SIGSTOP)
        end=time.monotonic()+3
        while Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0] not in ('T','t'):
            if time.monotonic()>end:raise TimeoutError('backboardd stop')
            time.sleep(.001)
        row=passive_identity(row)
        line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
        image=Path(f'/proc/{pid}/root')/line.split(maxsplit=5)[5].lstrip('/')
        entry=main_address(image,int(line.split('-')[0],16))
        print('INITIALIZATION_IDENTITY '+json.dumps(dict(identity=row,entry=entry)),flush=True)
        return subprocess.call(initialization_command(pid,entry))
    finally:
        try:signal.pidfd_send_signal(token,signal.SIGCONT)
        except ProcessLookupError:pass
        os.close(token)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--parent-watch',action='store_true');a.add_argument('--initialization',action='store_true');a.add_argument('--passive',action='store_true');a.add_argument('--pid',type=int);a.add_argument('--birth');args=a.parse_args()
    if args.initialization:raise SystemExit(initialize(args.pid,args.birth))
    if args.parent_watch:
        end=time.monotonic()+90
        while time.monotonic()<end:
            for row in census():
                if row['argv'].strip().split()[0].endswith('/sbin/launchd_sim') and '/RuntimeRoot/sbin/launchd_sim' in row['maps']:
                    from observer_mapped_image import checked_image_site
                    p=Path('/proc')/str(row['pid']);line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/sbin/launchd_sim') and 'r-x' in x);address=int(line.split('-')[0],16);canonical=Path(line.split(maxsplit=5)[5]);digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
                    with (p/'mem').open('rb',buffering=0) as mem:
                        def read(address,count):mem.seek(address);return mem.read(count)
                        row['original_launchd_proof']=checked_image_site(row['pid'],row['maps'],'/RuntimeRoot/sbin/launchd_sim',address,digest,read)
                    print(json.dumps(row),flush=True)
                    raise SystemExit(subprocess.call(gdb_command(row['pid'],{})))
            time.sleep(.02)
        raise SystemExit('original launchd_sim not observed')
    if args.pid and args.passive:
        print(json.dumps(passive_identity(dict(pid=args.pid,birth=args.birth))));raise SystemExit(0)
    if args.pid:raise SystemExit(attach(args.pid,args.birth))
    print(json.dumps(census()))
