"""Original lsd access credentials, store persistence and retained installd seeding.

Only this renderer extends the shared qualified signal/detach engine. All helper
reads are bounded; no inferior calls, credentials changes or software sites.
"""
from tools import measure_bootstrap_springboard_mapdb as ui
from tools.measure_bootstrap_applications_scan import ICL
from tools.observe_bootstrap_store_replace import STORE
from tools.measure_bootstrap_log_stream import render as base_render

KERNEL = dict(image='/libsystem_kernel.dylib',
    sha256='9a1c51161cf92a0ff1a6aa5639c49862d3c4f8b81a3ce897a359ac6169595c5a', text_vm=0, fat_offset=0)
CSI = dict(image='/System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal',
    sha256='291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2', text_vm=0, fat_offset=16384)
HOST = dict(image='/libxsim_kernel.dylib',
    sha256='5118199fc3428ad61c04ca31dc173ba6b6c22c66ab24000f60d50c85c49c5bf5', text_vm=0, fat_offset=0)
SIM = dict(image='/libxsim_kernel.dylib',
    sha256='c7d2c1d5e2090931a1fac9aa394aee6e631a2c4ec839f4d0394734dcf0fb1040', text_vm=0, fat_offset=0)


def configuration(process, role='lsd'):
    if role != 'lsd':
        raise ValueError('only original lsd is observed')
    # Both alternatives are declared for dynamic target authentication. The shared
    # discovery path does not require these optional images to be mapped up front.
    cfg = dict(ui.CS, pid=process['pid'], start_ticks=process['start'],
        images=dict(cs=ui.CS, icl=ICL, store=STORE, kernel=KERNEL, csi=CSI, xpc=ui.XPC),
        access_backends=[dict(HOST, entry=0x7470), dict(SIM, entry=0x74c0)],
        bsd_dispatch_vm=0x5002c, access_slot_vm=0x9a900,
        initial=['store_write'], stages={}, max_events=4096,
        profile_seconds=5400, observer_seconds=5400, sample_interval=10)
    s = cfg['stages']
    for prefix in ('', 'seed_'):
        def stage(name, image, vm, capture=None, **options):
            name = prefix+name
            s[name] = dict(image=image, vm=vm, remember=True,
                capture=dict(context='scope_context(r)', **(capture or {})), **options)
        def ref(name): return prefix+name
        def saved(name): return "saved['"+ref(name)+"']"
        def match(name, kind='frame'): return "scope_match("+saved(name)+",r,'"+kind+"')"
        writes = ['store_replace', 'store_return', 'access', 'access_public', 'bsd_entry', 'bsd_return',
                  'credential_tid', 'credential_groups', 'atomic_swap', 'swap_return', 'tail_entry', 'tail_return']
        stage('store_write', 'store', 0x1836a, dict(store='rdi', destination_url='rsi',
            resources='rdx', options='rcx & 0xffffffff', error_out='r8', error_before='opaque(r8,8)', caller='word(rsp)'),
            select_thread=True, accept="seeded_store_match(r)" if prefix else 'True',
            remove=['database_setter'] if prefix else [],
            next_address='word(rsp)', add=[ref('write_return')], static_add=[ref('store_replace')])
        stage('store_replace', 'store', 0x18b8c, dict(selector='string(rsi)', original_url='rdx',
            temporary_url='rcx', options='r9', chain='return_chain(rbp)'),
            accept=match('store_write', 'nested'), remove=[ref('write_return')],
            static_add=[ref('store_return'), ref('access')])
        stage('access', 'csi', 0x23195, dict(request='store_read.access_request(memory,rdi,rsi,rdx,rcx)',
            backend='resolve_access_backend()', errno_before='tsd_errno()'),
            accept=match('store_replace', 'nested'), next_address="access_backend['target']+0x32f",
            add=[ref('credential_tid')], static_add=[ref('access_public'), ref('bsd_entry')])
        stage('bsd_entry', 'kernel', 0x5002c, dict(number='rax', arguments='[rdi,rsi,rdx,rcx]',
            request='store_read.access_request(memory,rdi,rsi,rdx,rcx)'),
            accept=match('access', 'nested')+" and rax==284 and [rdi,rsi,rdx,rcx]==["+saved('access')+"['registers']['rdi'],"+saved('access')+"['registers']['rsi'],"+saved('access')+"['registers']['rdx'],"+saved('access')+"['registers']['rcx']]",
            static_add=[ref('bsd_return')])
        stage('bsd_return', 'kernel', 0x50062, dict(raw_result='store_read.signed(rax)',
            results="store_read.results(memory,"+saved('access')+"['request']['results_address'],"+saved('access')+"['request']['count'])",
            request=saved('bsd_entry')), accept=match('bsd_entry', 'stack'))
        stage('credential_tid', 'kernel', 0, dict(result='store_read.signed(rax)',
            ids="{'uid':store_read.uint32(memory,rbp-0x58),'gid':store_read.uint32(memory,rbp-0x4c)} if store_read.signed(rax)==0 else None",
            errno='tsd_errno()'), accept=match('bsd_entry', 'nested'),
            next_address="access_backend['target']+0x391", add=[ref('credential_groups')],
            dynamic_if='store_read.signed(rax) in (0,-3)')
        # The dynamic group address uses add rather than static_add; a nonviable
        # typed gettid result never reads uninitialized IDs/groups.
        stage('credential_groups', 'kernel', 0, dict(credentials='store_read.credential_result(memory,rbp,rax)',
            expanded_path='store_read.cstring(memory,rbp-0x12a8)', errno='tsd_errno()',
            authorization="access_authorization(r,'"+prefix+"')"),
            accept=match('credential_tid', 'frame'))
        access_ok = "store_read.signed(rax,32)==0 and store_read.results(memory,"+saved('access')+"['request']['results_address'],"+saved('access')+"['request']['count'])['values'][0]==0"
        stage('access_public', 'csi', 0x2319a, dict(result='store_read.signed(rax,32)',
            results="store_read.results(memory,"+saved('access')+"['request']['results_address'],"+saved('access')+"['request']['count'])",
            errno='tsd_errno() if store_read.signed(rax,32)!=0 else None', request=saved('access')),
            accept=match('access'), remove=[ref('bsd_entry'), ref('bsd_return'), ref('credential_tid'), ref('credential_groups')],
            next_stage="'"+ref('atomic_swap')+"' if "+access_ok+" else None",
            static_add=[ref('tail_entry')], static_if=access_ok)
        stage('tail_entry', 'kernel', 0x5002c, dict(number='rax', arguments='[rdi,rsi,rdx,rcx,r8,r9]',
            path='string(rdi) if rax in (5,10,12,15,16,33,34,128,188,190,220,221,234,236,238,240,242) else None',
            at_path='string(rsi) if rax in (463,464,469,470,488) else None',
            attribute_name='string(rsi) if rax in (234,235,236,237,238,239) else None',
            caller='word(rsp)'), accept=match('store_replace', 'nested')+" and tail_budget('"+prefix+"')",
            static_add=[ref('tail_return')])
        stage('tail_return', 'kernel', 0x50062, dict(raw_result='store_read.signed(rax)', request=saved('tail_entry')),
            accept=match('tail_entry', 'stack'), next_stage="'"+ref('tail_entry')+"' if tail_counts.get('"+prefix+"',0)<32 else None")
        stage('atomic_swap', 'csi', 0x2449b, dict(from_path='store_read.cstring(memory,rdi)',
            to_path='store_read.cstring(memory,rsi)', flags='rdx & 0xffffffff',
            files="swap_files(r,'"+prefix+"')"), accept=match('access', 'frame'),
            static_add=[ref('swap_return')])
        stage('swap_return', 'csi', 0x244a0, dict(result='store_read.signed(rax,32)',
            errno='tsd_errno() if store_read.signed(rax,32)!=0 else None', request=saved('atomic_swap'),
            destination="destination_receipt('"+prefix+"')"), accept=match('atomic_swap'))
        stage('store_return', 'store', 0x18b92, dict(success='rax & 255', error_slot='opaque(rbp-0xa8,8)',
            error_object='word(rbp-0xa8)', error='opaque(word(rbp-0xa8),128)'),
            accept=match('store_replace'), remove=[ref(n) for n in writes if n != 'store_return'],
            next_address=saved('store_write')+"['caller']", add=[ref('write_return')])
        stage('write_return', 'store', 0, dict(success='rax & 255', request=saved('store_write'),
            error="error_receipt("+saved('store_write')+"['error_out'])", destination="destination_receipt('"+prefix+"')"),
            accept=match('store_write', 'return'), remove=[ref(n) for n in writes],
            static_add=['seed_check'] if prefix else ['installd_lookup', 'request_send', 'seeding_complete'])
    s['installd_lookup'] = dict(image='xpc', vm=0x3862, remember=True,
        accept='string(rdi)=="com.apple.mobile.installd"',
        capture=dict(context='scope_context(r)', name='string(rdi)', caller='word(rsp)'),
        next_address='word(rsp)', add=['installd_lookup_return'])
    s['installd_lookup_return'] = dict(vm=0, remember=True,
        accept="scope_match(saved['installd_lookup'],r,'return')",
        capture=dict(code='store_read.signed(rax,32)', request="saved['installd_lookup']"))
    s['request_send'] = dict(image='icl', vm=0x3d07a, remember=True,
        capture=dict(context='scope_context(r)', proxy='rdi', selector='string(rsi)', options='rdx',
            options_bytes='opaque(rdx,16)', target_uid='store_read.uint32(memory,rdx+8)',
            completion='rcx', completion_invoke='word(rcx+16)'),
        next_address='word(rcx+16)', add=['container_reply'])
    s['container_reply'] = dict(image='icl', vm=0, remember=True,
        accept="word(rdi+16)==saved['request_send']['completion_invoke']",
        capture=dict(context='scope_context(r)', block='rdi', error='rsi', error_bytes='opaque(rsi,128)',
            request="saved['request_send']"))
    s['seeding_complete'] = dict(vm=0xb7f66, remember=True,
        capture=dict(context='scope_context(r)', builder='rdi', complete='rdx & 255'),
        remove=['installd_lookup','installd_lookup_return','request_send','container_reply'],
        static_add=['database_setter','seed_store_write'])
    s['database_setter'] = dict(vm=0xb7fae, remember=True,
        accept="scope_match(saved['seeding_complete'],r,'nested') and rbp==saved['seeding_complete']['registers']['rsp']-8",
        capture=dict(context='scope_context(r)', database='rdi', complete='rsi & 255',
            store='word(rdi+0x28)', header_table='store_read.uint32(memory,rdi+0x30)'))
    s['seed_check'] = dict(vm=0x1c1802, remember=True,
        accept="rdi==saved['database_setter']['database']",
        capture=dict(context='getter_context(r)', database='rdi', caller='word(rsp)'),
        next_address='word(rsp)', add=['seed_check_return'], static_add=['header_source','header_copy'])
    s['header_source'] = dict(vm=0x1c1983, remember=True,
        accept="scope_match(saved['seed_check'],r,'nested') and r14==saved['seed_check']['database']",
        capture=dict(context='scope_context(r)', source='rax', size='store_read.uint32(memory,rbp-0x34)',
            bytes='opaque(rax,192) if rax and store_read.uint32(memory,rbp-0x34)==192 else None'))
    s['header_copy'] = dict(vm=0x1c1830, remember=True,
        accept="scope_match(saved['seed_check'],r,'nested') and rbp==saved['seed_check']['registers']['rsp']-8",
        capture=dict(context='scope_context(r)', header='opaque(rbp-0xd0,192)', flags='store_read.exact(memory,rbp-0xa8,1)[0]'))
    s['seed_check_return'] = dict(vm=0, remember=True,
        accept="scope_match(saved['seed_check'],r,'return')",
        capture=dict(context='scope_context(r)', complete='rax & 255', request="saved['seed_check']",
            source="saved.get('header_source')", copied="saved.get('header_copy')", header='getter_header(rax)'),
        remove=['header_source','header_copy'], static_add=['seed_check'])
    return cfg


