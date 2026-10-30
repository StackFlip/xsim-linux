"""Observe real stat dispatches during the selected URL's path/attribute fill."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import observe_bootstrap_volume_attributes as volume
base_configure=volume.configure
STAT_NUMBERS=(188,189,190,279,280,281,338,339,340,341,342,343,469,470)


def render(config,source_root=None):
    script=volume.render(config,source_root)
    needle="            if len(state['events'])>=CONFIG.get('max_events',128):"
    insert="            if self.role=='stat_dispatch' and int(gdb.parse_and_eval('$rax')) not in "+repr(STAT_NUMBERS)+": return False\n"
    assert needle in script
    script=script.replace(needle,insert+needle)
    script=script.replace("            if spec.get('select_thread'): selected_thread=tid","            if self.role=='enum_bound' and memory(r['rip'],2)==b'\\xff\\x25': spec=dict(spec,next_address='bound(rip)',add=['enum_bound'])\n            if spec.get('select_thread'): selected_thread=tid")
    script=script.replace('def memory(a, n):',"def bound(a):\n    raw=memory(a,6)\n    if raw[:2]!=b'\\xff\\x25': raise ValueError('expected RIP-relative import stub')\n    return word(a+6+int.from_bytes(raw[2:6],'little',signed=True))\ndef memory(a, n):")
    if config.get('covered_mounts'):
        target="            if spec.get('select_thread'): selected_thread=tid"
        patch="""            if self.role=='count_entry' and 'count_result' in saved: spec=dict(spec,static_add=[])
            if self.role=='count_result' and not (r['rax'] & 0x8000000000000000): spec=dict(spec,next_address="saved['enum_stub']['caller']",add=['enum_return'])
            if self.role=='enum_return' and r['rax'] & 0x80000000: spec=dict(spec,static_add=[],finish=True)
