"""Trace replacement preflight in original lsd; only read registers and memory."""
from pathlib import Path
from tools.observe_bootstrap_bundle_node import configuration as mapped_configuration
from tools.measure_bootstrap_log_stream import render as base_render


def render(config, source_root=None):
    script = base_render(config, source_root).replace(
        "profile_deadline=time.monotonic()+1200", "profile_deadline=time.monotonic()+3700")
    script = script.replace("if spec.get('select_thread'): selected_thread=tid",
        "r['int_flags']=int(gdb.parse_and_eval('$eflags'))\n            if spec.get('select_thread'): selected_thread=tid")
    helpers = r'''
def safe_word(address):
    try: return word(address) if address else 0
    except (gdb.error, ValueError, OverflowError): return 0
def safe_opaque(address, size):
    try: return opaque(address,size)
    except (gdb.error, ValueError, OverflowError) as error:
        return dict(address=address,unavailable=str(error))
def path_text(address):
    try:
        value=string(address)
        return value if value and (value.startswith('/') or value.startswith('file:')) else None
    except (gdb.error, ValueError, OverflowError): return None
'''
    script = script.replace('def memory(a, n):', helpers+'\ndef memory(a, n):')
    return script.replace('word=word, string=string, opaque=opaque, slide=slide,',
        'safe_opaque=safe_opaque, safe_word=safe_word, path_text=path_text, word=word, string=string, opaque=opaque, slide=slide,')

STORE = dict(image='/System/Library/PrivateFrameworks/CoreServicesStore.framework/CoreServicesStore',
    sha256='688fb8d8cbb2fe6cf49d233294d3cfba6dbf238cc345a5a2161298704e9cf400', text_vm=0, fat_offset=16384)
SIGNED = '(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax & 0xffffffffffffffff'


def configuration(process, role='lsd'):
    if role != 'lsd': raise ValueError('only original lsd is observed')
    maps = Path('/proc', str(process['pid']), 'maps').read_text()
    return calltrace_configuration(mapped_configuration(process, maps))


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


def setter_configuration(cfg):
    """Observe only metadata and setattrlist, keeping three hardware slots."""
    cfg = configure(cfg)
    names = ('store_replace', 'store_return', 'metadata', 'metadata_return', 'setter', 'setter_return')
    cfg['stages'] = stages = {name: cfg['stages'][name] for name in names}
    stages['store_replace']['static_add'] = ['store_return', 'metadata']
    stages['metadata']['remove'] = []
    stages['metadata']['static_add'] = ['metadata_return', 'setter']
    stages['setter']['remove'] = []
    stages['setter']['static_add'] = []
    stages['setter']['capture'].update(
        bitmap='[word(rsi+4) & 0xffffffff, word(rsi+8) & 0xffffffff, word(rsi+12) & 0xffffffff, word(rsi+16) & 0xffffffff, word(rsi+20) & 0xffffffff]',
        packed_buffer='safe_opaque(rdx, rcx if 0 <= rcx < 256 else 256)')
    stages['setter_return']['capture']['result'] = '(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    stages['setter_return']['remove'] = []
    stages['setter_return']['static_add'] = ['setter']
    stages['metadata_return']['remove'] = ['setter', 'setter_return']
    stages['metadata_return']['static_add'] = []
    stages['store_return'].update(remove=list(names[2:]), finish=False, static_add=['store_replace'])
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



