"""Trace replacement preflight in original lsd; only read registers and memory."""
from pathlib import Path
from tools.observe_bootstrap_bundle_node import configuration as mapped_configuration
from tools.measure_bootstrap_log_stream import render as base_render


def render(config, source_root=None):
    return base_render(config, source_root).replace(
        "profile_deadline=time.monotonic()+1200", "profile_deadline=time.monotonic()+3700")

STORE = dict(image='/System/Library/PrivateFrameworks/CoreServicesStore.framework/CoreServicesStore',
    sha256='688fb8d8cbb2fe6cf49d233294d3cfba6dbf238cc345a5a2161298704e9cf400', text_vm=0, fat_offset=16384)
SIGNED = '(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax & 0xffffffffffffffff'


def configuration(process, role='lsd'):
    if role != 'lsd': raise ValueError('only original lsd is observed')
    maps = Path('/proc', str(process['pid']), 'maps').read_text()
    return type_configuration(mapped_configuration(process, maps), repeat=True)


def configure(cfg):
    cfg['images']['store'] = STORE
    # The receiving snapshot changes the host kernel's bindings, not these code offsets.
    cfg['images']['kernel']['sha256'] = '9a1c51161cf92a0ff1a6aa5639c49862d3c4f8b81a3ce897a359ac6169595c5a'
    cfg.update(initial=['store_replace'], max_events=2048, profile_seconds=3700,
               observer_seconds=3700, sample_interval=10)
    stages = cfg['stages'] = dict(
        store_replace=dict(image='store', vm=0x18b8c, select_thread=True,
            capture=dict(selector='string(rsi)', original_url='rdx', temporary_url='rcx',
                         options='r9', chain='return_chain(rbp)'),
            static_add=['store_return', 'bsd_entry', 'attr_entry', 'attrat_entry']),
        store_return=dict(image='store', vm=0x18b92, selected_only=True,
            capture=dict(success='rax & 255', error='opaque(word(rbp-0xa8),128)'),
            remove=['bsd_entry','bsd_return','attr_entry','attr_return','attrat_entry','attrat_return'],
            finish=True),
        bsd_entry=dict(image='kernel', vm=0x5002c, selected_only=True, remember=True,
            capture=dict(number='rax', arguments='[rdi,rsi,rdx,rcx,r8,r9]',
                path='string(rdi) if rax in (5,9,10,12,33,128,188,190,220,234,236,240) else None',
                second_path='string(rsi) if rax==128 else None',
                chain='return_chain(rbp)'), next_address='word(rsp)', add=['bsd_return']),
        bsd_return=dict(vm=0, selected_only=True,
            capture=dict(raw_result=SIGNED, request="saved['bsd_entry']"), static_add=['bsd_entry']))
    # Rotate candidate banks at control-flow boundaries; Apple text is never patched.
    csi = next((k for k, v in cfg['images'].items()
                if v.get('sha256') == '291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2'), None)
    if csi is None:
        cfg['images']['csi'] = dict(image='/System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal',
            sha256='291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2', text_vm=0, fat_offset=16384)
        csi = 'csi'
    stages['store_replace']['static_add'] = ['store_return', 'bsd_entry', 'amkrtemp', 'metadata']
    stages['bsd_entry']['capture'].update(
        path='string(rsi) if rax==488 else string(rdi) if rax in (5,9,10,12,33,128,188,190,220,234,236,240) else None',
        second_path='string(rcx) if rax==488 else string(rsi) if rax in (9,128) else None')
    def call(name, vm, capture, removed=(), restored=()):
        stages[name] = dict(image=csi, vm=vm, selected_only=True, remember=True,
            capture=dict(arguments='[rdi,rsi,rdx,rcx,r8,r9]', **capture),
            remove=list(removed), next_address='rip+5', add=[name+'_return'])
        stages[name+'_return'] = dict(vm=0, selected_only=True,
            capture=dict(result=SIGNED, errno='tsd_errno()', request="saved['"+name+"']"),
            static_add=list(restored))
    call('amkrtemp', 0x2384a, dict(path='string(rdi)'))
    stages['metadata'] = dict(image=csi, vm=0x2424f, selected_only=True, remember=True,
        capture=dict(url='rdi', dictionary='rsi', error_out='rdx'),
        remove=['amkrtemp','amkrtemp_return','bsd_entry','bsd_return'],
        static_add=['metadata_return','filtered','setter'])
    stages['metadata_return'] = dict(image=csi, vm=0x24254, selected_only=True,
        capture=dict(success='rax & 255', error="opaque(word(saved['metadata']['error_out']),128)"),
        remove=['filtered','setter','filtered_return','setter_return','bsd_entry','bsd_return'],
        static_add=['bsd_entry','move_selector','removefile'])
    for name, vm, other in [('filtered',0x1b170,'setter'), ('setter',0x1be30,'filtered')]:
        call(name, vm, dict(path='string(rdi)', attributes='opaque(rsi,24)', buffer='rdx', size='rcx', options='r8'),
             removed=[other], restored=[name,other])
        stages[name]['static_add']=['bsd_entry']
        stages[name+'_return']['remove']=['bsd_entry','bsd_return']
    # This original branch selects the swap or fallback algorithm. Before it,
    # the backup-removal helper remains observable. Afterwards there are at
    # most two candidate calls plus the raw BSD boundary and final return.
    stages['move_selector'] = dict(image=csi, vm=0x242f8, selected_only=True,
        capture=dict(fallback='word(rbp-0x8e8) & 255'), remove=['removefile'],
        next_stage="'fallback_ready' if word(rbp-0x8e8) & 255 else 'swap_ready'")
    stages['fallback_ready'] = dict(image=csi, vm=0x24305, selected_only=True,
        capture={}, static_add=['link','rename'])
    stages['swap_ready'] = dict(image=csi, vm=0x24437, selected_only=True,
        capture={}, static_add=['swap','removefile'])
    call('swap',0x2449b,dict(path='string(rdi)',second_path='string(rsi)',flags='rdx'),
         removed=['removefile'], restored=['swap','removefile'])
    call('link',0x25062,dict(path='string(rdi)',second_path='string(rsi)'),
         removed=['rename'], restored=['rename','removefile'])
    call('rename',0x24c45,dict(path='string(rdi)',second_path='string(rsi)'),
         removed=['link','removefile'], restored=['rename','removefile'])
    call('removefile',0x24f76,dict(path='string(rdi)',flags='rdx'),
         removed=['swap','rename','move_selector'], restored=())
    stages['removefile_return']['next_stage'] = "'remove_preflight_done' if 'metadata' in saved and 'move_selector' not in saved else 'remove_late_done'"
    stages['move_selector']['remember'] = True
    stages['remove_preflight_done'] = dict(image=csi, vm=0x24f7e, selected_only=True,
        capture={}, static_add=['move_selector','removefile'])
    stages['remove_late_done'] = dict(image=csi, vm=0x24f7e, selected_only=True,
        capture={}, static_add=['removefile'])
    # The Linux boundary preserves the expanded path operand as well as the
    # actual host errno; this joins CSI's input to what our stack used.
    stages['linux_entry'] = dict(image='kernel', vm=0x46590, selected_only=True,
        accept='rdi in (2,4,6,21,76,82,83,84,86,87,88,89,90,92,94,133,137,191,192,194,195,257,258,261,262,263,264,265,266,267,268,269,280,316,332)',
        remember=True, next_address='word(rsp)', add=['linux_return'],
        capture=dict(number='rdi', arguments='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',
            path='string(rdx) if rdi in (257,258,261,262,263,264,265,267,268,269,280,316,332) else string(rsi)',
            second_path='string(r8) if rdi in (264,265,316) else string(rcx) if rdi==266 else string(rdx) if rdi in (82,86,88) else None',
            chain='return_chain(rbp)'))
    stages['linux_return'] = dict(vm=0, selected_only=True,
        capture=dict(raw_result=SIGNED, request="saved['linux_entry']"), static_add=['linux_entry'])
    for spec in stages.values():
        for key in ('add','static_add','remove'):
            if key in spec:
                spec[key] = [dict(bsd_entry='linux_entry',bsd_return='linux_return').get(name,name) for name in spec[key]]
    stages['store_return']['remove'] = [name for name in stages if name != 'store_return']
    return cfg


