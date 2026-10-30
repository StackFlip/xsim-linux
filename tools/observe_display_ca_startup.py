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
    script=script.replace('def evaluate(expression, registers):',TRANSFORMER_HELPERS+'\ndef evaluate(expression, registers):')
    return script.replace('word=word, string=string,','ca_values=ca_values, ca_xmm=ca_xmm, ca_flags=ca_flags, word=word, string=string,')
