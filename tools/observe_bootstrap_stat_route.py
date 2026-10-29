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
    return script.replace(needle,insert+needle)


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
    return config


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
