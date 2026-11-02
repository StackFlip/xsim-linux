"""Offline stack symbolization and timestamp-scoped darlingserver rate counts."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

RUNTIME=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')

@lru_cache(None)
def symbols(path):
    p=Path(path)
    if '/RuntimeRoot/' in path:p=RUNTIME/path.split('/RuntimeRoot/',1)[1]
    if not p.exists() and '/bsv84p/' in path:
        candidate=Path('/mnt/DATA/xsim-linux-cache/bootstrap-sandbox-v84-receiving-20261102-r5/prepared/provider')/p.name
        if candidate.exists():p=candidate
    data=p.read_bytes();fat=0
    if data[:4]==b'\xca\xfe\xba\xbe':
        for i in range(struct.unpack_from('>I',data,4)[0]):
            cpu,sub,off,size,align=struct.unpack_from('>IIIII',data,8+i*20)
            if cpu==0x1000007:fat=off;break
    vm=0
    if data[fat:fat+4]==b'\xcf\xfa\xed\xfe':
        pos=fat+32
        for i in range(struct.unpack_from('<I',data,fat+16)[0]):
            cmd,size=struct.unpack_from('<II',data,pos)
            if cmd==0x19 and data[pos+8:pos+24].rstrip(b'\0')==b'__TEXT': vm=struct.unpack_from('<Q',data,pos+24)[0]
            pos+=size
    result=subprocess.run(['llvm-nm-19','--arch=x86_64','-n',str(p)],capture_output=True,text=True)
    rows=[]
    for line in result.stdout.splitlines():
        m=re.match(r'([0-9a-fA-F]+)\s+\w\s+(.+)',line)
        if m:rows.append((int(m[1],16),m[2]))
    rows.sort()
    return rows,vm,fat,hashlib.sha256(data).hexdigest()


def symbolize(pc,maps):
    for line in maps.splitlines():
        r=line.split(maxsplit=5)
        if len(r)!=6:continue
        a,b=(int(v,16) for v in r[0].split('-'))
        if a<=pc<b:
            path=r[5];offset=pc-a+int(r[2],16)
            try:
                rows,base,fat,sha=symbols(path);vm=offset-fat+base
                index=bisect_right(rows,(vm,chr(0x10ffff)))-1
                name=rows[index][1] if index>=0 else hex(vm)
                return dict(symbol=name,path=path,vm=hex(vm),sha256=sha)
            except (OSError,ValueError):return dict(symbol=path+'+'+hex(offset),path=path)
    return dict(symbol=hex(pc),path='unmapped')


def rates(lines,start,end,linux_pid,darwin_pid):
    counts=defaultdict(Counter);pending={};latencies=defaultdict(list);first={};main_counts=defaultdict(Counter);main_latencies=defaultdict(list)
    for line in lines:
        if 'Received call #' not in line and 'Replying to call #' not in line:continue
        m=re.search(r'^\[(\d+\.\d+)\]',line)
        if not m:continue
        stamp=float(m[1])
        if stamp>end+2:break
        if stamp<start or stamp>end:continue
        m=re.search(r'Received call #(\d+) \(dserver_callnum_(\w+)\) from PID (\d+) \((\d+)\), TID (\d+) \((\d+)\)',line)
        if m and int(m[3])==linux_pid:
            op=m[2];counts[int((stamp-start)//60)][op]+=1
            first.setdefault(op,stamp)
            is_main=int(m[5])==linux_pid
            if is_main:main_counts[int((stamp-start)//60)][op]+=1
            pending[(int(m[1]),int(m[6]))]=(stamp,op,is_main)
        m=re.search(r'Replying to call #(\d+).*?from PID (\d+), TID (\d+) with result code',line)
        if m and int(m[2])==darwin_pid:
            old=pending.pop((int(m[1]),int(m[3])),None)
            if old:
                latencies[old[1]].append(stamp-old[0])
                if old[2]:main_latencies[old[1]].append(stamp-old[0])
    return dict(first_unix=first,main_minutes={str(k):dict(v) for k,v in main_counts.items()},main_latency={k:dict(completed=len(v),mean_ms=sum(v)*1000/len(v),max_ms=max(v)*1000) for k,v in main_latencies.items()},minutes={str(k):dict(v) for k,v in counts.items()},latency={k:dict(completed=len(v),mean_ms=sum(v)*1000/len(v),max_ms=max(v)*1000) for k,v in latencies.items()},window_seconds=end-start)


def seek_time(stream,stamp):
    # Server timestamps can interleave briefly; retain a two-second margin.
    low=0;stream.seek(0,2);high=stream.tell()
    while high-low>1048576:
        middle=(low+high)//2;stream.seek(middle);stream.readline()
        line=stream.readline();m=re.match(r'\[(\d+\.\d+)\]',line)
        if not m:break
        if float(m[1])<stamp-2:low=middle
        else:high=middle
    stream.seek(low)
    if low:stream.readline()
    return low

def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--server',type=Path);p.add_argument('--retain-server-window',action='store_true');a=p.parse_args()
    text=(a.run/'lsd.stdout').read_text();samples=[];events=[]
    for line in text.splitlines():
        if line.startswith('XSIM_PROFILE '):samples.append(json.loads(line.split(' ',1)[1]))
        if line.startswith('XSIM_REGISTRATION_EVENT '):events.append(json.loads(line.split(' ',1)[1]))
    identity=json.loads((a.run/'lsd-identity.json').read_text());pid=identity['process']['pid'];maps=identity['maps']
    entry=next(e for e in events if e['kind']=='registration_entry');ret=next((e for e in events if e['kind']=='registration_return'),None)
    start=entry['unix_time'];end=min(start+600,ret['unix_time'] if ret else samples[-1]['unix_time'])
    leaf=Counter();caller=Counter();allframes=Counter();resolved=[]
    for sample in samples:
        if not start<=sample['unix_time']<=end:continue
        for thread in sample['threads']:
            stack=[symbolize(v,maps) for v in [thread['registers']['rip'],*thread['frames']]]
            thread['symbols']=stack
            if thread['thread'][1]==pid:
                leaf[stack[0]['symbol']]+=1
                apple=next((s['symbol'] for s in stack if '/RuntimeRoot/' in s['path']),None)
                caller[apple or 'no Apple frame']+=1
                allframes.update(set(s['symbol'] for s in stack))
        resolved.append(sample)
    result=dict(start=start,end=end,seconds=end-start,events=events,samples=len(resolved),main_leaf=leaf.most_common(),apple_caller=caller.most_common(),inclusive_frames=allframes.most_common(),snapshot_stop_seconds=sum(s['finished']-s['unix_time'] for s in resolved))
    (a.run/'resolved-profile.json').write_text(json.dumps(resolved,indent=2))
    if a.server:
        # Darwin main TID is printed in the authenticated main-thread /proc state
        # server receipt joins Linux PID to Darwin PID from its own call header.
        dp=None
        with a.server.open(errors='replace') as stream:
            seek_time(stream,start)
            for line in stream:
                m=re.search(r'Received call #.* from PID '+str(pid)+r' \((\d+)\)',line)
                if m:dp=int(m[1]);break
        with a.server.open(errors='replace') as stream:
            result['server_seek_offset']=seek_time(stream,start)
            result['rates']=rates(stream,start,end,pid,dp)
    if (a.run/'perf.stderr').exists():
        offset=entry['unix_time']-entry['monotonic_ns']/1e9
        result['perf']=perf_rates((a.run/'perf.stderr').read_text().splitlines(),start,end,offset)
    if a.retain_server_window and a.server:
        destination=a.run/'server-profile.log'
        with a.server.open(errors='replace') as source,destination.open('w') as out:
            seek_time(source,start)
            for line in source:
                match=re.match(r'\[(\d+\.\d+)\]',line)
                if not match:continue
                stamp=float(match[1])
                if stamp>end+2:break
                if stamp>=start-2:out.write(line)
        result['retained_server_window']=str(destination)
    (a.run/'profile-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


def perf_rates(lines,start,end,epoch_offset):
    """Join lookup entry/return by TID, keeping per-minute calls and latency."""
    counts=defaultdict(Counter);pending=defaultdict(list);latencies=[];results=Counter();lost=[];durations=defaultdict(list)
    for line in lines:
        if 'lost' in line.lower():lost.append(line.strip())
        m=re.match(r'\s*(\d+\.\d+)\s+\(.*?\):\s+(?:[^/\s]+/(\d+)\s+)?(.*)',line)
        if not m:continue
        stamp=float(m[1])/1000+epoch_offset;tid=int(m[2] or 0);body=m[3]
        if not start<=stamp<=end:continue
        minute=int((stamp-start)//60)
        if 'xsim_bootstrap_r7:lookup(' in body:
            name=re.search(r'name="([^"]*)"',body)
            endpoint=name[1] if name else 'UNDECODED'
            counts[minute]['lookup804:'+endpoint]+=1
            if pending[tid]:pending[tid]=[(t,n,False) for t,n,valid in pending[tid]]
            pending[tid].append((stamp,endpoint,not pending[tid]))
        elif 'xsim_bootstrap_r7:lookup_return(' in body:
            result=re.search(r'result=(-?\d+)',body)
            if result:results[result[1]]+=1
            if pending[tid]:
                then,endpoint,valid=pending[tid].pop()
                if not valid:continue
                latencies.append(dict(tid=tid,endpoint=endpoint,ms=(stamp-then)*1000))
        elif 'xsim_bootstrap_r7:credentials(' in body:
            operation=re.search(r'operation=(\d+)',body)
            counts[minute]['credentials:'+ (operation[1] if operation else 'UNDECODED')]+=1
        elif 'xsim_bootstrap_r7:' in body:
            counts[minute][body.split('xsim_bootstrap_r7:',1)[1].split('(',1)[0]]+=1
        else:
            syscall=body.split('(',1)[0]
            if syscall in ('statx','newfstatat','openat','getdents64','fstat','stat','lstat'):
                counts[minute][syscall]+=1
                duration=re.match(r'\s*\d+\.\d+\s+\(\s*([0-9.]+) ms\)',line)
                if duration:durations[syscall].append(float(duration[1]))
    by_endpoint=defaultdict(list)
    for row in latencies:by_endpoint[row['endpoint']].append(row['ms'])
    return dict(minutes={str(k):dict(v) for k,v in counts.items()},lookup_latency={k:dict(completed=len(v),mean_ms=sum(v)/len(v),max_ms=max(v)) for k,v in by_endpoint.items()},file_latency={k:dict(completed=len(v),mean_ms=sum(v)/len(v),total_ms=sum(v),max_ms=max(v)) for k,v in durations.items()},lookup_results=dict(results),unmatched_entries=sum(len(v) for v in pending.values()),lost=lost)

if __name__=='__main__':main()
