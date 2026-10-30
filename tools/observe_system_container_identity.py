"""R43 original system manager signing request; hardware sites, no guest writes."""
import json,time
from pathlib import Path
from tools.build_filesystem_identity import sha
from tools.observe_lsd_registration import render as base_render
from tools.observe_bootstrap_container_result import controlled_debugger
from xsim.macho import MachO

def stages(entry):
    return dict(identity_entry=dict(vm=entry,image='adapter',select_thread=True,remember=True,capture=dict(target='rdi',operation='rsi',output='rdx',size='rcx',audit='opaque(r8,32)',caller='word(rsp)',with_audit='r9'),next_address='word(rsp)',add=['identity_return']),identity_return=dict(vm=0,selected_only=True,capture=dict(raw='rax',request="saved['identity_entry']",output="opaque(saved['identity_entry']['output'],saved['identity_entry']['size'] if saved['identity_entry']['size']<1032 else 1032)"),static_add=['identity_entry'],finish=True))

def render(config,source_root=None):
    return base_render(config,source_root).replace("if spec.get('finish'): state['outcome']='following-operation'", "if spec.get('finish') and saved['identity_entry']['operation']==11 and saved['identity_entry']['target']!=CONFIG.get('self_guest_pid'): state['outcome']='following-operation'")

def capture_identity(directory,candidate,qualification):
    from tools import run_filesystem_identity_kernel as r
    from tools.run_bootstrap_lsd_user_container import census
    receipt=json.loads(Path(qualification).read_text())
    if not receipt['successful'] or sha(Path(__file__)) not in receipt['inputs']['observers'].values():raise ValueError('unqualified identity observer')
    deadline=time.monotonic()+420
    while time.monotonic()<deadline:
        for p in census():
            if p['comm']!='mldr':continue
            proc=Path('/proc')/str(p['pid'])
            try:maps=(proc/'maps').read_text()
            except OSError:continue
            rows=[x.split(maxsplit=5) for x in maps.splitlines()]
            main=next((x[5] for x in rows if len(x)==6 and 'x' in x[1] and x[5].endswith('/RuntimeRoot/usr/libexec/containermanagerd_system')),None)
            if not main:continue
            adapter=next((x[5] for x in rows if len(x)==6 and 'x' in x[1] and x[5].endswith('/usr/lib/system/libxsim_kernel.dylib')),None)
            if not adapter:continue
            if sha(proc/'root'/adapter.lstrip('/'))!=sha(candidate/'libxsim_kernel_sim.dylib'):raise ValueError('adapter mismatch')
            images={'adapter':dict(image=adapter,sha256=sha(candidate/'libxsim_kernel_sim.dylib'),text_vm=0,fat_offset=0)}
            for i,row in enumerate(rows):
                if len(row)==6 and 'x' in row[1] and '/RuntimeRoot/' in row[5]:images['original'+str(i)]=dict(image=row[5],sha256=sha(proc/'root'/row[5].lstrip('/')),text_vm=0,fat_offset=16384)
            guest=int(next(x for x in (proc/'status').read_text().splitlines() if x.startswith('NSpid:')).split()[-1])
            config=dict(image=main,sha256=sha(proc/'root'/main.lstrip('/')),text_vm=0x100000000,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],self_guest_pid=guest,images=images,initial=['identity_entry'],stages=stages(MachO.open(candidate/'libxsim_kernel_sim.dylib').symbols['_xsim_csops_status_rpc']))
            r.durable_json(directory/'identity-selected.json',dict(process=p,maps=maps,status=(proc/'status').read_text(),config=config))
            script=directory/'identity.gdb';script.write_text(render(config,Path('/workspace')))
            result=controlled_debugger(['gdb','-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],directory/'identity-stop.json',360,directory/'identity.stdout',directory/'identity.stderr')
            r.durable_json(directory/'identity-observer.json',result)
            try:r.durable_json(directory/'identity-after.json',dict(stat=(proc/'stat').read_text(),status=(proc/'status').read_text()))
            except OSError as error:r.durable_json(directory/'identity-after.json',dict(error=repr(error)))
            return
        time.sleep(.1)
    r.durable_json(directory/'identity-unselected.json',dict(seconds=420))


def capture(directory,candidate,qualification):
    from concurrent.futures import ThreadPoolExecutor
    from tools.observe_system_container_result import capture as result_capture
    with ThreadPoolExecutor(max_workers=2) as pool:
        result=pool.submit(result_capture,directory,qualification)
        capture_identity(directory,candidate,qualification)
        result.result()