def type_configuration(cfg, repeat=False):
    """Follow cache fills and the four type getters using at most four slots."""
    cfg = configure(cfg)
    csi = next(k for k,v in cfg['images'].items() if v.get('sha256') ==
        '291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2')
    old = cfg['stages']
    stages = cfg['stages'] = {k:old[k] for k in ('store_replace','store_return')}
    stages['store_replace']['static_add'] = ['store_return','original_cache']
    for name, vm, following in [('original_cache',0x22f38,'temporary_cache'),
                                ('temporary_cache',0x2302d,'original_directory')]:
        stages[name] = dict(image=csi,vm=vm,selected_only=True,remember=True,
            capture=dict(url='opaque(rdi,64)', url_string='opaque(word(rdi+24),256)',
                keys='opaque(rsi,128)',resource_info='rdx',error_out='rcx'),
            next_address='rip+5',add=[name+'_return'],static_add=['attributes'])
        stages[name+'_return'] = dict(vm=0,selected_only=True,
            capture=dict(success='rax & 255',request="saved['"+name+"']",
                cache="opaque(saved['"+name+"']['resource_info'],256)",
                error="opaque(word(saved['"+name+"']['error_out']),128)"),
            remove=['attributes','attributes_return'],static_add=[following])
    stages['attributes'] = dict(image=csi,vm=0x26179,selected_only=True,remember=True,
        capture=dict(request="attr_request('getattrlist',r)"),
        next_address='word(rsp)',add=['attributes_return'])
    stages['attributes_return'] = dict(vm=0,selected_only=True,
        capture=dict(response="attr_result(saved['attributes']['request'],rax)"),
        static_add=['attributes'])
    for name,vm,kind,following in [
        ('original_directory',0x23057,'directory','original_file'),
        ('original_file',0x23081,'file','temporary_directory'),
        ('temporary_directory',0x230ac,'directory','temporary_file'),
        ('temporary_file',0x230d6,'file','type_passed')]:
        stages[name]=dict(image=csi,vm=vm,selected_only=True,remember=True,
            capture=dict(url='opaque(rdi,64)',url_string='opaque(word(rdi+24),256)',
                value_out='rsi',error_out='rdx'),next_address='rip+5',
            add=[name+'_return'],static_add=[kind+'_property'])
        spec=stages[name+'_return']=dict(vm=0,selected_only=True,
            capture=dict(success='rax & 255',value="opaque(saved['"+name+"']['value_out'],1)",
                request="saved['"+name+"']"),remove=[kind+'_property',kind+'_property_return',kind+'_producer'],
            static_add=[following])
        if kind=='directory':
            spec.pop('static_add')
            skip='temporary_directory' if name.startswith('original') else 'type_passed'
            spec['next_stage']="'"+skip+"' if word(saved['"+name+"']['value_out']) & 255 else '"+following+"'"
    for kind,vm in [('directory',0x24dde),('file',0x24e38)]:
        stages[kind+'_property']=dict(image=csi,vm=vm,selected_only=True,remember=True,
            capture=dict(key='opaque(rsi,64)',key_string='opaque(word(rsi+16),128)',
                value_out='rdx',url='rdi'),next_address='rip+5',add=[kind+'_property_return'],
            static_add=[kind+'_producer'])
        stages[kind+'_property_return']=dict(vm=0,selected_only=True,
            capture=dict(success='rax & 255', true_value='word(word(rip-'+str(vm+5)+'+0x337b0))', value="opaque(word(saved['"+kind+"_property']['value_out']),64)",
                request="saved['"+kind+"_property']"))
    for kind,vm in [('directory',0x18260),('file',0x184c0)]:
        stages[kind+'_producer']=dict(image=csi,vm=vm,selected_only=True,
            capture=dict(url='rdi',attributes='opaque(rsi,256)',mode='word(rsi+16) & 0xffffffff',value_out='rdx'))
    stages.update({name: spec for name,spec in old.items() if name not in stages})
    stages['type_passed']=dict(image=csi,vm=0x230f0,selected_only=True,capture={},
        static_add=['linux_entry','amkrtemp','metadata'])
    for name,vm in [('original_type_error',0x24802),('temporary_type_error',0x2481f)]:
        stages[name]=dict(image=csi,vm=vm,selected_only=True,
            capture=dict(original='opaque(r13,64)',temporary='opaque(rbx,64)',
                frame='opaque(rbp-0x87a,64)'))
    # Arm each error branch only after its corresponding file getter returns.
    for name in ('original_file','temporary_file'):
        stages[name+'_return']['static_add'].append(name.replace('_file','_type_error'))
    stages['temporary_directory']['remove']=['original_type_error']
    stages['type_passed']['remove']=['temporary_type_error']
    stages['store_return']['remove']= [n for n in stages if n!='store_return']
    if repeat:
        stages['store_return'].update(finish=False,static_add=['store_replace'])
    return cfg


def owned_processes(rows, prefix):
    by_pid = {row['pid']: row for row in rows}
    result = []
    for row in rows:
        ancestor = row
        for _ in range(32):
            if ancestor.get('comm') == 'darlingserver':
                if ancestor.get('argv', [])[1:2] == [str(prefix)]: result.append(row)
                break
            ancestor = by_pid.get(ancestor.get('ppid'))
            if ancestor is None: break
    return result


def main():
    import sys
    from tools import measure_bootstrap_log_stream as controller
    output=Path(sys.argv[1]);output.mkdir(exist_ok=True)
    controller.configuration=configuration
    controller.render=render
    from tools import observe_bootstrap_container_result as lifetime
    from tools.measure_containermanager_fate import GROUP_PREFIX
    census = controller.c.census
    controller.c.census = lambda: owned_processes(census(), GROUP_PREFIX)
    controlled = lifetime.controlled_debugger
    def bounded(command, stop, seconds, stdout, stderr):
        return controlled(command, stop, 3800, stdout, stderr)
    lifetime.controlled_debugger = bounded
    try:
        return controller.capture(output)
    finally:
        lifetime.controlled_debugger = controlled
        controller.c.census = census


if __name__=='__main__': main()