"""
        script=script.replace(target,patch+target)
    return script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,','word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, bound=bound,')


def configure(original,prepared):
    config=base_configure(original,prepared);s=config['stages'];config['max_events']=1024
    def stage(vm,capture,**kw):
        return dict(vm=vm,image='provider',selected_only=True,capture=dict(instructions='opaque(rip,32)',**capture),**kw)
    s['url_entry']['static_add']=['preparation_path','stat_dispatch']
    # Free the consumer/return sites throughout the observed fill window.
    s['url_entry']['remove']=[]
    s['url_entry'].pop('next_stage',None)
    s['preparation_attributes']['static_add']+=['lower_adapter']
    s['lower_adapter']['remove']=['stat_dispatch','resource_return']
    s['stat_dispatch']=stage(0x5002c,dict(number='rax',args='[rdi,rsi,rdx,rcx,r8,r9]',
        path='string(rsi) if rax in (469,470) else string(rdi) if rax not in (189,281,339,343) else None',buffer='rdx if rax in (469,470) else rsi',
        caller='word(rsp)',outer_caller='word(rsp+8)',caller_bytes='opaque(word(rsp)-10,32)',
        outer_bytes='opaque(word(rsp+8)-16,32)',producer='word(rip+0x49ff4+rax*8)'),remember=True,
        next_address='word(rip+0x49ff4+rax*8)',add=['stat_private'])
    s['stat_private']=dict(vm=0,selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',instructions='opaque(rip,64)',caller='word(rsp)'),next_address='word(rsp)',add=['stat_private_return'],static_add=['stat_linux'])
    s['stat_linux']=stage(0,dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]'),remember=True,next_address='word(rsp)',add=['stat_linux_return'])
    from xsim.macho import MachO
    s['stat_linux']['vm']=MachO.open(Path(prepared)/'provider/libsystem_kernel.dylib').symbols['___linux_syscall']
    s['stat_linux_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['stat_linux']"),static_add=['stat_linux'])
    s['stat_private_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['stat_dispatch']"),remove=['stat_linux','stat_linux_return'],next_address="saved['stat_dispatch']['caller']",add=['stat_public_return'])
    s['stat_public_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['stat_dispatch']",buffer="opaque(saved['stat_dispatch']['buffer'],256) if (rax & 0xffffffff)==0 else opaque(0)",device="word(saved['stat_dispatch']['buffer']) & 0xffffffff if (rax & 0xffffffff)==0 else None"),static_add=['stat_dispatch'])
    roles=['stat_dispatch','stat_private','stat_private_return','stat_public_return','stat_linux','stat_linux_return']
    s['preparation_attributes_return'].setdefault('remove',[]).extend(roles+['resource_return','lower_adapter','lower_raw','lower_linux','lower_linux_return','lower_cerror','lower_errno_global','lower_errno_tls','lower_errno_done'])
    s['preparation_attributes_return']['static_add']+=['volume_producer']
    s['preparation_attributes_return'].update(next_address="saved['resource_entry']['caller']",add=['resource_return'])
    s['url_return'].setdefault('remove',[]).extend(roles)
    s['resource_return'].setdefault('remove',[]).extend(roles+['preparation_path','preparation_path_return'])
    if '--table-producer' in sys.argv: table_producer(config)
    if '--count-error' in sys.argv: count_error(config)
    if '--covered-mounts' in sys.argv: covered_mounts(config)
    return config


def table_producer(config):
    # getmntinfo_r_np creates fresh local storage on each call. Follow its
    # getfsstat stub into the actual bound target; never call the inferior.
    import hashlib
    from xsim.macho import MachO
    path=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/system/libsystem_c.dylib')
    if not path.exists(): path=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/system/libsystem_c.dylib')
    sim=path.with_name('libsystem_sim_kernel.dylib')
    config['images']['sim_kernel']['sha256']=hashlib.sha256(sim.read_bytes()).hexdigest()
    m=MachO.open(path)
    config['images']['enum_libc']=dict(image='/usr/lib/system/libsystem_c.dylib',sha256=hashlib.sha256(path.read_bytes()).hexdigest(),text_vm=0,fat_offset=16384)
    from tools.receive_bootstrap_volume_attributes import PREPARED,DESCRIPTOR_HANDOFF
    if '--binding-repair' in sys.argv:
        authored=DESCRIPTOR_HANDOFF/'libsystem_sim_kernel.dylib'
        config['images']['sim_kernel'].update(image=str(PREPARED/'overlay/usr/lib/system/libsystem_sim_kernel.dylib'),sha256=hashlib.sha256(authored.read_bytes()).hexdigest(),fat_offset=0,text_vm=0)
    config['images']['host_adapter']['sha256']=hashlib.sha256((DESCRIPTOR_HANDOFF/'libxsim_kernel.dylib').read_bytes()).hexdigest()
    for key,name,suffix in [('enum_base_host','libxsim_kernel_base.dylib','/usr/lib/system/libxsim_kernel_base.dylib'),('enum_base_sim','libxsim_kernel_base_sim.dylib',str(PREPARED/'overlay/usr/lib/system/libxsim_kernel_base.dylib'))]:
        config['images'][key]=dict(image=suffix,sha256=hashlib.sha256((DESCRIPTOR_HANDOFF/name).read_bytes()).hexdigest(),text_vm=0,fat_offset=0)
    s=config['stages']
    s['preparation_table']['remove']=['resource_return']
    s['preparation_table']['capture'].update(binding='bound(rip+0x80fa)',stub='opaque(rip+0x80fa,6)')
    s['preparation_table'].update(next_address='bound(rip+0x80fa)',add=['enum_entry'])
    s['enum_entry']=dict(vm=m.symbols['_getmntinfo_r_np'],image='enum_libc',selected_only=True,remember=True,capture=dict(slot='rdi',flags='rsi',caller='word(rsp)',instructions='opaque(rip,40)'),static_add=['enum_stub'])
    s['enum_stub']=dict(vm=0x7cedc,image='enum_libc',selected_only=True,remember=True,capture=dict(buffer='rdi',capacity='rsi',flags='rdx',caller='word(rsp)',stub='opaque(rip,6)',binding='bound(rip)'),next_address='bound(rip)',add=['enum_bound'])
    s['enum_bound']=dict(vm=0,selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx]',caller='word(rsp)',instructions='opaque(rip,96)'),next_address='word(rsp)',add=['enum_return'])
    s['enum_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xffffffff',entry="saved['enum_stub']",executed="saved['enum_bound']",table="opaque(saved['enum_stub']['buffer'],(rax & 0xffffffff)*2168) if saved['enum_stub']['buffer'] and 0 < rax < 1024 and rax*2168 <= saved['enum_stub']['capacity'] else opaque(0)"),static_add=['enum_stub'])
    s['preparation_table_return']['remove']=['enum_entry','enum_stub','enum_bound','enum_return']
    s['preparation_table_return']['static_add']+=['resource_return']


def count_error(config):
    """One count's real producer, scoped Linux calls, and executed errno store.

    Pins belong to the R42 frozen Simulator adapter and bridge, not host roles.
    The two consumer return sites remain armed; one lower call replaces its
    entry site with its return site so the active hardware budget stays four.
    """
    s=config['stages']
    from tools.receive_bootstrap_volume_attributes import DESCRIPTOR_HANDOFF,PREPARED
    import hashlib
    adapter=DESCRIPTOR_HANDOFF/'libxsim_kernel_sim.dylib'
    config['images']['count_adapter']=dict(image=str(PREPARED/'overlay/usr/lib/system/libxsim_kernel.dylib'),sha256=hashlib.sha256(adapter.read_bytes()).hexdigest(),text_vm=0,fat_offset=0)
    from xsim.macho import MachO
    m=MachO.open(adapter)
    def site(vm,image,capture,**kw):
        return dict(vm=vm,image=image,selected_only=True,capture=dict(instructions='opaque(rip,32)',**capture),**kw)
    # Retire getmntinfo entry: the actual stub already saves the public caller.
    s['enum_bound'].update(next_address='bound(rip+0x42)',add=['count_entry'])
    s['count_entry']=dict(vm=0,selected_only=True,remember=True,remove=['volume_producer'],capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)',instructions='opaque(rip,64)'),next_address='word(rsp)',add=['count_result'],static_add=['count_linux'])
    # The adapter's own Linux import is observed only during this one producer.
    s['count_linux']=site(0x7dbe,'count_adapter',dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',caller='word(rsp)',path='string(rdx) if rdi in (257,332) else None',row="opaque(rbp-0x20a8,8) if word(rsp)==saved['count_entry']['registers']['rip']+0x1db else opaque(0)",mount_path="string(rbp-0x20a0) if word(rsp)==saved['count_entry']['registers']['rip']+0x1db else None"),remember=True,next_address='word(rsp)',add=['count_linux_result'])
    s['count_linux_result']=dict(vm=0,selected_only=True,capture=dict(result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',entry="saved['count_linux']",statx="opaque(saved['count_linux']['args'][4],256) if saved['count_linux']['number']==332 else opaque(0)",row="opaque(r14,8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xa0f else opaque(0)",mount_path="string(r14+8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xa0f else None"),static_add=['count_linux'])
    s['count_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(signed_result='(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax',entry="saved['count_entry']",instructions='opaque(rip,32)'),remove=['count_linux','count_linux_result'],next_address='rip+15',add=['count_errno_store'])
    s['count_errno_store']=dict(vm=0,selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)',instructions='opaque(rip,16)'),next_address='rip+2',add=['count_errno_written'])
    s['count_errno_written']=dict(vm=0,selected_only=True,capture=dict(pointer="saved['count_errno_store']['pointer']",after="opaque(saved['count_errno_store']['pointer'],4)",instructions='opaque(rip,16)'),next_address="saved['enum_stub']['caller']",add=['enum_return'])
    # First count only. No fill/constructor-chain recapture is needed.
    s['enum_return']['static_add']=[]
    s['enum_return']['finish']=True
    s['enum_return']['capture']['signed_result']='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'


def covered_mounts(config):
    """R44's byte-verified sites; retain full table/CSI chain after success."""
    count_error(config)
    config['covered_mounts']=True
    s=config['stages']
    s['count_linux']['vm']=0x80ae
    # R44 adds a visibility statx in the count loop before fs_fd's statx.
    s['count_linux']['capture']['row']="opaque(rbp-0x21c8,8) if word(rsp)==saved['count_entry']['registers']['rip']+0x1f0 else opaque(0)"
    s['count_linux']['capture']['mount_path']="string(rbp-0x21c0) if word(rsp)==saved['count_entry']['registers']['rip']+0x1f0 else None"
    s['count_linux_result']['capture']['row']="opaque(rbp-0x21c8,8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0x2b1 else opaque(r14,8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xcff else opaque(0)"
    s['count_linux_result']['capture']['mount_path']="string(rbp-0x21c0) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0x2b1 else string(r14+8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xcff else None"
    # The mount getattrlist path returns directly from the authored adapter;
    # retire its lower scope here before unrelated process traffic can hit it.
    s['preparation_mount_attributes_return'].setdefault('remove',[]).extend(['lower_adapter','lower_raw','lower_linux','lower_linux_return','lower_cerror','lower_errno_global','lower_errno_tls','lower_errno_done'])
    s['enum_return'].pop('finish',None)
    s['enum_return']['static_add']=['enum_stub','volume_producer']


def capture(output):
    volume.configure=configure
    volume.render=render_original_wrapper
    return volume.capture(output)

# Keep the predecessor renderer available when capture installs this module.
base_render=volume.render

def render_original_wrapper(config,source_root=None):
    original=volume.render
    try:
        volume.render=base_render
        return render(config,source_root)
    finally:volume.render=original

if __name__=='__main__':capture(sys.argv[1])
