"""Offline PC and per-thread CPU attribution for sample_process_stacks output."""
import argparse
import bisect
import json
from pathlib import Path
import re
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from xsim.macho import MachO


def mapped_offset(pc, maps):
    for line in maps.splitlines():
        fields=line.split(maxsplit=5)
        lo,hi=(int(x,16) for x in fields[0].split('-'))
        if lo<=pc<hi:
            return dict(path=fields[5] if len(fields)==6 else '',offset=pc-lo+int(fields[2],16),mapping=line)
    return dict(path='',offset=None)


def symbolize(pc,maps,images,cache,provider=None):
    row=dict(pc=hex(pc),**mapped_offset(pc,maps));path=row['path']
    if not path or row['offset'] is None:return row
    if path not in cache:
        try:
            source=Path(path)
            if not source.exists() and provider: source=Path(provider)/source.name
            raw=source.read_bytes();fat=0
            if raw[:4]==b'\xca\xfe\xba\xbe':
                for i in range(struct.unpack_from('>I',raw,4)[0]):
                    cpu,_,off,_,_=struct.unpack_from('>5I',raw,8+20*i)
                    if cpu==0x1000007:fat=off;break
            import hashlib
            digest=hashlib.sha256(raw).hexdigest()
            if digest!=images.get(path):raise ValueError('image digest differs from capture')
            m=MachO(raw);symbols=sorted((v,k) for k,v in m.symbols.items())
            cache[path]=(m,fat,symbols)
        except (OSError,ValueError) as error:cache[path]=str(error)
    value=cache[path]
    if isinstance(value,str):row['error']=value;return row
    m,fat,symbols=value;offset=row['offset']-fat
    for seg in m.segments:
        if seg.file_offset<=offset<seg.file_offset+seg.file_size:
            vm=seg.address+offset-seg.file_offset;row['vm']=hex(vm)
            index=bisect.bisect_right(symbols,(vm,chr(0x10ffff)))-1
            if index>=0:row.update(nearest_symbol=symbols[index][1],symbol_delta=vm-symbols[index][0])
            break
    return row


def summarize(root,provider=None):
    root=Path(root);images=json.loads((root/'images.json').read_text());rows=[];last={};cache={};hot={}
    for p in sorted(root.glob('sample-*.json')):
        data=json.loads(p.read_text());pcs={}
        for match in re.finditer(r'Thread \d+ [^\n]*\(LWP (\d+)\)[^\n]*:\n(.*?)(?=\nThread \d+ |\Z)',data['stdout'],re.S):
            tid,body=match.groups();rip=re.search(r'^rip\s+(0x[0-9a-f]+)',body,re.M)
            if rip:pcs[tid]=int(rip.group(1),16)
        for tid,pc in pcs.items():
            stat=data['before'].get(tid,{});prev=last.get(tid)
            ticks=stat.get('user',0)+stat.get('system',0)
            delta=ticks-prev[0] if prev and prev[1]==stat.get('start') else None
            last[tid]=(ticks,stat.get('start'))
            row=dict(sample=p.name,tid=tid,delta_ticks=delta,user=stat.get('user'),system=stat.get('system'),**symbolize(pc,data['maps'],images,cache,provider));rows.append(row)
            hot[tid]=hot.get(tid,0)+(delta or 0)
    return dict(threads_by_cpu=sorted(hot.items(),key=lambda r:-r[1]),samples=rows)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('output');p.add_argument('--provider');a=p.parse_args()
    Path(a.output).write_text(json.dumps(summarize(a.root,a.provider),indent=2)+'\n')
