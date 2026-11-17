"""Offline performance round-six report tables from retained scheduler evidence."""
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
from tools.reduce_boot_waits import reduce

E = Path('.cache/evidence/performance/20261117-boot-waits-r6')
R = Path('/mnt/DATA/xsim-linux-cache/pf6/r1')


def main():
    d=json.loads((E/'waits-timeline.json').read_text())
    identities={int(k):v for k,v in d['identities'].items()}
    start,end=d['start'],d['end']
    icon_start=datetime.fromisoformat('2026-11-17T05:09:31.198785+00:00').timestamp()-d['unix_offset']
    icon_end=icon_start+65.944248
    lines=[]; timeouts=Counter(); unresolved=Counter(); events=Counter()
    # Keep only SB transitions for the short prerequisite interval; all C returns
    # are read to cover workers as well as leaders.
    with Path('/tmp/xsim-pf6-r1.trace').open() as stream:
        for line in stream:
            row=line.split()
            if not row or row[0] not in ('O','I','W','C','L','E'):continue
            try: t=int(row[1])/1e9;tid=int(row[2])
            except (IndexError,ValueError):continue
            if t>end:continue
            events[row[0]]+=1
            if tid==1862150 and row[0] in ('O','I','W','E'):lines.append(line)
            if row[0]=='C' and t>=start:
                call,result=int(row[3]),int(row[4])
                if result==-110 or call in (7,23,230,232,270,271,281) and result==0:
                    name=identities.get(tid,{}).get('process','unknown')
                    timeouts[(name,call,round(int(row[5])/1e9,3))]+=1
                if result==-110 and tid not in identities:unresolved[tid]+=1
    icon=reduce(''.join(lines),icon_start,icon_end)
    extra=dict(icon_partition=icon['threads'], timeout_groups=[dict(process=p,syscall=c,seconds=s,count=n) for (p,c,s),n in timeouts.items()],events=dict(events),unresolved_timeout_tids=dict(unresolved))
    (E/'waits-extra.json').write_text(json.dumps(extra,indent=2))
    cpu=[json.loads(l) for l in (E/'r1-cpu.jsonl').read_text().splitlines()]
    def server_cpu(w):
        begin,finish=w['start']+d['unix_offset'],w['end']+d['unix_offset']
        total=0
        for a,b in zip(cpu,cpu[1:]):
            overlap=max(0,min(finish,b['unix'])-max(begin,a['unix']))
            if not overlap:continue
            ap=next((p for p in a['processes'] if p['pid']==1860267),None)
            bp=next((p for p in b['processes'] if p['pid']==1860267),None)
            if ap and bp:
                total+=(bp['utime']+bp['stime']-ap['utime']-ap['stime'])/b['hz']*overlap/(b['unix']-a['unix'])
        return total
    with (E/'report.md').open('a') as f:
        f.write('\n## Measured traced lifetime (continuation result)\n\nHome recognition passed in 557.213857 s. All three initializer lines passed. Scheduler partition is from launchd birth to recognized saved frame; before-process/unobserved time is explicit. Completed wake intervals and boundary-censored sleep are not equivalent to critical-path delay.\n\n| Main thread | Running s | Runnable s | Asleep s | Before birth/unobserved s |\n|---|---:|---:|---:|---:|\n')
        for tid in (1862150,1862146,1861459):
            p=d['threads'][str(tid)];f.write(f"|{identities[tid]['process']}|{p.get('running',0):.3f}|{p.get('runnable',0):.3f}|{p.get('asleep',0):.3f}|{d['home_seconds']-sum(p.values()):.3f}|\n")
        f.write('\n| Main thread | Completed sleeps ended by server s | Ended by APFS helper s | Other completed sleeps s | Unresolved/boundary sleep s |\n|---|---:|---:|---:|---:|\n')
        for tid in (1862150,1862146,1861459):
            ws=[w for w in d['waits'] if w['tid']==tid];server=sum(w['seconds'] for w in ws if w['waker'].get('process')=='darlingserver');apfs=sum(w['seconds'] for w in ws if w['waker_comm']=='apfs-fuse');other=sum(w['seconds'] for w in ws)-server-apfs
            f.write(f"|{identities[tid]['process']}|{server:.3f}|{apfs:.3f}|{other:.3f}|{d['threads'][str(tid)]['asleep']-server-apfs-other:.3f}|\n")
        f.write('\n### Ten longest completed main-thread sleeps\n\nAll ten block in Linux recvmsg (syscall 47), kernel `__skb_wait_for_more_packets` / `unix_dgram_recvmsg`, and end through server main TID1860267. Cause below identifies the transport wake, not a Mach call or proven boot dependency. User stack symbols incomplete.\n\n|Rank|Thread|Start s|Sleep s|Waker and observed activity|\n|---:|---|---:|---:|---|\n')
        for i,w in enumerate(d['top_main_waits'],1):f.write(f"|{i}|{w['thread']['process']}|{w['start_seconds']:.3f}|{w['seconds']:.6f}|server main; server process used approximately {server_cpu(w):.3f} CPU s across both threads during wait; exact call unknown|\n")
        f.write('\nBoundary-censored waits, especially launchd’s roughly 549 s receive/idle tail, are excluded from completed-sleep ranking: no waker before home. Sleep is not automatically a boot gate.\n\n### Icon-agent answer\n\nThe prerequisite lasts 65.944248 s in this instrumented run, not baseline 26–27 s. SpringBoard main partition in that span: '+json.dumps(icon['threads'].get(1862150,{}))+'. Completed sleep overlap is 43.530230 s. Long server-ended receives and same-process futex wakes occur; no proof that a timeout releases this prerequisite. The final milestone log is on main, but request identity is unavailable. Fixing crashes has **unknown recoverable seconds**; zero is not established. A bounded client/request/reply identity trace joined to these wakeups is needed to assign crash-loop cost.\n\nAll-thread Linux timeout-return groups (>=5 ms calls): '+json.dumps(extra['timeout_groups'])+'. Syscall returns do not identify Darwin timers implemented by server. IDs without census identity remain unknown; no fabricated names.\n')
        logs=(R/'launchd-live.log').read_text(errors='replace').splitlines()
        selected=[l for l in logs if 'iconservicesagent' in l and any(s in l for s in ('exited due','spawn deferred','xpcproxy_sim spawned'))]
        (E/'icon-respawn-events.txt').write_text('\n'.join(selected)+'\n')
        f.write('\nLaunchd crash, respawn and explicit throttle lines retained in icon-respawn-events.txt for timestamp alignment with waits-timeline.json.\n')
    print(json.dumps(extra,indent=2))


if __name__=='__main__':main()