HELPERS = r'''
from tools import bootstrap_store_receipt as store_read
scope_sequence=0
access_backend={}
tail_counts={}
outside_writes=0
def getter_context(r):
    saved.pop('header_source',None);saved.pop('header_copy',None)
    return scope_context(r)
def seeded_store_match(r):
    global outside_writes
    if 'database_setter' in saved and r['rdi']==saved['database_setter']['store']: return True
    if outside_writes<16:
        emit('outside_seeded_store',context=scope_context(r),store=r['rdi'],reason='no matching builder database/store association')
        outside_writes+=1
    return False
def scope_context(r):
    global scope_sequence
    birth=thread_birth()
    if 'start_ticks' not in birth: raise ValueError('thread start unavailable')
    scope_sequence+=1
    return dict(pid=pid,start=start,birth=birth,scope_id=scope_sequence,
                entry_rsp=r['rsp'],entry_rbp=r['rbp'],pc=r['rip'],
                image_pins={k:v['sha256'] for k,v in CONFIG.get('images',{}).items()},
                monotonic_ns=time.monotonic_ns())
def scope_match(request,r,kind='frame'):
    context=request['context']
    if context['birth']!=thread_birth(): return False
    old=request['registers']
    if kind=='return': return r['rsp']==old['rsp']+8 and r['rip']==request['caller'] and r['rbp']==old['rbp']
    if kind=='stack': return r['rsp']==old['rsp'] and r['rbp']==old['rbp']
    if kind=='nested': return old['rsp']-(16<<20)<=r['rsp']<=old['rsp'] and r['rbp']<=old['rbp']
    return r['rbp']==old['rbp'] and r['rsp']==old['rsp']
def image_site(image,vm):
    maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
    candidates=[l.split(maxsplit=5) for l in maps.splitlines() if 'r-x' in l and l.endswith(image['image'])]
    errors=[]
    for row in candidates:
        base=int(row[0].split('-')[0],16)-(image['text_vm']+int(row[2],16)-image['fat_offset'])
        try:
            proof=checked_image_site(pid,maps,image['image'],base+vm,image['sha256'],memory)
            state['validations'].append(dict(proof,role='access-backend-resolution'))
            return base+vm
        except (OSError,ValueError) as error: errors.append(str(error))
    raise ValueError('no authenticated image site: '+repr(errors))
def resolve_access_backend():
    global access_backend
    kernel=CONFIG['images']['kernel']
    dispatch_vm=CONFIG['bsd_dispatch_vm']
    slot=image_site(kernel,dispatch_vm)-dispatch_vm+CONFIG['access_slot_vm']
    target=word(slot)
    errors=[]
    for image in CONFIG.get('access_backends',[]):
        try:
            expected=image_site(image,image['entry'])
            if target!=expected: raise ValueError('resolved slot284 target differs from pinned entry')
            # Dynamic add() must authenticate the actual adapter as well.
            CONFIG['images']['resolved_access']=dict(image)
            access_backend=dict(slot=slot,target=target,sha256=image['sha256'],image=image['image'])
            return dict(access_backend)
        except (OSError,ValueError) as error: errors.append(str(error))
    raise ValueError('unknown access_extended backend: '+repr(errors))
def error_receipt(address):
    value=word(address) if address else 0
    return dict(slot=opaque(address,8),object=value,bytes=opaque(value,128))
def tail_budget(prefix):
    n=tail_counts.get(prefix,0)
    if n>=32: return False
    tail_counts[prefix]=n+1
    return True
def data_receipt(path,retain=None):
    settings=CONFIG.get('store_files',{})
    return store_read.server_file_receipt(path,settings,retain)
def access_authorization(r,prefix):
    request=saved[prefix+'access']
    context=scope_context(r)
    try:
        if not scope_match(saved[prefix+'credential_tid'],r,'frame'): raise ValueError('group return scope changed')
        birth=context['birth']
        caller=dict(pid=pid,start=start,tid=birth['ptid'][1],thread_start=birth['start_ticks'])
        witness=store_read.authorization_witness(request['request'],store_read.cstring(memory,r['rbp']-0x12a8),
            store_read.credential_result(memory,r['rbp'],r['rax']),CONFIG.get('store_files',{}),caller)
        if birth!=thread_birth():
            witness.update(state='unknown',decision=dict(verdict='unknown',reason='calling thread changed during witness'))
        return dict(witness,context=context,request_context=request['context'],backend=dict(access_backend),
                    finished_monotonic_ns=time.monotonic_ns())
    except (KeyError,OSError,ValueError,IndexError) as error:
        return dict(state='unknown',metadata_only=True,context=context,error=repr(error),
                    decision=dict(verdict='unknown',reason='unavailable scoped authorization witness'))
def swap_files(r,prefix):
    settings=CONFIG.get('store_files',{})
    directory=settings.get('retained_directory')
    retain=str(pathlib.Path(directory)/('%s%d-temporary.data'%(prefix,scope_sequence))) if directory else None
    try:
        paths=store_read.store_paths(saved[prefix+'access']['request'],saved[prefix+'credential_groups']['expanded_path'],
            store_read.cstring(memory,r['rdi']),store_read.cstring(memory,r['rsi']),settings['roots'])
        return dict(paths,temporary=data_receipt(paths['temporary_path'],retain),
                    destination=data_receipt(paths['destination_path']))
    except (KeyError,OSError,ValueError) as error:
        return dict(temporary=dict(available=False,error=repr(error)),destination=dict(available=False,error=repr(error)))
def destination_receipt(prefix):
    swap=saved.get(prefix+'atomic_swap')
    if not swap: return dict(available=False,error='swap pathname unobserved')
    path=swap.get('files',{}).get('destination_path')
    if not path: return dict(available=False,error='destination expansion unproved')
    return data_receipt(path)
def getter_header(value):
    source=saved.get('header_source');copy=saved.get('header_copy')
    if not source or not copy: return dict(passes=False,state='unobserved source or copy')
    return store_read.header_evidence(source['source'],source['size'],
        (source.get('bytes') or {}).get('bytes'),copy['header']['bytes'],value)
'''


def render(config, source_root=None):
    script = base_render(config, source_root)
    script = script.replace('def evaluate(expression, registers):', HELPERS+'\ndef evaluate(expression, registers):')
    script = script.replace('word=word, string=string,',
        'memory=memory, store_read=store_read, scope_context=scope_context, getter_context=getter_context, scope_match=scope_match, seeded_store_match=seeded_store_match, '
        'resolve_access_backend=resolve_access_backend, access_backend=access_backend, '
        'error_receipt=error_receipt, tail_budget=tail_budget, tail_counts=tail_counts, '
        'access_authorization=access_authorization, swap_files=swap_files, destination_receipt=destination_receipt, getter_header=getter_header, word=word, string=string,')
    # A typed gettid failure retires its watch without arming uninitialized groups.
    needle = "            pending_change=(self.role,spec,dynamic,next_stage)"
    assert needle in script
    script = script.replace(needle, "            if spec.get('dynamic_if') and not evaluate(spec['dynamic_if'],r): spec=dict(spec,add=[])\n"+needle)
    script = script.replace(needle, "            if spec.get('static_if') and not evaluate(spec['static_if'],r): spec=dict(spec,static_add=[])\n"+needle)
    return script
