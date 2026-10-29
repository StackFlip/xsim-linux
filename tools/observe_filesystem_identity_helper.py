"""Launch under GDB and stop at a pinned helper entry before its first send."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time


def entry_vm(raw):
    from xsim.macho import MachO
    image=MachO(raw)
    for kind,cursor,size in image.commands:
        if kind==0x80000028:
            offset=struct.unpack_from('<Q',image.data,cursor+8)[0]
            segment=next(s for s in image.segments if s.file_offset<=offset<s.file_offset+s.file_size)
            return segment.address+offset-segment.file_offset
    return image.symbols['_main']


def run():
    import gdb
    sys.path.insert(0,'/workspace')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from tools import observe_filesystem_identity_bootstrap as observer
    c=json.loads(os.environ['XSIM_HELPER_LAUNCH']);out=Path(c['directory'])
    helper=Path(c['helper']);raw=helper.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=c['sha256']:raise ValueError('launch helper pin changed')
    for cmd in ['set pagination off','set confirm off','set startup-with-shell off','handle all nostop noprint pass','handle SIGTRAP stop print nopass','handle SIGSEGV SIGBUS SIGILL stop print pass']:
        gdb.execute(cmd,to_string=True)
    started=time.monotonic()
    if c.get('attach'):
        gdb.execute('set follow-fork-mode child',to_string=True)
        gdb.execute('set detach-on-fork on',to_string=True)
        gdb.execute('catch fork',to_string=True)
        gdb.execute('catch vfork',to_string=True)
    else:gdb.execute('starti',to_string=True)
    gdb.execute('catch syscall mmap mprotect',to_string=True)
    catches=list(gdb.breakpoints())
    (out/'launch-ready').touch()
    if c.get('staging_go'):Path(c['staging_go']).touch()
    boundary=None
    try:
        for count in range(12000):
            if time.monotonic()-started>25:raise RuntimeError('helper mapping staging deadline')
            inf=gdb.selected_inferior()
            if not inf.pid:raise RuntimeError('launcher exited before helper mapping')
            maps=Path('/proc',str(inf.pid),'maps').read_text()
            rows=[l.split(maxsplit=5) for l in maps.splitlines() if l.endswith(c['mapped_suffix']) and 'x' in l.split()[1]]
            if rows:
                row=rows[0]
                if c.get('fixture_vm'):
                    address=c['fixture_vm']
                else:
                    from xsim.macho import MachO
                    m=MachO(raw);vm=entry_vm(raw);offset=raw.find(m.data[:32])+m.file_offset(vm)
                    address=int(row[0].split('-')[0],16)+offset-int(row[2],16)
                boundary=gdb.Breakpoint('*%d'%address,internal=True,temporary=True)
                break
            gdb.execute('continue',to_string=True)
        if boundary is None:raise RuntimeError('helper mapping stop ceiling')
    finally:
        for bp in catches:
            if bp.is_valid():bp.delete()
    gdb.execute('continue',to_string=True)
    if not gdb.selected_inferior().pid or int(gdb.parse_and_eval('$rip'))!=address:raise RuntimeError('helper did not reach entry boundary')
    inf=gdb.selected_inferior()
    from tools.observer_mapped_image import checked_image_site
    live_maps=Path('/proc',str(inf.pid),'maps').read_text()
    mapped=next(l.split(maxsplit=5)[5] for l in live_maps.splitlines() if l.endswith(c['mapped_suffix']) and 'x' in l.split()[1])
    proof=checked_image_site(inf.pid,live_maps,mapped,address,c['sha256'],lambda a,n:bytes(inf.read_memory(a,n)),[str(helper)])
    (out/'entry-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    (out/'launch-boundary.json').write_text(json.dumps(dict(pid=inf.pid,address=address,sha256=c['sha256'],unix=time.time(),maps=Path('/proc',str(inf.pid),'maps').read_text(),before_helper_entry=True),indent=2)+'\n')
    if 'fixture_config' in c:
        config=c['fixture_config'];stat=Path('/proc',str(inf.pid),'stat').read_text();config.update(pid=inf.pid,starttime=stat[stat.rindex(')')+2:].split()[19])
    else:
        config=observer.configure(inf.pid,out,str(helper))
        for path in c['library_paths']:
            original=Path(path);pin=hashlib.sha256(original.read_bytes()).hexdigest()
            # These are original read-only runtime paths used by this launch.
            config['images'][str(original)]=dict(sha256=pin,aliases=[str(original)])
        config['seconds']=125
    (out/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    os.environ['XSIM_BOOTSTRAP_CONFIG']=json.dumps(config)
    observer.run()


if __name__=='__main__':run()
