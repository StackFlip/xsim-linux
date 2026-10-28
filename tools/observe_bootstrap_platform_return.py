#!/usr/bin/env python3
"""Passive platform-trace parsing and mapped-provider authentication.

No attachment or signal delivery. Raw results never imply public return proof.
"""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def parse_line(line):
    marker='XSIM_PROC_PLATFORM '
    if marker not in line:return None
    fields=dict(word.split('=',1) for word in line.split(marker,1)[1].split())
    for name in ['seq','host_pid','host_tid','clock_result','mono_sec','mono_nsec','call','pid','flavor','size','result']:
        if name in fields:fields[name]=int(fields[name])
    for name in ['caller_pc','arg','buffer']:fields[name]=int(fields[name],16)
    assert fields['call']==2 and fields['flavor']==30
    assert fields['phase'] in ('entry','exit')
    return fields


def pair_events(lines):
    pending={};pairs=[]
    for line in lines:
        row=parse_line(line)
        if row is None:continue
        key=tuple(row[k] for k in ['host_pid','host_tid','seq'])
        if row['phase']=='entry':
            assert key not in pending,'duplicate entry'
            pending[key]=row
        else:
            entry=pending.pop(key)
            for k in ['caller_pc','call','pid','flavor','arg','buffer','size']:assert entry[k]==row[k],k
            pairs.append(dict(entry=entry,exit=row))
    return dict(pairs=pairs,unmatched_entries=list(pending.values()))


def mapped_proofs(process,maps,state,authenticate):
    """Join live mapped bytes to original consumer and installed adapter pins."""
    pins={'/libsystem_containermanager.dylib':'2167eab207b1773a78f81a46b8ae9eb960eb3767a502f3dae216505eb7967260',
          '/libxsim_kernel.dylib':state['providers']['libxsim_kernel_sim.dylib'],
          '/libsystem_kernel.dylib':state['providers']['libsystem_kernel.dylib']}
    proofs={}
    from tools.observe_bootstrap_client_identity import sha
    for suffix,pin in pins.items():
        rows=[l for l in maps.splitlines() if 'r-x' in l and l.endswith(suffix)]
        if not rows:continue
        mapped=rows[0].split(maxsplit=5)[5]
        digest=sha(Path('/proc',str(process['pid']),'root')/mapped.lstrip('/'))
        if suffix=='/libsystem_containermanager.dylib':
            reference=Path('/mnt/DATA/xsim-linux-cache/bootstrap-client-identity-20261028-r1/original-consumers/libsystem_containermanager.dylib')
            if reference.exists():assert digest==sha(reference)
            assert digest==pin
        else:assert digest==pin
        proofs[suffix]=authenticate(process,maps,suffix,digest)
    return proofs


def refresh(run_root,state_path):
    """Authenticate later loaded consumer maps within previously pinned lifetimes."""
    from tools import run_bootstrap_lsd_user_container as c
    import time
    state=json.loads(Path(state_path).read_text())
    rows={r['pid']:r for r in c.census()}
    result=[]
    for receipt in Path(run_root).glob('identity-*.json'):
        old=json.loads(receipt.read_text());process=old['process']
        if process['pid'] not in rows:continue
        current=rows[process['pid']]
        if current['state']=='Z':continue
        if current['start']!=process['start'] or current['argv']!=process['argv']:
            result.append(dict(original_receipt=str(receipt),refusal='lifetime or argv changed',process=process,current=current))
            continue
        maps=Path('/proc',str(process['pid']),'maps').read_text()
        proofs=mapped_proofs(current,maps,state,c.authenticate_original)
        result.append(dict(process=current,maps=maps,proofs=proofs,original_receipt=str(receipt),provider_sha256=state['source_snapshot_sha256'],unix_time=time.time()))
    return result

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('log',type=Path);p.add_argument('output',type=Path);p.add_argument('--state',type=Path)
    a=p.parse_args()
    result=refresh(a.log,a.state) if a.state else pair_events(a.log.read_text(errors='replace').splitlines())
    with a.output.open('x') as stream:stream.write(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
