#!/usr/bin/env python3
"""Observe the paired termination client and verify minimal original lifecycles."""
import json
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootstrap_service_stop as stop


def phases(graph=False):
    return stop.phases(backend=True, repaired=True, graph=graph)


def verdict(evidence, attempt):
    E = Path(evidence)
    A = E / ('attempt-' + str(attempt))
    d=json.loads((A/'capture/observation.json').read_text());r=json.loads((A/'result.json').read_text());c=json.loads((A/'config.json').read_text());child=json.loads((A/'child-config.json').read_text());rows=d['events'];pid=child['darwin_pid']
    assert d['outcome']=='parent-exited' and not any(d.get(k)for k in ['error','coverage_invalid','detach_errors','stop_all_error'])
    assert r['observer_exit']==0 and r['host_unload_executed'] and not r.get('error') and r['cleanup_signals']==[]
    assert all(hashlib.sha256((E/'observer-frozen'/n).read_bytes()).hexdigest()==h for n,h in json.loads((E/'observer-frozen/snapshot.json').read_text())['files'].items())
    qual=json.loads((E/'focused-lifecycle-final.exit').read_text());assert qual['exit_code']==0 and qual['finished_unix_time']<r['observer_started_unix']
    def named(n):return [x for x in rows if x.get('name')==n]
    raw=named('raw_proc');assert len(raw)==1
    args=raw[0]['service_stop']['arguments'];assert args==dict(rdi=7,rsi=pid,rdx=0,rcx=0,r8=0,r9=0)
    ret=named('repaired_raw_result');assert len(ret)==1 and ret[0]['service_stop']['paired'] and ret[0]['service_stop']['result_signed64']==15
    assert len([x for x in named('copyout-reply')if x.get('reply')==dict(command=5,code=0,fflags=0x08000000,data=1)])==1
    assert len([x for x in named('callback')if x.get('selected')is True])==1
    assert named('api_result')[0]['service_stop']['result_signed32']==15
    assert named('public_result')[0]['service_stop']['return_value']==0
    operations=[x for x in rows if x.get('kind')=='return'and x.get('operation')=='service_proc_terminate'];assert len(operations)==1
    op=operations[0];assert op['selected']is True and op['target']==pid and op['result_signed32']==0 and op['signal']==15
    waits=[x for x in named('wait_result')if x['service_stop'].get('paired')and x['service_stop']['entry']['arguments']['rdi']==pid]
    assert len(waits)==1;wait=waits[0]['service_stop'];assert wait['result_signed32']==pid and wait['wait_status']==15
    terminal=[x for x in rows if x.get('kind')=='terminal' and x.get('tid')==c['pid']];assert len(terminal)==1 and terminal[0]['raw_status']==0
    assert r['child_after_unload']['status']=='absent or changed'
    auth=d['child_authentication']['authentication'];assert auth['map_files_verified'] and auth['image_sha256']==child['images']['child']['sha256']
    summary=dict(passed=True,scope='original minimal parent/distnoted shutdown lifecycle; no full-daemon or GUI gate claim',parent=dict(pid=c['pid'],start_ticks=c['start_ticks'],darwin_pid=auth['identity']['ppid'],tracer_wait_raw=0),child=child,raw_arguments=args,raw_result=15,public_proc_info_result=15,public_proc_terminate_result=0,selected_signal=15,original_wait_pid=pid,original_wait_status=15,natural_child_exit_signal=15,child_reaped_by_original_parent=True,cleanup_signals=[],operation_to_wait_seconds=(waits[0]['monotonic_ns']-op['monotonic_ns'])/1e9,unload_seconds=(r['unload_finished_monotonic_ns']-r['unload_start_monotonic_ns'])/1e9,provider_snapshot_sha256=c['provider_snapshot_sha256'],runtime_image_sha256=c['runtime_image_sha256'],observer_sha256=hashlib.sha256((E/'observer-frozen/snapshot.json').read_bytes()).hexdigest())
    summary['parent']['darwin_pid']=json.loads((A/'unload-preconditions.json').read_text())['parent']['namespace_pids'][-1]
    return summary

if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--verdict':
        result = verdict(sys.argv[2], int(sys.argv[3]))
        path = Path(sys.argv[2]) / ('attempt-' + sys.argv[3]) / 'verdict.json'
        path.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))
    else:
        sys.exit(stop.main(source_path=__file__))
