"""Offline, bounded analysis of the retained r9 minute timer capture."""
import bisect
import hashlib
import json
from pathlib import Path
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]
E = ROOT/'.cache/evidence/kernel-startup-timer-delay-20261109-r1'
R9 = ROOT/'.cache/evidence/display-springboard-secondboot-20261109-r9'
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')


def resolve(image, base, pc):
    address = pc-base
    if not any(s.address <= address < s.address+s.size for s in image.segments):
        return None
    symbols = sorted((v,k) for k,v in image.symbols.items())
    i = bisect.bisect_right([v for v,k in symbols],address)-1
    if i < 0:
        return None
    value,name = symbols[i]
    return dict(pc=hex(pc),vm=hex(address),symbol=name,offset=address-value)


def main():
    files={
        'springboard': RUNTIME/'System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard',
        'kernel': ROOT/'.cache/large/kernel-mk-timer-arm-leeway-20261109-r1/provider-final/libsystem_kernel.dylib',
    }
    images={k:MachO.open(p) for k,p in files.items()}
    # SpringBoard base is in retained original-8135-19741972.json. Kernel base
    # is inferred from the syscall stub and five consistent call return sites;
    # unlike the SpringBoard mapping, it was not captured in the early maps.
    bases={'springboard':0x7eba7f6c2000,'kernel':0x7eba5df07000}
    paths=[R9/'summary.json', R9/'large/application-followup/observe-springboard/stdout',R9/'large/ui-logs/com.apple.SpringBoard.stderr.log']
    identities={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [*files.values(),*paths]}
    s=json.loads(paths[0].read_text())
    samples=[]
    for row in s['first_deadline_wait_samples']:
        th=row['main'][0]
        samples.append(dict(unix_time=row['unix_time'],after_deadline_seconds=row['after_deadline_seconds'],
            symbols={k:[v for pc in [th['registers']['rip'],*th['frames']] if (v:=resolve(m,bases[k],pc))] for k,m in images.items()}))
    profiles=[]
    for line in paths[1].open():
        if line.startswith('XSIM_PROFILE '):
            p=json.loads(line.split(' ',1)[1]); profiles.append(p)
    gaps=[dict(start=a['unix_time'],end=b['unix_time'],seconds=b['unix_time']-a['unix_time']) for a,b in zip(profiles,profiles[1:]) if b['unix_time']-a['unix_time']>10]
    (E/'last-profiles.json').write_text(json.dumps(profiles[-3:],indent=2)+'\n')
    (E/'resolved.json').write_text(json.dumps(dict(identities=identities,bases={k:hex(v) for k,v in bases.items()},kernel_base_inferred=True,samples=samples,profile_count=len(profiles),gaps=gaps,deliveries=s['deliveries']),indent=2)+'\n')
    selected=[]
    for line in paths[2].open():
        if any(x in line for x in ('2026-11-09 15:01:','2026-11-09 14:53:')):
            selected.append(line)
    (E/'selected-springboard.log').write_text(''.join(selected))
    # The log is still shared with later runs. Read only the immutable r9 span.
    cfg=json.loads((R9/'large/frames/policy-start-offset.json').read_text())
    start,end=29777355704,30625792833
    counts={};first=[];tail=[];digest=hashlib.sha256();total=0
    with Path(cfg['path']).open('rb') as f:
        f.seek(start);remaining=end-start
        while remaining:
            raw=f.readline(remaining);remaining-=len(raw);digest.update(raw);total+=1
            key=raw.decode(errors='replace').split(': ',1)[-1][:180]
            # Retain samples and a bounded prefix frequency, not a second huge log.
            counts[key]=counts.get(key,0)+1
            if len(first)<5:first.append(key)
            tail=(tail+[key])[-5:]
    top=sorted(counts.items(),key=lambda r:r[1],reverse=True)[:20]
    (E/'server-span.json').write_text(json.dumps(dict(path=cfg['path'],start=start,end=end,sha256=digest.hexdigest(),lines=total,unique_prefixes=len(counts),top_prefixes=top,first=first,last=tail),indent=2)+'\n')
    print(json.dumps(dict(samples=len(samples),profiles=len(profiles),gaps=gaps,server_lines=total)))

if __name__=='__main__':main()