# Offline llvm-objdump enumeration of original CSI SHA 291d08ee...;
# (site, opcode, return/fallthrough, next control, taken control, callee, error register).
# Includes all 203 calls from 0x2302d through the last cold block at 0x24bc4.
CALLTRACE = [
    (0x2302d, 'callq', 0x23032, 0x23038, None, '__FSURLCacheResourcePropertiesForKeys', 'rcx'),
    (0x23038, 'callq', 0x2303d, 0x23040, None, '_CFRelease', None),
    (0x23040, 'je', 0x23046, 0x23057, 0x234ab, '', None),
    (0x23057, 'callq', 0x2305c, 0x2305e, None, '__ZL15_URLIsDirectoryPK7__CFURLPhPP9__CFError ## _URLIsDirectory(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x2305e, 'je', 0x23064, 0x2306e, 0x234ab, '', None),
    (0x2306e, 'jne', 0x23070, 0x23081, 0x230ac, '', None),
    (0x23081, 'callq', 0x23086, 0x23088, None, '__ZL10_URLIsFilePK7__CFURLPhPP9__CFError ## _URLIsFile(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x23088, 'je', 0x2308e, 0x23095, 0x234ab, '', None),
    (0x23095, 'je', 0x2309b, 0x230ac, 0x23482, '', None),
    (0x230ac, 'callq', 0x230b1, 0x230b3, None, '__ZL15_URLIsDirectoryPK7__CFURLPhPP9__CFError ## _URLIsDirectory(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x230b3, 'je', 0x230b9, 0x230c3, 0x234ab, '', None),
    (0x230c3, 'jne', 0x230c5, 0x230d6, 0x23101, '', None),
    (0x230d6, 'callq', 0x230db, 0x230dd, None, '__ZL10_URLIsFilePK7__CFURLPhPP9__CFError ## _URLIsFile(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x230dd, 'je', 0x230e3, 0x230ea, 0x234ab, '', None),
    (0x230ea, 'je', 0x230f0, 0x23101, 0x2482d, '', None),
    (0x23101, 'callq', 0x23106, 0x23108, None, '__ZL12_URLIsLockedPK7__CFURLPhPP9__CFError ## _URLIsLocked(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x23108, 'je', 0x2310e, 0x23115, 0x234ab, '', None),
    (0x23115, 'jne', 0x2311b, 0x2312c, 0x23482, '', None),
    (0x2312c, 'callq', 0x23131, 0x23133, None, '__ZL12_URLIsLockedPK7__CFURLPhPP9__CFError ## _URLIsLocked(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x23133, 'je', 0x23139, 0x23140, 0x234ab, '', None),
    (0x23140, 'jne', 0x23146, 0x23172, 0x2482d, '', None),
    (0x23172, 'callq', 0x23177, 0x23179, None, '_CFURLGetFileSystemRepresentation', None),
    (0x23179, 'je', 0x2317b, 0x2317b, 0x231c1, '', None),
    (0x2317b, 'callq', 0x23180, 0x23195, None, '__CFGetEUID', None),
    (0x23195, 'callq', 0x2319a, 0x2319c, None, '_accessx_np', None),
    (0x2319c, 'je', 0x2319e, 0x2319e, 0x23214, '', None),
    (0x2319e, 'callq', 0x231a3, 0x231a7, None, '___error', None),
    (0x231a7, 'jne', 0x231a9, 0x23482, 0x231c1, '', None),
    (0x231c1, 'callq', 0x231c6, 0x231e0, None, '_CFGetAllocator', None),
    (0x231e0, 'callq', 0x231e5, 0x234ab, None, '__FSURLCreateStandardError', None),
    (0x23214, 'jne', 0x23216, 0x23220, 0x23482, '', None),
    (0x23220, 'jne', 0x23222, 0x23241, 0x2329a, '', None),
    (0x23241, 'callq', 0x23246, 0x23248, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x23248, 'je', 0x2324e, 0x23255, 0x234ab, '', None),
    (0x23255, 'callq', 0x2325a, 0x23267, None, '_CFBooleanGetValue', None),
    (0x23267, 'callq', 0x2326c, 0x2329a, None, '_CFRelease', None),
    (0x2329a, 'callq', 0x2329f, 0x232a1, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x232a1, 'je', 0x232a7, 0x232b8, 0x234ab, '', None),
    (0x232b8, 'callq', 0x232bd, 0x232c6, None, '_CFBooleanGetValue', None),
    (0x232c6, 'callq', 0x232cb, 0x232e9, None, '_CFRelease', None),
    (0x232e9, 'callq', 0x232ee, 0x232f7, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x232f7, 'je', 0x232fd, 0x2330c, 0x233bb, '', None),
    (0x2330c, 'callq', 0x23311, 0x2331a, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x2331a, 'je', 0x2331c, 0x23323, 0x23394, '', None),
    (0x23323, 'callq', 0x23328, 0x23332, None, '_CFEqual', None),
    (0x23332, 'callq', 0x23337, 0x2333e, None, '_CFRelease', None),
    (0x2333e, 'callq', 0x23343, 0x2334d, None, '_CFRelease', None),
    (0x2334d, 'je', 0x2334f, 0x23482, 0x233bb, '', None),
    (0x23369, 'callq', 0x2336e, 0x234c4, None, '__URLReplaceObject.cold.1', None),
    (0x23394, 'callq', 0x23399, 0x233bb, None, '_CFRelease', None),
    (0x233bb, 'callq', 0x233c0, 0x233c2, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x233c2, 'je', 0x233c8, 0x233d7, 0x23482, '', None),
    (0x233d7, 'callq', 0x233dc, 0x233e5, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x233e5, 'je', 0x233eb, 0x233f2, 0x2346f, '', None),
    (0x233f2, 'callq', 0x233f7, 0x23400, None, '_CFEqual', None),
    (0x23400, 'callq', 0x23405, 0x2340c, None, '_CFRelease', None),
    (0x2340c, 'callq', 0x23411, 0x23413, None, '_CFRelease', None),
    (0x23413, 'je', 0x23415, 0x2342d, 0x23482, '', None),
    (0x2342d, 'callq', 0x23432, 0x2343b, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x2343b, 'je', 0x2343d, 0x2344a, 0x234ab, '', None),
    (0x2344a, 'je', 0x23450, 0x2345e, 0x237bc, '', None),
    (0x2345e, 'callq', 0x23463, 0x237c7, None, '_CFURLCreateCopyAppendingPathComponent', None),
    (0x2346f, 'callq', 0x23474, 0x23482, None, '_CFRelease', None),
    (0x23482, 'callq', 0x23487, 0x234ab, None, '_CFRetain', None),
    (0x234ab, 'callq', 0x234b0, 0x234b7, None, '_CFRelease', None),
    (0x234b7, 'callq', 0x234bc, 0x234c4, None, '_CFRelease', None),
    (0x234c4, 'je', 0x234c6, 0x234c9, 0x236f0, '', None),
    (0x234c9, 'jne', 0x234cb, 0x234dc, 0x236f0, '', None),
    (0x234dc, 'jne', 0x234de, 0x234e8, 0x2355c, '', None),
    (0x234e8, 'je', 0x234ea, 0x23520, 0x23547, '', None),
    (0x23520, 'callq', 0x23525, 0x2355c, None, '_CFErrorCreateWithUserInfoKeysAndValues', None),
    (0x23547, 'callq', 0x2354c, 0x2355c, None, '_CFErrorCreate', None),
    (0x2355c, 'je', 0x2355e, 0x235d8, 0x23574, '', None),
    (0x23574, 'je', 0x23576, 0x23579, 0x235b2, '', None),
    (0x23579, 'callq', 0x2357e, 0x23588, None, '_CFErrorGetDomain', None),
    (0x23588, 'callq', 0x2358d, 0x235b2, None, '_CFErrorGetCode', None),
    (0x235b2, 'callq', 0x235b7, 0x235d8, None, '__FSURLTranslateDomainAndCodeToCocoaError', None),
    (0x235d8, 'callq', 0x235dd, 0x235e3, None, '_CFDictionaryCreateMutable', None),
    (0x235e3, 'je', 0x235e9, 0x235f6, 0x236a1, '', None),
    (0x235f6, 'callq', 0x235fb, 0x23605, None, '_CFDictionarySetValue', None),
    (0x23605, 'je', 0x23607, 0x23611, 0x23627, '', None),
    (0x23611, 'callq', 0x23616, 0x23627, None, '_CFDictionarySetValue', None),
    (0x23627, 'callq', 0x2362c, 0x23639, None, '_CFDictionarySetValue', None),
    (0x23639, 'jne', 0x2363b, 0x23648, 0x23657, '', None),
    (0x23648, 'callq', 0x2364d, 0x23657, None, '_CFDictionarySetValue', None),
    (0x23657, 'je', 0x23659, 0x23666, 0x23672, '', None),
    (0x23666, 'callq', 0x2366b, 0x23672, None, '_CFDictionarySetValue', None),
    (0x23672, 'je', 0x23674, 0x23685, 0x236a1, '', None),
    (0x23685, 'callq', 0x2368a, 0x236a1, None, '_CFDictionarySetValue', None),
    (0x236a1, 'callq', 0x236a6, 0x236b1, None, '_CFErrorCreate', None),
    (0x236b1, 'jne', 0x236b3, 0x236c0, 0x236cf, '', None),
    (0x236c0, 'callq', 0x236c5, 0x236cf, None, '_CFErrorCreate', None),
    (0x236cf, 'je', 0x236d1, 0x236d4, 0x236f0, '', None),
    (0x236d4, 'callq', 0x236d9, 0x236f0, None, '_CFRelease', None),
    (0x236f0, 'je', 0x236f2, 0x236f2, 0x236fa, '', None),
    (0x236f2, 'callq', 0x236f7, 0x236fa, None, '_CFRelease', None),
    (0x236fa, 'je', 0x236fc, 0x236ff, 0x2370e, '', None),
    (0x236ff, 'callq', 0x23704, 0x2370e, None, '_CFRelease', None),
    (0x2370e, 'je', 0x23710, 0x23710, 0x2371c, '', None),
    (0x23710, 'callq', 0x23715, 0x2371c, None, '_CFRelease', None),
    (0x2371c, 'callq', 0x23721, 0x23724, None, '_CFRelease', None),
    (0x23724, 'je', 0x23726, 0x23729, 0x23735, '', None),
    (0x23729, 'callq', 0x2372e, 0x23735, None, '_CFRelease', None),
    (0x23735, 'callq', 0x2373a, 0x23741, None, '_CFURLClearResourcePropertyCache', None),
    (0x23741, 'callq', 0x23746, 0x23749, None, '_CFURLClearResourcePropertyCache', None),
    (0x23749, 'je', 0x2374b, 0x23750, 0x2379d, '', None),
    (0x23750, 'jne', 0x23752, 0x2375e, 0x2379d, '', None),
    (0x2375e, 'callq', 0x23763, 0x23765, None, '_os_log_type_enabled', None),
    (0x23765, 'jne', 0x2376b, 0x23786, 0x23936, '', None),
    (0x23786, 'callq', 0x2378b, 0x2379d, None, '_CFErrorCreate', None),
    (0x2379d, 'jne', 0x237a3, 0x237b8, 0x24b8f, '', None),
    (0x237b8, 'retq', 0x237b9, None, None, '', None),
    (0x237bc, 'callq', 0x237c1, 0x237c7, None, '_CFRetain', None),
    (0x237c7, 'je', 0x237cd, 0x237f8, 0x24862, '', None),
    (0x237f8, 'je', 0x237fe, 0x2380e, 0x238a2, '', None),
    (0x2380e, 'je', 0x23814, 0x2381c, 0x2395d, '', None),
    (0x2381c, 'jne', 0x23822, 0x23836, 0x238c0, '', None),
    (0x23836, 'callq', 0x2383b, 0x2383d, None, '_CFURLGetFileSystemRepresentation', None),
    (0x2383d, 'je', 0x23843, 0x2384a, 0x24b58, '', None),
    (0x2384a, 'callq', 0x2384f, 0x23859, None, '__amkrtemp', None),
    (0x23859, 'je', 0x2385f, 0x23865, 0x24b42, '', None),
    (0x23865, 'callq', 0x2386a, 0x23877, None, '_strlen', None),
    (0x23877, 'callq', 0x2387c, 0x23882, None, '_CFURLCreateFromFileSystemRepresentation', None),
    (0x23882, 'callq', 0x23887, 0x23891, None, '_free', None),
    (0x23891, 'je', 0x23897, 0x238d8, 0x24b58, '', None),
    (0x238a2, 'je', 0x238a8, 0x238c0, 0x2395d, '', None),
    (0x238c0, 'callq', 0x238c5, 0x238cf, None, '_CFURLCreateCopyAppendingPathComponent', None),
    (0x238cf, 'je', 0x238d5, 0x238d8, 0x24a87, '', None),
    (0x238d8, 'callq', 0x238dd, 0x238e0, None, '_CFURLCopyLastPathComponent', None),
    (0x238e0, 'je', 0x238e2, 0x238ec, 0x2395d, '', None),
    (0x238ec, 'callq', 0x238f1, 0x238f4, None, '_CFURLCopyLastPathComponent', None),
    (0x238f4, 'je', 0x238f6, 0x238ff, 0x23943, '', None),
    (0x238ff, 'callq', 0x23904, 0x2390a, None, '_CFEqual', None),
    (0x2390a, 'callq', 0x2390f, 0x23912, None, '_CFRelease', None),
    (0x23912, 'callq', 0x23917, 0x2391a, None, '_CFRelease', None),
    (0x2391a, 'jne', 0x23920, 0x2395d, 0x2492d, '', None),
    (0x23936, 'callq', 0x2393b, 0x23786, None, '__URLReplaceObject.cold.4', None),
    (0x23943, 'callq', 0x23948, 0x2395d, None, '_CFRelease', None),
    (0x2395d, 'jne', 0x23963, 0x23978, 0x24295, '', None),
    (0x23978, 'callq', 0x2397d, 0x23987, None, '_CFDictionaryCreateMutable', None),
    (0x23987, 'je', 0x2398d, 0x239d5, 0x246f8, '', None),
    (0x239d5, 'callq', 0x239da, 0x239dc, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x239dc, 'je', 0x239e2, 0x239ea, 0x24980, '', None),
    (0x239ea, 'je', 0x239f0, 0x23a08, 0x24980, '', None),
    (0x23a08, 'callq', 0x23a0d, 0x23a0f, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x23a0f, 'je', 0x23a15, 0x23a1d, 0x24968, '', None),
    (0x23a1d, 'je', 0x23a23, 0x23a26, 0x24968, '', None),
    (0x23a26, 'callq', 0x23a2b, 0x23a35, None, '_CFFileSecurityCreate', None),
    (0x23a35, 'je', 0x23a3b, 0x23a49, 0x24049, '', None),
    (0x23a49, 'callq', 0x23a4e, 0x23a50, None, '_CFFileSecurityGetMode', None),
    (0x23a50, 'je', 0x23a56, 0x23a69, 0x2403d, '', None),
    (0x23a69, 'je', 0x23a6b, 0x23a78, 0x23afc, '', None),
    (0x23a78, 'jne', 0x23a7a, 0x23aa8, 0x23afc, '', None),
    (0x23aa8, 'je', 0x23aae, 0x23afc, 0x23afc, '', None),
    (0x23afc, 'callq', 0x23b01, 0x23b03, None, '_CFFileSecurityGetGroup', None),
    (0x23b03, 'je', 0x23b09, 0x23b17, 0x2403d, '', None),
    (0x23b17, 'callq', 0x23b1c, 0x23b1e, None, '_CFFileSecurityGetGroup', None),
    (0x23b1e, 'je', 0x23b24, 0x23b30, 0x2403d, '', None),
    (0x23b30, 'jne', 0x23b32, 0x23bed, 0x23b62, '', None),
    (0x23b62, 'callq', 0x23b67, 0x23b6c, None, '__CFGetEUID', None),
    (0x23b6c, 'callq', 0x23b71, 0x23b73, None, '_mbr_uid_to_uuid', None),
    (0x23b73, 'jne', 0x23b79, 0x23b82, 0x23bed, '', None),
    (0x23b82, 'callq', 0x23b87, 0x23b89, None, '_mbr_gid_to_uuid', None),
    (0x23b89, 'jne', 0x23b8f, 0x23ba4, 0x23bed, '', None),
    (0x23ba4, 'callq', 0x23ba9, 0x23bab, None, '_mbr_check_membership', None),
    (0x23bab, 'jne', 0x23bb1, 0x23bed, 0x23bed, '', None),
    (0x23bed, 'callq', 0x23bf2, 0x23bf4, None, '_CFFileSecuritySetMode', None),
    (0x23bf4, 'je', 0x23bfa, 0x23c08, 0x2403d, '', None),
    (0x23c08, 'callq', 0x23c0d, 0x23c0f, None, '_CFFileSecurityCopyAccessControlList', None),
    (0x23c0f, 'je', 0x23c15, 0x23c25, 0x23cbc, '', None),
    (0x23c25, 'je', 0x23c2b, 0x23c44, 0x23d99, '', None),
    (0x23c44, 'je', 0x23c4a, 0x23c60, 0x23cf6, '', None),
    (0x23c60, 'callq', 0x23c65, 0x23c67, None, '_acl_get_entry', None),
    (0x23c67, 'jne', 0x23c6d, 0x23c77, 0x23d45, '', None),
    (0x23c77, 'callq', 0x23c7c, 0x23c84, None, '_acl_get_permset', None),
    (0x23c84, 'jne', 0x23c86, 0x23c92, 0x23c60, '', None),
    (0x23c92, 'callq', 0x23c97, 0x23c99, None, '_acl_delete_perm', None),
    (0x23c99, 'jne', 0x23c9b, 0x23ca9, 0x23c60, '', None),
    (0x23ca9, 'callq', 0x23cae, 0x23c60, None, '_acl_set_permset', None),
    (0x23cbc, 'callq', 0x23cc1, 0x23cc3, None, '_CFFileSecuritySetAccessControlList', None),
    (0x23cc3, 'jne', 0x23cc9, 0x2403d, 0x23dc8, '', None),
    (0x23cf6, 'callq', 0x23cfb, 0x23cfd, None, '_acl_get_entry', None),
    (0x23cfd, 'jne', 0x23cff, 0x23d09, 0x23d45, '', None),
    (0x23d09, 'callq', 0x23d0e, 0x23d16, None, '_acl_get_permset', None),
    (0x23d16, 'jne', 0x23d18, 0x23d24, 0x23cf6, '', None),
    (0x23d24, 'callq', 0x23d29, 0x23d2b, None, '_acl_add_perm', None),
    (0x23d2b, 'jne', 0x23d2d, 0x23d3b, 0x23cf6, '', None),
    (0x23d3b, 'callq', 0x23d40, 0x23cf6, None, '_acl_set_permset', None),
    (0x23d45, 'jne', 0x23d47, 0x23d47, 0x23d76, '', None),
    (0x23d47, 'callq', 0x23d4c, 0x23d76, None, '___error', None),
    (0x23d76, 'je', 0x23d78, 0x2403d, 0x23d99, '', None),
    (0x23d99, 'callq', 0x23d9e, 0x23db0, None, '_CFFileSecuritySetAccessControlList', None),
    (0x23db0, 'callq', 0x23db5, 0x23dc0, None, '_acl_free', None),
    (0x23dc0, 'je', 0x23dc6, 0x23dc8, 0x2403d, '', None),
    (0x23dc8, 'je', 0x23dca, 0x23e5b, 0x23df6, '', None),
    (0x23df6, 'callq', 0x23dfb, 0x23dfe, None, '_CFFileSecurityCreateCopy', None),
    (0x23dfe, 'je', 0x23e00, 0x23e0a, 0x23e5b, '', None),
    (0x23e0a, 'callq', 0x23e0f, 0x23e11, None, '_CFFileSecuritySetMode', None),
    (0x23e11, 'je', 0x23e13, 0x23e1c, 0x23e31, '', None),
    (0x23e1c, 'callq', 0x23e21, 0x23e23, None, '_CFFileSecuritySetGroup', None),
    (0x23e23, 'je', 0x23e25, 0x23e5b, 0x23e31, '', None),
    (0x23e31, 'callq', 0x23e36, 0x23e5b, None, '_CFRelease', None),
    (0x23e5b, 'callq', 0x23e60, 0x23e62, None, '_CFFileSecurityGetMode', None),
    (0x23e62, 'je', 0x23e68, 0x23e76, 0x2402b, '', None),
    (0x23e76, 'jne', 0x23e7c, 0x23e99, 0x2402b, '', None),
    (0x23e99, 'callq', 0x23e9e, 0x23ea7, None, '_CFFileSecurityCopyAccessControlList', None),
    (0x23ea7, 'callq', 0x23eac, 0x23eb3, None, '_CFFileSecurityCopyAccessControlList', None),
    (0x23eb3, 'je', 0x23eb9, 0x23ebc, 0x2403d, '', None),
    (0x23ebc, 'jne', 0x23ebe, 0x23ec0, 0x23ece, '', None),
    (0x23ec0, 'callq', 0x23ec5, 0x23ece, None, '_acl_init', None),
    (0x23ece, 'jne', 0x23ed0, 0x23ed2, 0x23ee5, '', None),
    (0x23ed2, 'callq', 0x23ed7, 0x23ee5, None, '_acl_init', None),
    (0x23ee5, 'callq', 0x23eea, 0x23ef4, None, '_acl_size', None),
    (0x23ef4, 'jle', 0x23efa, 0x23f04, 0x24009, '', None),
    (0x23f04, 'callq', 0x23f09, 0x23f0c, None, '_acl_size', None),
    (0x23f0c, 'jne', 0x23f12, 0x23f1a, 0x24009, '', None),
    (0x23f1a, 'callq', 0x23f1f, 0x23f2a, None, '_malloc_type_malloc', None),
    (0x23f2a, 'callq', 0x23f2f, 0x23f43, None, '_malloc_type_malloc', None),
    (0x23f43, 'jne', 0x23f49, 0x23f56, 0x23fe7, '', None),
    (0x23f56, 'callq', 0x23f5b, 0x23f5e, None, '_acl_copy_ext', None),
    (0x23f5e, 'jle', 0x23f64, 0x23f71, 0x23fe7, '', None),
    (0x23f71, 'callq', 0x23f76, 0x23f79, None, '_acl_copy_ext', None),
    (0x23f79, 'jle', 0x23f7b, 0x23f84, 0x23fe7, '', None),
    (0x23f84, 'callq', 0x23f89, 0x23f8e, None, '_memcmp', None),
    (0x23f8e, 'callq', 0x23f93, 0x23f96, None, '_free', None),
    (0x23f96, 'callq', 0x23f9b, 0x23fa2, None, '_free', None),
    (0x23fa2, 'callq', 0x23fa7, 0x23fae, None, '_acl_free', None),
    (0x23fae, 'callq', 0x23fb3, 0x23fc3, None, '_acl_free', None),
    (0x23fc3, 'jne', 0x23fc5, 0x2403d, 0x2402b, '', None),
    (0x23fe7, 'callq', 0x23fec, 0x23fef, None, '_free', None),
    (0x23fef, 'callq', 0x23ff4, 0x24009, None, '_free', None),
    (0x24009, 'callq', 0x2400e, 0x24015, None, '_acl_free', None),
    (0x24015, 'callq', 0x2401a, 0x2402b, None, '_acl_free', None),
    (0x2402b, 'callq', 0x24030, 0x2403d, None, '_CFDictionaryAddValue', None),
    (0x2403d, 'callq', 0x24042, 0x24049, None, '_CFRelease', None),
    (0x24049, 'callq', 0x2404e, 0x24055, None, '_CFRelease', None),
    (0x24055, 'callq', 0x2405a, 0x24061, None, '_CFRelease', None),
    (0x24061, 'jne', 0x24067, 0x24077, 0x24980, '', None),
    (0x24077, 'callq', 0x2407c, 0x2407e, None, '__ZL26TransferExtendedAttributesPK13__CFAllocatorPK7__CFURLS4_PP9__CFError ## TransferExtendedAttributes(__CFAllocator const*, __CFURL const*, __CFURL const*, __CFError**)', 'rcx'),
    (0x2407e, 'je', 0x24084, 0x240b9, 0x249e9, '', None),
    (0x240b9, 'callq', 0x240be, 0x240c0, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x240c0, 'je', 0x240c6, 0x240d0, 0x249e9, '', None),
    (0x240d0, 'je', 0x240d6, 0x240d6, 0x249e9, '', None),
    (0x240d6, 'callq', 0x240db, 0x240df, None, '_CFDataGetLength', None),
    (0x240df, 'jne', 0x240e5, 0x240ec, 0x249e9, '', None),
    (0x240ec, 'callq', 0x240f1, 0x24108, None, '_CFDataGetBytePtr', None),
    (0x24108, 'callq', 0x2410d, 0x24118, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x24118, 'je', 0x2411e, 0x24128, 0x249dc, '', None),
    (0x24128, 'je', 0x2412e, 0x2412e, 0x249dc, '', None),
    (0x2412e, 'callq', 0x24133, 0x24137, None, '_CFDataGetLength', None),
    (0x24137, 'jne', 0x2413d, 0x24149, 0x249dc, '', None),
    (0x24149, 'callq', 0x2414e, 0x24158, None, '_CFDataCreateMutableCopy', None),
    (0x24158, 'callq', 0x2415d, 0x24160, None, '_CFRelease', None),
    (0x24160, 'je', 0x24166, 0x24169, 0x249dc, '', None),
    (0x24169, 'callq', 0x2416e, 0x2417b, None, '_CFDataGetMutableBytePtr', None),
    (0x2417b, 'je', 0x2417d, 0x24185, 0x2419a, '', None),
    (0x24185, 'jne', 0x24187, 0x2419a, 0x2419a, '', None),
    (0x2419a, 'je', 0x2419c, 0x241a3, 0x241be, '', None),
    (0x241a3, 'jne', 0x241a5, 0x241cd, 0x241be, '', None),
    (0x241be, 'jne', 0x241c0, 0x241cd, 0x241d5, '', None),
    (0x241cd, 'callq', 0x241d2, 0x241d5, None, '_CFDictionaryAddValue', None),
    (0x241d5, 'callq', 0x241da, 0x241e1, None, '_CFRelease', None),
    (0x241e1, 'callq', 0x241e6, 0x24202, None, '_CFRelease', None),
    (0x24202, 'callq', 0x24207, 0x2421a, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x2421a, 'jne', 0x2421c, 0x24226, 0x2424f, '', None),
    (0x24226, 'callq', 0x2422b, 0x24232, None, '_CFDictionaryAddValue', None),
    (0x24232, 'callq', 0x24237, 0x2424f, None, '_CFRelease', None),
    (0x2424f, 'callq', 0x24254, 0x24256, None, '_CFURLSetResourcePropertiesForKeys', 'rdx'),
    (0x24256, 'je', 0x2425c, 0x2426d, 0x246df, '', None),
    (0x2426d, 'je', 0x2426f, 0x2427b, 0x24295, '', None),
    (0x2427b, 'callq', 0x24280, 0x24295, None, '_CFURLSetResourcePropertyForKey', None),
    (0x24295, 'je', 0x24297, 0x2429a, 0x242ff, '', None),
    (0x2429a, 'je', 0x2429c, 0x242a1, 0x242ff, '', None),
    (0x242a1, 'callq', 0x242a6, 0x242a8, None, '_CFURLResourceIsReachable', None),
    (0x242a8, 'je', 0x242aa, 0x242bb, 0x242ff, '', None),
    (0x242bb, 'callq', 0x242c0, 0x242cb, None, '__ZL12_URLIsLockedPK7__CFURLPhPP9__CFError ## _URLIsLocked(__CFURL const*, unsigned char*, __CFError**)', 'rdx'),
    (0x242cb, 'je', 0x242d1, 0x242d8, 0x246da, '', None),
    (0x242d8, 'jne', 0x242de, 0x242eb, 0x24b1c, '', None),
    (0x242eb, 'callq', 0x242f0, 0x242f2, None, '__ZL18_RemoveObjectAtURLPK13__CFAllocatorPK7__CFURLPP9__CFError ## _RemoveObjectAtURL(__CFAllocator const*, __CFURL const*, __CFError**)', 'rdx'),
    (0x242f2, 'je', 0x242f8, 0x242ff, 0x246da, '', None),
    (0x242ff, 'je', 0x24305, 0x24308, 0x2444b, '', None),
    (0x24308, 'je', 0x2430a, 0x24311, 0x24386, '', None),
    (0x24311, 'jne', 0x24313, 0x2431a, 0x2434e, '', None),
    (0x2431a, 'jne', 0x2431c, 0x24323, 0x2434e, '', None),
    (0x24323, 'je', 0x24325, 0x24335, 0x2434e, '', None),
    (0x24335, 'callq', 0x2433a, 0x2433c, None, '__ZL12_HardLinkURLPK13__CFAllocatorPK7__CFURLS4_PP9__CFError ## _HardLinkURL(__CFAllocator const*, __CFURL const*, __CFURL const*, __CFError**)', 'rcx'),
    (0x2433c, 'jne', 0x2433e, 0x2434e, 0x24362, '', None),
    (0x2434e, 'callq', 0x24353, 0x24355, None, '__ZL10_RenameURLPK13__CFAllocatorPK7__CFURLS4_PP9__CFError ## _RenameURL(__CFAllocator const*, __CFURL const*, __CFURL const*, __CFError**)', 'rcx'),
    (0x24355, 'je', 0x2435b, 0x24362, 0x246da, '', None),
    (0x24362, 'callq', 0x24367, 0x2436a, None, '_CFRelease', None),
    (0x2436a, 'callq', 0x2436f, 0x24386, None, '_CFRetain', None),
    (0x24386, 'callq', 0x2438b, 0x2438d, None, '__ZL10_RenameURLPK13__CFAllocatorPK7__CFURLS4_PP9__CFError ## _RenameURL(__CFAllocator const*, __CFURL const*, __CFURL const*, __CFError**)', 'rcx'),
    (0x2438d, 'je', 0x24393, 0x2439b, 0x246da, '', None),
    (0x2439b, 'je', 0x2439d, 0x243bd, 0x24409, '', None),
    (0x243bd, 'callq', 0x243c2, 0x243d5, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x243d5, 'jne', 0x243d7, 0x243de, 0x24409, '', None),
    (0x243de, 'callq', 0x243e3, 0x243e5, None, '_CFEqual', None),
    (0x243e5, 'jne', 0x243e7, 0x243f1, 0x243fd, '', None),
    (0x243f1, 'callq', 0x243f6, 0x243fd, None, '__ZL26TransferDocumentIdentifierPK7__CFURLS1_ ## TransferDocumentIdentifier(__CFURL const*, __CFURL const*)', None),
    (0x243fd, 'callq', 0x24402, 0x24409, None, '_CFRelease', None),
    (0x24409, 'callq', 0x2440e, 0x24415, None, '_CFRelease', None),
    (0x24415, 'callq', 0x2441a, 0x24428, None, '_CFRetain', None),
    (0x24428, 'je', 0x2442e, 0x2469b, 0x24545, '', None),
    (0x2444b, 'callq', 0x24450, 0x24457, None, '_CFURLGetFileSystemRepresentation', None),
    (0x24457, 'je', 0x2445d, 0x24478, 0x24589, '', None),
    (0x24478, 'callq', 0x2447d, 0x24482, None, '_CFURLGetFileSystemRepresentation', None),
    (0x24482, 'je', 0x24488, 0x2449b, 0x24589, '', None),
    (0x2449b, 'callq', 0x244a0, 0x244a2, None, '_renamex_np', None),
    (0x244a2, 'je', 0x244a4, 0x244a4, 0x244bd, '', None),
    (0x244a4, 'callq', 0x244a9, 0x244b0, None, '___error', None),
    (0x244b0, 'jne', 0x244b6, 0x244bd, 0x24589, '', None),
    (0x244bd, 'callq', 0x244c2, 0x244c9, None, '_CFRelease', None),
    (0x244c9, 'callq', 0x244ce, 0x244dc, None, '_CFRetain', None),
    (0x244dc, 'callq', 0x244e1, 0x244e4, None, '_CFRelease', None),
    (0x244e4, 'callq', 0x244e9, 0x244f7, None, '_CFRetain', None),
    (0x244f7, 'je', 0x244fd, 0x2450d, 0x24666, '', None),
    (0x2450d, 'callq', 0x24512, 0x24518, None, '__ZL10_RenameURLPK13__CFAllocatorPK7__CFURLS4_PP9__CFError ## _RenameURL(__CFAllocator const*, __CFURL const*, __CFURL const*, __CFError**)', 'rcx'),
    (0x24518, 'je', 0x2451e, 0x24525, 0x246da, '', None),
    (0x24525, 'callq', 0x2452a, 0x2452d, None, '_CFRelease', None),
    (0x2452d, 'callq', 0x24532, 0x2469b, None, '_CFRetain', None),
    (0x24545, 'je', 0x24547, 0x24554, 0x245c5, '', None),
    (0x24554, 'callq', 0x24559, 0x2455b, None, '__ZL18_RemoveObjectAtURLPK13__CFAllocatorPK7__CFURLPP9__CFError ## _RemoveObjectAtURL(__CFAllocator const*, __CFURL const*, __CFError**)', 'rdx'),
    (0x2455b, 'jne', 0x24561, 0x246da, 0x2467e, '', None),
    (0x24589, 'callq', 0x2458e, 0x246da, None, '__FSURLCreateStandardError', None),
    (0x245c5, 'je', 0x245cb, 0x245e1, 0x2469b, '', None),
    (0x245e1, 'callq', 0x245e6, 0x245f9, None, '_CFURLCopyResourcePropertyForKey', 'rcx'),
    (0x245f9, 'jne', 0x245ff, 0x24606, 0x2469b, '', None),
    (0x24606, 'callq', 0x2460b, 0x24611, None, '_CFEqual', None),
    (0x24611, 'jne', 0x24613, 0x24620, 0x24652, '', None),
    (0x24620, 'callq', 0x24625, 0x24627, None, '__ZL18_RemoveObjectAtURLPK13__CFAllocatorPK7__CFURLPP9__CFError ## _RemoveObjectAtURL(__CFAllocator const*, __CFURL const*, __CFError**)', 'rdx'),
    (0x24627, 'je', 0x2462d, 0x24634, 0x24b9b, '', None),
    (0x24634, 'callq', 0x24639, 0x24652, None, '_CFRelease', None),
    (0x24652, 'callq', 0x24657, 0x2469b, None, '_CFRelease', None),
    (0x24666, 'callq', 0x2466b, 0x24671, None, '__ZL18_RemoveObjectAtURLPK13__CFAllocatorPK7__CFURLPP9__CFError ## _RemoveObjectAtURL(__CFAllocator const*, __CFURL const*, __CFError**)', 'rdx'),
    (0x24671, 'je', 0x24677, 0x2467e, 0x24b9b, '', None),
    (0x2467e, 'callq', 0x24683, 0x2469b, None, '_CFRelease', None),
    (0x2469b, 'je', 0x2469d, 0x246a4, 0x246da, '', None),
    (0x246a4, 'callq', 0x246a9, 0x246da, None, '_CFRetain', None),
    (0x246da, 'je', 0x246dc, 0x246df, 0x246ee, '', None),
    (0x246df, 'callq', 0x246e4, 0x246ee, None, '_CFRelease', None),
    (0x246ee, 'je', 0x246f0, 0x246f0, 0x246f8, '', None),
    (0x246f0, 'callq', 0x246f5, 0x246f8, None, '_CFRelease', None),
    (0x246f8, 'jne', 0x246fa, 0x246fd, 0x24710, '', None),
    (0x246fd, 'je', 0x246ff, 0x24702, 0x24710, '', None),
    (0x24702, 'callq', 0x24707, 0x24710, None, '_CFRelease', None),
    (0x24710, 'callq', 0x24715, 0x2471c, None, '_CFRelease', None),
    (0x2471c, 'callq', 0x24721, 0x234ab, None, '_CFRelease', None),
    (0x24737, 'callq', 0x2473c, 0x234c4, None, '__URLReplaceObject.cold.1', None),
    (0x2474b, 'callq', 0x24750, 0x234c4, None, '__URLReplaceObject.cold.1', None),
    (0x24792, 'callq', 0x24797, 0x234ab, None, '_CFErrorCreate', None),
    (0x247b4, 'callq', 0x247b9, 0x234ab, None, '_CFErrorCreate', None),
    (0x2482d, 'callq', 0x24832, 0x234ab, None, '_CFRetain', None),
    (0x24862, 'callq', 0x24867, 0x2471c, None, '_CFRetain', None),
    (0x2492d, 'callq', 0x24932, 0x246f8, None, '_CFRetain', None),
    (0x24968, 'callq', 0x2496d, 0x24980, None, '_CFRelease', None),
    (0x24980, 'je', 0x24986, 0x246da, 0x24ada, '', None),
    (0x249dc, 'callq', 0x249e1, 0x249e9, None, '_CFRelease', None),
    (0x249e9, 'je', 0x249eb, 0x246da, 0x24a2c, '', None),
    (0x24a2c, 'callq', 0x24a31, 0x246da, None, '_CFRetain', None),
    (0x24a87, 'callq', 0x24a8c, 0x24710, None, '_CFRetain', None),
    (0x24ada, 'callq', 0x24adf, 0x246da, None, '_CFRetain', None),
    (0x24b1c, 'callq', 0x24b21, 0x246da, None, '_CFRetain', None),
    (0x24b42, 'callq', 0x24b47, 0x24b58, None, '___error', None),
    (0x24b58, 'callq', 0x24b5d, 0x24710, None, '_CFRetain', None),
    (0x24b8f, 'callq', 0x24b94, None, None, '___stack_chk_fail', None),
    (0x24b9b, 'callq', 0x24ba0, 0x246da, None, '_CFRetain', None),
 ]


def calltrace_configuration(cfg, controls=CALLTRACE, start=0x2302d, repeat=True):
    """Follow each actual branch with one hardware site, then every call return.

    No stepping or text writes: EFLAGS selects the next pre-enumerated control
    point. One persistent outer return plus one rotating site uses two slots.
    """
    cfg=configure(cfg)
    csi=next(k for k,v in cfg['images'].items() if v.get('sha256') ==
             '291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2')
    previous=cfg['stages']
    stages=cfg['stages']={k:previous[k] for k in ('store_replace','store_return')}
    cfg['max_events']=16384
    role=lambda address: 'trace_%x'%address
    stages['store_replace']['static_add']=['store_return',role(start)]
    conditions={'je':'bool_z', 'jne':'not bool_z', 'jle':'bool_z or bool_s != bool_o'}
    conditions={key:value.replace('bool_z','(int_flags & 64 != 0)').replace(
        'bool_s','(int_flags & 128 != 0)').replace('bool_o','(int_flags & 2048 != 0)')
        for key,value in conditions.items()}
    for address,opcode,after,following,taken,callee,error_register in controls:
        name=role(address)
        spec=stages[name]=dict(image=csi,vm=address,selected_only=True,capture={})
        if opcode.startswith('call'):
            spec.update(remember=True,static_add=[name+'_return'])
            spec['capture']=dict(callee=repr(callee),arguments='[rdi,rsi,rdx,rcx,r8,r9]',
                first_path='path_text(rdi) or path_text(safe_word(rdi+24)) or path_text(rsi)',
                first_object='safe_opaque(rdi,64)',second_object='safe_opaque(rsi,64)',
                error_out=error_register or '0',error_before='safe_opaque(safe_word('+ (error_register or '0')+'),128)',
                local_error='safe_opaque(safe_word(rbp-0x860),128)', errno='tsd_errno()')
            stages[name+'_return']=dict(image=csi,vm=after,selected_only=True,
                capture=dict(result=SIGNED,result32='rax & 0xffffffff',result_bool='rax & 255',
                    errno='tsd_errno()',request="saved['"+name+"']",
                    error='safe_opaque(safe_word(saved['+repr(name)+']["error_out"]),128)',
                    local_error='safe_opaque(safe_word(rbp-0x860),128)',
                    output='safe_opaque(saved['+repr(name)+']["arguments"][2],128)'),
                static_add=[role(following)] if following is not None else [])
        elif opcode.startswith('ret'):
            spec['capture']=dict(result=SIGNED)
        else:
            spec['capture']=dict(flags='int_flags')
            spec['next_stage']=repr(role(taken))+' if '+conditions[opcode]+' else '+repr(role(following))
    stages['store_return']['remove']=[name for name in stages if name!='store_return']
    stages['store_return']['finish']=not repeat
    if repeat: stages['store_return']['static_add']=['store_replace']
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
    prefix = Path(sys.argv[2]) if len(sys.argv)>2 else None
    if len(sys.argv)>3 and sys.argv[3] == 'setattrlist':
        def selected_configuration(process, role='lsd'):
            maps = Path('/proc', str(process['pid']), 'maps').read_text()
            cfg = setter_configuration(mapped_configuration(process, maps))
            cfg['images']['kernel']['sha256'] = '822e78a5a9a359fdc9f9651b2cd268d36ddf24cb4de8c631faed47cd21eb1813'
            return cfg
        controller.configuration=selected_configuration
    else:
        controller.configuration=configuration
    controller.render=render
    from tools import observe_bootstrap_container_result as lifetime
    from tools.measure_containermanager_fate import GROUP_PREFIX
    census = controller.c.census
    controller.c.census = lambda: owned_processes(census(), prefix or GROUP_PREFIX)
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
