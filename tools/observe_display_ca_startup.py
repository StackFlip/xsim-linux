"""Observe original backboardd CA startup using the existing qualified observer.

Only the owning container operator runs this command. It records original
registers and returned check-in rights without inferior calls or memory writes.
The generic capture named ca-server-lookup has the same three-argument ABI as
bootstrap_check_in; server_lookup in its output therefore means check-in here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.observe_logger_reader import render_script
from tools.observe_original_startup_fault import SCAN, QUARTZCORE, DISPLAY_IMAGES
from tools.run_simulator_bootstrap import Recorder

ORIGINAL_SHA256 = 'f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'
PROGRAM = 'usr/libexec/backboardd'


def site(vm, *captures):
    return [['image', QUARTZCORE, vm, 0, 16384], list(captures)]


# Checked original x86_64 disassembly in display-carenderserver-contract-v1
# and display-cadisplay-main-v1. Return sites precede the caller's next test.
# display-ca-startup-site-correction-20261024-r1 authenticates the selector:
# _detectSimDisplays call 0x268273 returns to testb %al,%al at 0x268279.
# The former 0x2682ac site is a shared join after the empty _detectDisplays.
SITES = {
    'shared_server_init_entry': site(0x268177),
    'render_thread_start_return': site(0x2681f7),
    'detect_sim_displays_entry': site(0x25c1d0),
    'sfb_connection_create_return': site(0x25c215),
    'sfb_connection_connect_return': site(0x25c239),
    'sfb_copy_displays_return': site(0x25c252),
    'sfb_display_count_return': site(0x25c266),
    'sim_display_info_return': site(0x25c385),
    'detect_sim_displays_return': site(0x268279),
    'register_name_entry': site(0x1671d0),
    'ca_checkin_entry': site(0x16721d, 'ca-server-lookup-entry'),
    'ca_checkin_result': site(0x167222, 'ca-server-lookup-result'),
    'ca_checkin_invalid_bootstrap': site(0x167297),
    'ca_move_member_return': site(0x1672e9),
    'register_name_return': site(0x2684a1),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--container', choices=('xsim-bootstrap', 'xsim-display'), default='xsim-bootstrap')
    parser.add_argument('--bound-seconds', type=int, default=390)
    args = parser.parse_args()
    assert 1 <= args.bound_seconds <= 600
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT / '.cache/evidence' and not evidence.exists()
    storage = ROOT / '.cache/large' / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage.resolve(), target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    report = dict(runtime_apple_files_modified=False, original_sha256=ORIGINAL_SHA256,
                  provider_snapshot_sha256=hashlib.sha256((args.provider_snapshot / 'snapshot.json').read_bytes()).hexdigest(),
                  container=args.container, sites=SITES, simulator_acceptance=False,
                  capture_abi='server_lookup records bootstrap_check_in arguments and results')
    try:
        target = None
        while time.monotonic() - started < 180:
            found = recorder.run('find-original-backboardd', [
                'docker', 'exec', '--user', 'root', args.container, 'python3', '-c', SCAN,
                PROGRAM, json.dumps([QUARTZCORE])])
            assert found['exit_code'] == 0, 'container scan failed'
            rows = json.loads(found['stdout'])
            if rows:
                target = rows[0]
                break
            time.sleep(.25)
        assert target, 'No untraced original backboardd within 180 seconds'
        report['target'] = target
        identity = dict(original_path=target['original_path'], original_sha256=ORIGINAL_SHA256,
                        text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
                        map_suffix='/RuntimeRoot/' + PROGRAM,
                        image_sha256={QUARTZCORE: DISPLAY_IMAGES[QUARTZCORE]})
        script = evidence / 'observe.gdb'
        render_script(script, SITES, {}, identity)
        report['rendered_observer_sha256'] = hashlib.sha256(script.read_bytes()).hexdigest()
        source = Path(__file__).with_name('bootstrap_logger_observer.gdb.in')
        report['observer_source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
        guard = ("python import pathlib; p=pathlib.Path('/proc/%d'); s=(p/'stat').read_text(); "
                 "assert s[s.rindex(')')+2:].split()[19] == %r" % (target['pid'], target['starttime']))
        result = recorder.run('original-backboardd-ca-startup-observer', [
            'docker', 'exec', '--user', 'root', args.container, 'timeout', '--signal=INT',
            '--kill-after=15', str(args.bound_seconds), 'gdb', '-q', '-nx', '-batch',
            '-iex', 'set non-stop off', '-p', str(target['pid']), '-ex', guard,
            '-x', str(script.resolve())], timeout=args.bound_seconds + 45)
        report['observer_exit_code'] = result['exit_code']
        marker = 'XSIM_LOGGER_RESULT '
        records = [json.loads(line.removeprefix(marker)) for line in result['stdout'].splitlines()
                   if line.startswith(marker)]
        report['observation'] = records[-1] if records else dict(outcome='incomplete', reason='missing-result')
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report.get('observation', {}).get('outcome') in ('fault-observed', 'stall-observed') else 1


if __name__ == '__main__':
    sys.exit(main())

# R26 uses the existing four-slot registration engine and lifecycle watcher;
# the legacy backboardd CA command above remains available unchanged.
def transformer_config():
    from tools.observe_original_startup_fault import SPRINGBOARD_FRAMEWORK, FRONTBOARD_SERVICES
    def image(path):
        return dict(image=path,sha256=DISPLAY_IMAGES[path],text_vm=0,fat_offset=16384)
    c=image(FRONTBOARD_SERVICES);c.update(images=dict(sb=image(SPRINGBOARD_FRAMEWORK)),
        initial=['producer_entry'],max_events=32,ca_transformer=True,stages={})
    s=c['stages']
    def stage(name,vm,capture,following=(),sb=False,**kw):
        s[name]=dict(vm=vm,capture=dict(birth='thread_birth()',**capture),
                     static_add=list(following),**kw)
        if sb:s[name]['image']='sb'
    stage('producer_entry',0x2fb36,dict(configuration='rdi',display='rdx',original='rcx',
        assert_invalid='r8 & 255',caller='word(rsp)'),['modes_request'],remember=True,select_thread=True)
    stage('modes_request',0x2fd57,dict(receiver='rdi',selector='string(rsi)'),['modes_result'])
    stage('modes_result',0x2fd62,dict(array='rax',object='opaque(rax,128)'),['modes_batch'],remember=True)
    stage('modes_batch',0x2fda4,dict(count='rax',state='opaque(rbp-0x200,64)'),['selected_mode'])
    stage('selected_mode',0x30095,dict(display='r14',mode='word(rbp-0xb8)',
        mode_object='opaque(word(rbp-0xb8),128)',original_mode='r15'),['scale_request'],remember=True)
    stage('scale_request',0x300ff,dict(receiver='rdi',selector='string(rsi)'),['scale_result'])
    stage('scale_result',0x30105,dict(scale='ca_xmm(0)'),['native_bounds_request','scale_test'],remember=True)
    stage('native_bounds_request',0x30133,dict(receiver='rsi',selector='string(rdx)',buffer='rdi'),['native_bounds'],remember=True)
    stage('native_bounds',0x30138,dict(bounds='ca_values(rbp-0x1a0,4)'),[])
    stage('scale_test',0x30160,dict(is_zero='rax & 255',scale='ca_values(rbp-0x100,1)'),['logical_bounds'],remember=True,remove=['native_bounds_request','native_bounds'])
    stage('logical_bounds',0x301dd,dict(native='ca_values(rbp-0x1a0,4)',logical='ca_values(rbp-0x180,4)'),['configuration_init'],remember=True)
    stage('configuration_init',0x303d9,dict(receiver='rdi',selector='string(rsi)',
        stack='opaque(rsp,160)',native='ca_values(rbp-0x1a0,4)',logical='ca_values(rbp-0x180,4)'),['configuration_created'],remember=True)
    stage('configuration_created',0x303e3,dict(configuration='rax',object='opaque(rax,192)'),['published'],remember=True)
    stage('published',0x3044f,dict(configuration='r12',display='word(r12+0xb0)',
        original='word(r12+0xb8)',object='opaque(r12,192)'),['transformer_entry'],remember=True)
    stage('transformer_entry',0xa93c4b,dict(configuration='rdx',object='opaque(rdx,192)',
        producer_match='rdx == saved["published"]["configuration"]',caller='word(rsp)'),
        ['bounds_request'],sb=True,remember=True)
    stage('bounds_request',0xa93c7c,dict(receiver='rsi',selector='string(rdx)',buffer='rdi'),['bounds_result'],sb=True)
    stage('bounds_result',0xa93c81,dict(configuration='rbx',bounds='ca_values(rbp-0x58,4)'),['bounds_predicate'],sb=True,remember=True)
    stage('bounds_predicate',0xa93cdd,dict(configuration='rbx',maximum='ca_xmm(0)',
        width='ca_xmm(2)',epsilon='ca_xmm(3)',height='ca_values(rbp-0x30,1)'),
        ['width_upper','assertion_branch'],sb=True,remember=True)
    branches=[('width_upper',0xa93ce6),('width_lower',0xa93cec),('height_upper',0xa93cf2),('height_lower',0xa93cf8)]
    for i,(name,vm) in enumerate(branches):
        stage(name,vm,dict(flags='ca_flags()',configuration='rbx'),
              [branches[i+1][0]] if i<3 else [],sb=True)
    stage('assertion_branch',0xa93d43,dict(configuration='rbx',bounds='ca_values(rbp-0x58,4)',
        stored_bounds='ca_values(rbx+0x28,4)',width='ca_values(rbp-0x28,1)',
        height='ca_values(rbp-0x30,1)',epsilon='ca_values(rbp-0x38,1)',flags='ca_flags()'),
        sb=True,once=False,finish=True,remove=[n for n,_ in branches])
    for name,spec in s.items():
        if name!='producer_entry':spec['selected_only']=True
    return c


TRANSFORMER_HELPERS = r'''
def ca_values(address,count):
    if count not in (1,4): raise ValueError('CA scalar read extent refused')
    raw=memory(address,count*8)
    return dict(address=address,bytes=raw.hex(),values=[v.hex() for v in struct.unpack('<'+'d'*count,raw)])
def ca_xmm(index):
    if index not in (0,2,3): raise ValueError('CA XMM index refused')
    raw=struct.pack('<Q',int(gdb.parse_and_eval('$xmm%d.v2_int64[0]'%index)) & ((1<<64)-1))
    return dict(bytes=raw.hex(),values=[struct.unpack('<d',raw)[0].hex()])
def ca_flags(): return int(gdb.parse_and_eval('$eflags'))
'''


def extend_transformer_renderer(script):
    script=script.replace('def evaluate(expression, registers):',STORAGE_HELPERS+CPP_HELPERS+TRANSFORMER_HELPERS+'\ndef evaluate(expression, registers):')
    script=script.replace('word=word, string=string,','ca_values=ca_values, ca_xmm=ca_xmm, ca_flags=ca_flags, ca_reg=ca_reg, ca_object=ca_object, ca_cpp=ca_cpp, ca_getter_storage=ca_getter_storage, word=word, string=string,')
    script=script.replace("            if spec.get('select_thread'): selected_thread=tid", "            if spec.get('ca_filter') and not evaluate(spec['ca_filter'],r): return False\n            if spec.get('select_thread'): selected_thread=tid")
    return script.replace('def ca_values(address,count):',METADATA_HELPERS+'\ndef ca_values(address,count):')


# Reuse bootstrap_exception_observer's original-libobjc class_ro read path.
# This runtime's objc_debug_class_getNameRaw (0x194d2) verifies the layout;
# objc_msgSend 0xdc5 / stret 0x14c5 load the ordinary receiver's ISA directly.
METADATA_HELPERS = r'''
def ca_reg(name):
    if name not in ('r10','r11'): raise ValueError('CA register refused')
    return int(gdb.parse_and_eval('$'+name))
def ca_object(address):
    result=dict(address=address,object=opaque(address,256),classes=[])
    if not address: return result
    try:
        cls=word(address)
        for depth in range(8):
            if not cls: break
            bits=word(cls+0x20); mask=0xf007ffffffffff8
            ro=bits & mask
            if bits>>63:
                ro=word(ro+8)
                if ro&1: ro=word(ro&~1)
            item=dict(address=cls,ro=ro,bits=bits,name=string(word(ro+0x18)),ivars=[])
            result['classes'].append(item)
            ivars=word(ro+0x30)
            if ivars:
                extent,count=struct.unpack('<II',memory(ivars,8))
                if not 8<=extent<=64 or count>128: raise ValueError('CA ivar table bound refused')
                for i in range(count):
                    entry=ivars+8+i*extent
                    offset=struct.unpack('<I',memory(word(entry),4))[0]
                    size=struct.unpack('<I',memory(entry+28,4))[0]
                    item['ivars'].append(dict(name=string(word(entry+8)),type=string(word(entry+16)),offset=offset,size=size,
                        value=opaque(address+offset,min(size,64)) if offset<4096 and size<=4096 else dict(refused='ivar extent')))
            cls=word(cls+8)
    except (gdb.error,ValueError) as error: result['unavailable']=str(error)
    return result
'''


def metadata_config():
    """Join the two executed getter bindings, with four slots and caller scope."""
    c=transformer_config();s=c['stages']
    c['images']['objc']=dict(image='/RuntimeRoot/usr/lib/libobjc.A.dylib',sha256='c1c0662cdb94b7570aa4cc61d5b71941869cde3945374c28fed62d44f4134a7c',text_vm=0,fat_offset=16384)
    c['images']['ca']=dict(image=QUARTZCORE,sha256=DISPLAY_IMAGES[QUARTZCORE],text_vm=0,fat_offset=16384)
    s['producer_entry']['capture'].update(display_metadata='ca_object(rdx)',original_metadata='ca_object(rcx)')
    for request,prefix,receiver,selector,tail_vms,following in [
        ('modes_request','modes','rdi','rsi',(0xde3,0xdfc,0xe1d,0x1899),'modes_result'),
        ('native_bounds_request','native','rsi','rdx',(0x14e6,0x1502,0x1526,0x192b),'native_bounds')]:
        q=s[request];q['remember']=True
        q['capture'].update(selector_address=selector,caller_return='rip+'+('3' if prefix=='modes' else '5'))
        tails=[prefix+'_dispatch_'+str(i) for i in range(4)]
        q['static_add']=tails
        if prefix=='native':q['remove']=['scale_test']
        for name,vm in zip(tails,tail_vms):
            s[name]=dict(vm=vm,image='objc',selected_only=True,
                ca_filter=receiver+' == saved["producer_entry"]["display"] and '+selector+' == saved["'+request+'"]["selector_address"] and word(rsp) == saved["'+request+'"]["caller_return"]',
                capture=dict(receiver=receiver,selector='string('+selector+')',caller='word(rsp)',imp='ca_reg("r11")',dispatch_class='ca_reg("r10")',metadata='ca_object('+receiver+')',code='opaque(ca_reg("r11"),64)'),
                next_address='ca_reg("r11")',add=[prefix+'_implementation'],remove=tails)
        s[prefix+'_implementation']=dict(selected_only=True,capture=dict(receiver=receiver,selector='string('+selector+')',caller='word(rsp)',metadata='ca_object('+receiver+')',code='opaque(rip,96)'),static_add=[following]+(['scale_test'] if prefix=='native' else []))
    return c

# R27 follows the measured CADisplay::_impl binding into original C++ storage.
CPP_HELPERS = r'''
def ca_cpp(address):
    if not address: return dict(address=0)
    return dict(address=address,bytes=memory(address,0x2a8).hex(),
        update_flag=memory(address+0x2a1,1)[0],mode_vector=list(struct.unpack('<3Q',memory(address+0x98,24))),
        bounds=memory(address+0x108,16).hex(),bounds_i32=list(struct.unpack('<4i',memory(address+0x108,16))),
        modes=memory(address+0x98,24).hex(),flags=memory(address+0x2a0,2).hex(),
        display_id=struct.unpack('<I',memory(address+0x68,4))[0],source=word(address+0x70))
'''


def producer_config():
    c=metadata_config();s=c['stages']
    c['initial']=['cpp_constructor','cpp_update','immutable_copy','producer_entry']
    keep=['producer_entry','modes_request','modes_result','modes_batch','native_bounds_request','native_bounds',
          'transformer_entry','bounds_request','bounds_result','bounds_predicate','width_upper','width_lower',
          'height_upper','height_lower','assertion_branch']
    keep += [p+'_'+r for p in ('modes','native') for r in ['implementation']+['dispatch_'+str(i) for i in range(4)]]
    c['stages']={n:s[n] for n in keep};s=c['stages']
    # A late attach may enter FrontBoard after construction/copy already ran.
    # Retire those entry roles before arming four dispatch tails.
    s['producer_entry']['remove']=['cpp_constructor','cpp_update','immutable_copy']
    s['modes_batch']['static_add']=['native_bounds_request']
    s['native_implementation']['static_add']=['native_bounds']
    s['native_bounds'].update(static_add=['transformer_entry'],remember=True)
    s['transformer_entry']['capture']['producer_match']='rdx == saved["producer_entry"]["configuration"]'
    s['producer_entry']['capture'].update(immutable_cpp='ca_cpp(word(rdx+8))',original_cpp='ca_cpp(word(rcx+8))',
        copy_join='"copy_publish" in saved and word(rdx+8) == saved["copy_publish"]["cpp"]',
        source_join='"immutable_copy" in saved and rcx == saved["immutable_copy"]["object"]',
        returned_join='"copy_return" in saved and rdx == saved["copy_return"]["object"]')
    for p,reg in [('modes','rdi'),('native','rsi')]:
        s[p+'_implementation']['capture']['cpp']='ca_cpp(word('+reg+'+8))'
    def ca(name,vm,capture,following=(),**kw):
        s[name]=dict(image='ca',vm=vm,capture=dict(birth='thread_birth()',**capture),static_add=list(following),**kw)
    ca('cpp_constructor',0x19da8,dict(cpp='rdi',name='opaque(rsi,64)',identifier='opaque(rdx,64)',display_id='rcx & 0xffffffff',caller='word(rsp)'),
       remember=True,select_thread=True,remove=['cpp_update','immutable_copy','producer_entry'],next_address='word(rsp)',add=['cpp_constructed'])
    s['cpp_constructed']=dict(selected_only=True,capture=dict(cpp='ca_cpp(saved["cpp_constructor"]["cpp"])'),static_add=['cpp_update','immutable_copy','producer_entry'],remember=True)
    ca('cpp_update',0x11bfc,dict(cpp='rdi',before='ca_cpp(rdi)',caller='word(rsp)'),['update_port'],remember=True,select_thread=True,
       remove=['cpp_constructor','immutable_copy','producer_entry'],next_address='word(rsp)',add=['updated'])
    ca('update_port',0x11c6a,dict(server='rax & 0xffffffff',cpp='r12',display_id='r14 & 0xffffffff',source='word(r12+0x70)'),['callback_request','metadata_rpc_request'],selected_only=True,remember=True)
    ca('callback_request',0x11cef,dict(source='rdi',function='word(rdi+0x10)',code='opaque(word(rdi+0x10),64)',output='rsi',before='opaque(rsi,0x360)'),['callback_result'],selected_only=True,remember=True,remove=['metadata_rpc_request'])
    ca('callback_result',0x11cf2,dict(boolean='rax & 255',output='opaque(saved["callback_request"]["output"],0x360)'),selected_only=True)
    ca('metadata_rpc_request',0x11f0c,dict(message='rdi',options='rsi',send_size='rdx',receive_size='rcx',receive_port='r8',wire='opaque(rdi,0x364)'),['metadata_rpc_result'],selected_only=True,remember=True,remove=['callback_request'])
    ca('metadata_rpc_result',0x11f11,dict(result='rax & 0xffffffff',wire='opaque(saved["metadata_rpc_request"]["message"],0x364)'),selected_only=True)
    s['updated']=dict(selected_only=True,capture=dict(cpp='ca_cpp(saved["cpp_update"]["cpp"])'),static_add=['immutable_copy','producer_entry'],
        remove=['update_port','callback_request','callback_result','metadata_rpc_request','metadata_rpc_result'],remember=True)
    ca('immutable_copy',0xe729,dict(object='rdi',metadata='ca_object(rdi)',cpp='ca_cpp(word(rdi+8))',caller='word(rsp)'),['copy_source'],
       remember=True,select_thread=True,remove=['cpp_constructor','cpp_update','producer_entry'],next_address='word(rsp)',add=['copy_return'])
    ca('copy_source',0xe85f,dict(source='ca_cpp(r15)',destination='ca_cpp(r14)',source_join='r15 == saved["immutable_copy"]["cpp"]["address"]'),['copy_written'],selected_only=True,remember=True)
    ca('copy_written',0xe86f,dict(source='ca_cpp(r15)',destination='ca_cpp(r14)'),['copy_publish'],selected_only=True)
    ca('copy_publish',0xebe3,dict(cpp='rdx',value='ca_cpp(rdx)'),selected_only=True,remember=True)
    s['copy_return']=dict(selected_only=True,remember=True,capture=dict(object='rax',metadata='ca_object(rax)',cpp='ca_cpp(word(rax+8))'),static_add=['producer_entry'])
    return c

# R28 begins at the current getter, rather than waiting for earlier constructors.
STORAGE_HELPERS = r'''
def ca_getter_storage(receiver):
    metadata=ca_object(receiver)
    fields=[ivar for cls in metadata.get('classes',[]) if cls['name']=='CADisplay'
            for ivar in cls['ivars'] if ivar['name']=='_impl']
    if len(fields)!=1 or fields[0]['offset']!=8 or fields[0]['size']!=8 or fields[0]['type']!='^v':
        raise ValueError('CADisplay _impl field layout refused')
    pointer=word(receiver+fields[0]['offset'])
    return dict(receiver=receiver,ivar=fields[0],cpp=ca_cpp(pointer))
'''


def storage_config():
    """Follow one live display's getter branch, storage read and consumer."""
    c=metadata_config();s=c['stages']
    keep=['producer_entry','modes_request','modes_result','modes_batch','native_bounds_request','native_bounds',
          'published','transformer_entry','bounds_result']
    keep += [p+'_'+r for p in ('modes','native') for r in ['implementation']+['dispatch_'+str(i) for i in range(4)]]
    c['stages']={n:s[n] for n in keep};s=c['stages']
    s['producer_entry']['capture']['storage']='ca_getter_storage(rdx)'
    frame='rbp+8 == saved["producer_entry"]["registers"]["rsp"]'
    s['modes_request']['ca_filter']='rdi == saved["producer_entry"]["display"] and '+frame
    s['native_bounds_request']['ca_filter']='rsi == saved["producer_entry"]["display"] and '+frame
    s['modes_batch']['static_add']=['native_bounds_request']
    s['native_bounds_request']['capture'].update(mode='word(rbp-0xb8)',saved_scale='ca_values(rbp-0x100,1)')
    s['native_bounds']['static_add']=['published']
    s['transformer_entry'].update(static_add=['bounds_result'],ca_filter='rdx == saved["published"]["configuration"]')
    s['bounds_result'].update(static_add=[],finish=True,once=False,
        ca_filter='rbx == saved["published"]["configuration"] and word(rbp+8) == saved["transformer_entry"]["caller"]')
    s['bounds_result']['capture'].update(object='opaque(rbx,192)',display='word(rbx+0xb0)',
        display_match='word(rbx+0xb0) == saved["producer_entry"]["display"]')
    def ca(name,vm,capture,following=(),**kw):
        s[name]=dict(image='ca',vm=vm,selected_only=True,capture=dict(birth='thread_birth()',**capture),static_add=list(following),**kw)
    for p,receiver,cpp,branch,call,returned,joined,following in [
        ('modes','rbx','rsi',0xf6f8,0xf6fd,0xf702,0xf706,'modes_copy_request'),
        ('native','rsi','r14',0xfbf5,0xfbfd,0xfc02,0xfc06,'native_storage_load')]:
        request='modes_request' if p=='modes' else 'native_bounds_request'
        result='modes_result' if p=='modes' else 'native_bounds'
        caller='word(rbp+8) == saved["'+request+'"]["caller_return"]'
        scoped=receiver+' == saved["producer_entry"]["display"] and '+caller
        entry_receiver='rdi' if p=='modes' else 'rsi'
        s[p+'_implementation']['capture']['storage']='ca_getter_storage('+entry_receiver+')'
        s[p+'_implementation']['static_add']=[p+'_update_branch',result]
        ca(p+'_update_branch',branch,dict(receiver=receiver,cpp=cpp,storage='ca_cpp('+cpp+')',
            field='word('+receiver+'+8)',flags='ca_flags()',caller='word(rbp+8)'),
            [p+'_update_call',p+'_update_join'],ca_filter=scoped,remember=True)
        # At a taken update, retain only this call's return and concrete query sites.
        call_receiver='rbx' if p=='modes' else 'r15'
        ca(p+'_update_call',call,dict(receiver=call_receiver,cpp='rdi',before='ca_cpp(rdi)',
            field='word('+call_receiver+'+8)',caller='word(rbp+8)',return_address='rip+5'),
            [p+'_update_port',p+'_update_return'],remember=True,ca_filter=call_receiver+' == saved["producer_entry"]["display"] and '+caller,
            remove=[p+'_update_join',result])
        ca(p+'_update_port',0x11c6a,dict(cpp='r12',server='rax & 0xffffffff',display_id='r14 & 0xffffffff',source='word(r12+0x70)',caller='word(rbp+8)'),
            [p+'_callback_request',p+'_rpc_request',p+'_update_unlock'],remember=True,
            ca_filter='r12 == saved["'+p+'_update_call"]["cpp"] and word(rbp+8) == saved["'+p+'_update_call"]["return_address"]')
        ca(p+'_callback_request',0x11cef,dict(source='rdi',function='word(rdi+0x10)',code='opaque(word(rdi+0x10),64)',output='rsi',before='opaque(rsi,0x360)'),
            [p+'_callback_result'],remember=True,remove=[p+'_rpc_request',p+'_update_unlock'])
        ca(p+'_callback_result',0x11cf2,dict(boolean='rax & 255',output='opaque(saved["'+p+'_callback_request"]["output"],0x360)'))
        ca(p+'_rpc_request',0x11f0c,dict(message='rdi',options='rsi',send_size='rdx',receive_size='rcx',receive_port='r8',wire='opaque(rdi,0x364)'),
            [p+'_rpc_result'],remember=True,remove=[p+'_callback_request',p+'_update_unlock'])
        ca(p+'_rpc_result',0x11f11,dict(result='rax & 0xffffffff',wire='opaque(saved["'+p+'_rpc_request"]["message"],0x364)'))
        # Shared epilogue: this site alone says nothing about the server port.
        ca(p+'_update_unlock',0x13c13,dict(cpp='r12',storage='ca_cpp(r12)',server='saved["'+p+'_update_port"]["server"]'),
            remove=[p+'_callback_request',p+'_rpc_request'])
        ca(p+'_update_return',returned,dict(receiver=call_receiver,current='ca_getter_storage('+call_receiver+')',caller='word(rbp+8)'),
            [p+'_update_join',result],remember=True,ca_filter=call_receiver+' == saved["producer_entry"]["display"] and '+caller,
            remove=[p+'_'+n for n in ['update_port','callback_request','callback_result','rpc_request','rpc_result','update_unlock']])
        live_receiver='rbx' if p=='modes' else '(rsi if saved["native_update_branch"]["flags"] & 64 else r15)'
        ca(p+'_update_join',joined,dict(receiver=live_receiver,cpp=cpp,field='word('+live_receiver+'+8)',storage='ca_cpp('+cpp+')',
            branch_flags='saved["'+p+'_update_branch"]["flags"]',caller='word(rbp+8)'),[following],remember=True,
            ca_filter=live_receiver+' == saved["producer_entry"]["display"] and '+caller,remove=[p+'_update_call'])
    mode_scope='rbx == saved["producer_entry"]["display"] and word(rbp+8) == saved["modes_request"]["caller_return"]'
    ca('modes_copy_request',0xf727,dict(receiver='rbx',cpp='rsi',storage='ca_cpp(rsi)',field='word(rbx+8)',output='rdi',source='opaque(rsi+0x98,96)',before='opaque(rdi,96)',caller='word(rbp+8)'),
        ['modes_copy_result'],remember=True,ca_filter=mode_scope)
    ca('modes_copy_result',0xf72c,dict(receiver='rbx',current='ca_getter_storage(rbx)',output='opaque(rbp-0x90,96)',
        buffer_match='rbp-0x90 == saved["modes_copy_request"]["output"]',caller='word(rbp+8)'),ca_filter=mode_scope)
    native_scope='word(rbp+8) == saved["native_bounds_request"]["caller_return"]'
    ca('native_storage_load',0xfc12,dict(cpp='r14',storage='ca_cpp(r14)',rectangle='opaque(r14+0x108,16)',output='rbx',
        pointer_match='r14 == saved["native_update_join"]["cpp"]',caller='word(rbp+8)'),['native_storage_loaded'],remember=True,ca_filter=native_scope)
    ca('native_storage_loaded',0xfc1e,dict(cpp='r14',loaded='opaque(rbp-0x30,16)',rectangle='opaque(r14+0x108,16)',caller='word(rbp+8)'),ca_filter=native_scope)
    return c
