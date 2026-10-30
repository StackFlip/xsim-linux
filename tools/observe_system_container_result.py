"""R43 read-only original system-path result, within the existing run bounds."""
import json,time
from pathlib import Path
from tools.observe_lsd_registration import render
from tools.observe_bootstrap_container_result import controlled_debugger
from tools.build_filesystem_identity import sha

def stages(vm):
    return dict(system_result=dict(vm=vm,capture=dict(identifier='string(r12)',path='string(r15)',error_cell='opaque(rbp-0x30,8)'),finish=True))

def capture(directory,qualification):
    from tools import run_filesystem_identity_kernel as r
    from tools.run_bootstrap_lsd_user_container import census
    receipt=json.loads(Path(qualification).read_text())
    if not receipt['successful'] or sha(Path(__file__)) not in receipt['inputs']['observers'].values():raise ValueError('unqualified result observer')
    deadline=time.monotonic()+420
    while time.monotonic()<deadline:
        for p in census():
            if p['comm']!='mldr':continue
            proc=Path('/proc')/str(p['pid'])
            try:maps=(proc/'maps').read_text()
            except OSError:continue
            rows=[l.split(maxsplit=5) for l in maps.splitlines()]
            if not any(len(l)==6 and l[5].endswith('/RuntimeRoot/usr/libexec/lsd') for l in rows):continue
            main=next((l[5] for l in rows if len(l)==6 and 'x' in l[1] and l[5].endswith('/RuntimeRoot/usr/lib/system/libsystem_containermanager.dylib')),None)
            if not main:continue
            pin='2167eab207b1773a78f81a46b8ae9eb960eb3767a502f3dae216505eb7967260'
            if sha(proc/'root'/main.lstrip('/'))!=pin:raise ValueError('original mcm pin')
            config=dict(image=main,sha256=pin,text_vm=0,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],initial=['system_result'],stages=stages(0x23a2c))
            r.durable_json(directory/'system-result-selected.json',dict(process=p,maps=maps,config=config))
            script=directory/'system-result.gdb';script.write_text(render(config,Path('/workspace')))
            result=controlled_debugger(['gdb','-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],directory/'system-result-stop.json',360,directory/'system-result.stdout',directory/'system-result.stderr')
            r.durable_json(directory/'system-result-observer.json',result)
            try:r.durable_json(directory/'system-result-after.json',dict(stat=(proc/'stat').read_text(),status=(proc/'status').read_text()))
            except OSError as error:r.durable_json(directory/'system-result-after.json',dict(error=repr(error)))
            return
        time.sleep(.1)
    r.durable_json(directory/'system-result-unselected.json',dict(seconds=420))
