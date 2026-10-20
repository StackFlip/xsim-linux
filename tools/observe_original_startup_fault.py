"""Observe original startup faults and optionally checked narrow call sites."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import Recorder, container_python
from tools.observe_logger_reader import render_script

BASEBOARD = '/RuntimeRoot/System/Library/PrivateFrameworks/BaseBoard.framework/BaseBoard'
SECURITY = '/RuntimeRoot/System/Library/Frameworks/Security.framework/Security'
SPRINGBOARD_UI = '/RuntimeRoot/System/Library/PrivateFrameworks/SpringBoardUI.framework/SpringBoardUI'
SIM_KERNEL = '/RuntimeRoot/usr/lib/system/libsystem_sim_kernel.dylib'
ENTITLEMENT_IMAGES = {
    BASEBOARD: '9e4418b0654caae10395e37a38e937c98fe0183e50673842a96dcecce2d01699',
    SECURITY: '2d25b6ffb0649130c361c5094e0931d282e414df96465e8216399bc38b30fc38',
    SPRINGBOARD_UI: 'f2baae09fbdf6605cf52cd44dd5f20c2fe65690c1467bc1fc2e32f9e37dabdd7',
    SIM_KERNEL: '2bac7f99c83be29142ce410d34ffb168f880891a47feccc844c5386991c7d7fe',
}
ENTITLEMENT_SITES = {
    'self_entitlement_entry': [['image', BASEBOARD, 0x44c7f, 0, 16384]],
    'self_entitlement_result': [['image', BASEBOARD, 0x44ccb, 0, 16384]],
    'security_task_created': [['image', BASEBOARD, 0x6e395, 0, 16384]],
    'security_csops_entry': [['image', SECURITY, 0x14cf00, 0, 16384], ['security-csops-frame']],
    'security_csops_result': [['image', SECURITY, 0x14cf19, 0, 16384], ['security-csops-frame']],
    'ui_entitlement_result': [['image', SPRINGBOARD_UI, 0x14682, 0, 16384]],
    'simulator_entitlement_errno_store': [['image', SIM_KERNEL, 0xedf, 0, 16384], ['remember-errno-rax']],
    'simulator_entitlement_after_free': [['image', SIM_KERNEL, 0xf22, 0, 16384], ['saved-errno']],
    'simulator_entitlement_after_close': [['image', SIM_KERNEL, 0xf2a, 0, 16384], ['saved-errno']],
}
SPRINGBOARD_FRAMEWORK = '/RuntimeRoot/System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard'
FRONTBOARD_SERVICES = '/RuntimeRoot/System/Library/PrivateFrameworks/FrontBoardServices.framework/FrontBoardServices'
QUARTZCORE = '/RuntimeRoot/System/Library/Frameworks/QuartzCore.framework/QuartzCore'
DISPLAY_IMAGES = {
    SPRINGBOARD_FRAMEWORK: '388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a',
    FRONTBOARD_SERVICES: 'a9dbdd983af5cb224b330aa6596f1ad4bf4fc8cc1dcd5446252c59727677fc79',
    QUARTZCORE: '548b9d4ae89c727c43d76d24d3c902fa502545d449984ba66d6534f7eab9561b',
}
DISPLAY_SITES = {
    'ca_server_lookup_entry': [['image', QUARTZCORE, 0x17151a, 0, 16384], ['ca-server-lookup-entry']],
    'ca_server_lookup_user_entry': [['image', QUARTZCORE, 0x1716fa, 0, 16384], ['ca-server-lookup-user-entry']],
    'ca_server_lookup_result': [['image', QUARTZCORE, 0x17151f, 0, 16384], ['ca-server-lookup-result']],
    'ca_query_server_port_return': [['image', QUARTZCORE, 0x193f4, 0, 16384]],
    'ca_query_displays_return': [['image', QUARTZCORE, 0x19409, 0, 16384], ['ca-display-query']],
    'ca_display_plist_parsed': [['image', QUARTZCORE, 0x194d0, 0, 16384]],
    'ca_display_array_count': [['image', QUARTZCORE, 0x194f3, 0, 16384]],
    'fbs_cadisplays_return': [['image', FRONTBOARD_SERVICES, 0x74c17, 0, 16384]],
    'fbs_selected_cadisplay_return': [['image', FRONTBOARD_SERVICES, 0x74c33, 0, 16384]],
    'fbs_rotation_return': [['image', FRONTBOARD_SERVICES, 0x2fca6, 0, 16384]],
    'fbs_empty_mode_return': [['image', FRONTBOARD_SERVICES, 0x3007b, 0, 16384]],
    'fbs_display_frame_return': [['image', FRONTBOARD_SERVICES, 0x300b3, 0, 16384], ['rect-rbp-0x1a0']],
    'fbs_selected_point_scale': [['image', FRONTBOARD_SERVICES, 0x30105, 0, 16384], ['xmm0-double']],
    'fbs_display_bounds_return': [['image', FRONTBOARD_SERVICES, 0x30138, 0, 16384], ['rect-rbp-0x1a0']],
    'fbs_point_scale_zero_test': [['image', FRONTBOARD_SERVICES, 0x30160, 0, 16384], ['fbs-display-frame']],
    'fbs_logical_bounds_computed': [['image', FRONTBOARD_SERVICES, 0x301dd, 0, 16384], ['fbs-display-frame']],
    'sb_configuration_bounds_return': [['image', SPRINGBOARD_FRAMEWORK, 0xa93c81, 0, 16384], ['rect-rbp-0x58', 'sb-display-configuration']],
    'sb_configuration_display_return': [['image', SPRINGBOARD_FRAMEWORK, 0xa93cc8, 0, 16384]],
    'sb_invalid_bounds_branch': [['image', SPRINGBOARD_FRAMEWORK, 0xa93d43, 0, 16384], ['rect-rbp-0x58', 'sb-display-configuration']],
    'sb_assertion_display_bounds': [['image', SPRINGBOARD_FRAMEWORK, 0xc52e67, 0, 16384], ['rect-rbp-0x80']],
    'sb_assertion_current_mode': [['image', SPRINGBOARD_FRAMEWORK, 0xc52ea9, 0, 16384]],
}
LIBSYSTEM_C = '/RuntimeRoot/usr/lib/system/libsystem_c.dylib'
EXIT_IMAGES = {LIBSYSTEM_C: 'a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928'}
EXIT_SITES = {
    name: [['image', LIBSYSTEM_C, vm, 0, 16384], ['exit-caller']]
    for name, vm in (('exit_entry', 0x5ae8c), ('immediate_exit_entry', 0x5a837),
                     ('triple_exit_stub', 0x7cc00), ('double_exit_stub', 0x7cce4))
}
FRONTBOARD = '/RuntimeRoot/System/Library/PrivateFrameworks/FrontBoard.framework/FrontBoard'
PROCESS_IMAGES = {FRONTBOARD: '14faf5aed26f512dfee54de0a4c7b055060bdd75e84a0bd9ef3e05950ce5b99a'}
PROCESS_SITES = {
    name: [['image', FRONTBOARD, vm, 0, 16384], captures]
    for name, vm, captures in (
        ('current_process_send', 0x71107, ['raw-object-rdi', 'selector-rsi']),
        ('current_process_raw_return', 0x7110d, ['raw-object-rax']),
        ('current_process_retained_return', 0x71115, ['raw-object-rax']),
        ('register_source_send', 0x7111e, ['raw-object-rsi']),
        ('register_source_return', 0x71123, ['raw-object-rax']),
        ('pid_send', 0x4ea5, ['raw-object-rdi', 'selector-rsi']),
        ('pid_return', 0x4eab, ['signed-eax']),
    )
}
RBS = '/RuntimeRoot/System/Library/PrivateFrameworks/RunningBoardServices.framework/RunningBoardServices'
PROCESS_IMAGES[RBS] = 'dc488f5c6f09de666210a5fe3d34e9ccc843f79ddbf0ea1fecfa3b6dfe25db5c'
PROCESS_SITES.update({
    name: [['image', RBS, vm, 0, 16384], captures]
    for name, vm, captures in (
        ('rbs_current_process_entry', 0x35a4b, ['raw-object-rdi']),
        ('rbs_shared_connection_return', 0x35a66, ['raw-object-rax']),
        ('rbs_connection_handle_entry', 0x43199, ['rbs-connection']),
        ('rbs_connection_handle_return', 0x35a79, ['raw-object-rax']),
        ('rbs_pid_load', 0x383e9, ['raw-object-rdi']),
        ('rbs_pid_return', 0x383ec, ['signed-eax']),
    )
})
PRODUCER_SITES = dict(PROCESS_SITES)
PRODUCER_SITES.update({
    name: [['image', RBS, vm, 0, 16384], captures]
    for name, vm, captures in (
        ('rbs_handle_dispatch_call', 0x4321e, ['rbs-block-rsi']),
        ('rbs_handle_dispatch_return', 0x43223, ['rbs-byref-rbx']),
        ('rbs_handle_block_entry', 0x1b0b1, ['rbs-block-rdi']),
        ('rbs_handle_existing_test', 0x1b0f1, ['rbs-block-rbx']),
        ('rbs_handle_state_test', 0x1b100, ['rbs-block-rbx']),
        ('rbs_handle_fallback_entry', 0x1b10e, ['rbs-block-rbx']),
        ('rbs_handle_getpid_return', 0x1b162, ['signed-eax', 'rbs-block-rbx']),
        ('rbs_identity_call', 0x1b174, ['signed-ecx', 'raw-object-rdx', 'selector-rsi', 'rbs-block-rbx']),
        ('rbs_identity_return', 0x1b177, ['raw-object-rax', 'rbs-block-rbx']),
        ('rbs_handle_init_call', 0x1b19b, ['raw-object-rdi', 'raw-object-rdx', 'selector-rsi', 'rbs-block-rbx']),
        ('rbs_handle_init_return', 0x1b19e, ['raw-object-rax', 'rbs-block-rbx']),
        ('rbs_handle_fallback_stored', 0x1b1ae, ['rbs-block-rbx']),
        ('rbs_handle_existing_return', 0x1b1cd, ['rbs-block-rbx']),
    )
})
LIBXPC = '/RuntimeRoot/usr/lib/system/libxpc.dylib'
CONNECTION_IMAGES = dict(PROCESS_IMAGES)
CONNECTION_IMAGES[LIBXPC] = 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'
CONNECTION_SITES = dict(PRODUCER_SITES)
CONNECTION_SITES.update({
    name: [['image', RBS, vm, 0, 16384], captures]
    for name, vm, captures in (
        ('rbs_sandbox_access_return', 0x435d9, ['signed-eax', 'rbs-connection-rbx']),
        ('rbs_create_xpc_call', 0x436a2, ['str-rdi', 'rbs-connection-rbx']),
        ('rbs_create_xpc_return', 0x436a7, ['rbs-connection-rbx']),
        ('rbs_xpc_event_type_return', 0x20eda, ['rbs-xpc-event-type']),
        ('rbs_xpc_event_other_error', 0x20fc3, ['rbs-xpc-event']),
        ('rbs_disconnect_entry', 0x44ac0, ['rbs-connection', 'frame-chain']),
        ('rbs_disconnect_state_store', 0x44b1b, ['rbs-connection-rbx']),
        ('rbs_disconnect_state_stored', 0x44b26, ['rbs-connection-rbx']),
        ('rbs_handshake_invoke', 0x21599, []),
        ('rbs_handshake_response', 0x2159e, ['rbs-handshake-result']),
        ('rbs_initializer_pid_store', 0x494d7, ['raw-object-r12', 'raw-object-rbx']),
        ('rbs_initializer_pid_stored', 0x494dd, ['raw-object-r12', 'raw-object-rbx']),
    )
})
SANDBOX = '/RuntimeRoot/usr/lib/system/libsystem_sandbox.dylib'
HOST_KERNEL = '/usr/lib/system/libsystem_kernel.dylib'
SANDBOX_IMAGES = {
    RBS: PROCESS_IMAGES[RBS],
    SANDBOX: 'b9728e96f1bc11c806b589deb924568187514b94045b3813aa6ff7a6e1328dee',
    HOST_KERNEL: 'cbd06593691bb456a2cd76296fdd8e78c266d98ba1af42f879a60d8878287a8c',
}
SANDBOX_SITES = {
    name: [['image', image, vm, 0, fat], captures]
    for name, image, vm, fat, captures in (
        ('rbs_sandbox_check_call', RBS, 0x971e, 16384, ['sandbox-check-entry']),
        ('rbs_sandbox_check_return', RBS, 0x9723, 16384, ['signed-eax', 'darwin-errno']),
        ('rbs_sandbox_access_return', RBS, 0x435d9, 16384, ['signed-eax', 'rbs-connection-rbx']),
        ('rbs_disconnect_entry', RBS, 0x44ac0, 16384, ['rbs-connection', 'return-caller']),
        ('rbs_disconnect_state_store', RBS, 0x44b1b, 16384, ['rbs-connection-rbx']),
        ('rbs_disconnect_state_stored', RBS, 0x44b26, 16384, ['rbs-connection-rbx']),
        ('sandbox_check_entry', SANDBOX, 0xcfb, 16384, ['sandbox-check-entry', 'return-caller']),
        ('sandbox_backend_call', SANDBOX, 0x1057, 16384, ['sandbox-backend-entry', 'darwin-errno']),
        ('sandbox_backend_return', SANDBOX, 0x105c, 16384, ['signed-eax', 'darwin-errno']),
        ('provider_sandbox_entry', HOST_KERNEL, 0x438ec, 0, ['sandbox-backend-entry', 'return-caller']),
        ('provider_sandbox_raw_return', HOST_KERNEL, 0x438f6, 0, ['darwin-errno']),
    )
}

TARGETS = {
    'backboardd': ('usr/libexec/backboardd',
                   'f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'),
    'launchd': ('sbin/launchd_sim', '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'),
    'springboard': ('System/Library/CoreServices/SpringBoard.app/SpringBoard',
                    'e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb'),
    'datamigrator': ('System/Library/PrivateFrameworks/DataMigration.framework/XPCServices/com.apple.datamigrator.xpc/com.apple.datamigrator',
                     'c3778c56d75c962106e23381a960d062bfc4cf6da7461516dac11b84927229f8'),
    'migrationpluginwrapper': ('System/Library/PrivateFrameworks/DataMigration.framework/XPCServices/com.apple.migrationpluginwrapper.xpc/com.apple.migrationpluginwrapper',
                               'ba800ceed8816f64741d60ea0e7609c9cd21a8ed82c55ed6b63cd7c541b0d92a'),
}
SCAN = r'''
import json,pathlib,sys
suffix='/RuntimeRoot/'+sys.argv[1];required=json.loads(sys.argv[2]);out=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  maps=(p/'maps').read_text()
  matching=[l.split(maxsplit=5)[5] for l in maps.splitlines() if l.endswith(suffix)]
  if not matching:continue
  if any(not any(l.endswith(name) and 'r-xp' in l for l in maps.splitlines()) for name in required):continue
  if not any(l.endswith('/usr/lib/system/libsystem_kernel.dylib') and 'r-xp' in l for l in maps.splitlines()):continue
  s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split();status=(p/'status').read_text()
  if next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))!='0':continue
  out.append(dict(pid=int(p.name),starttime=f[19],state=f[0],maps=maps,status=status,original_path=matching[0]))
 except OSError:pass
print(json.dumps(out))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--target', choices=TARGETS, required=True)
    parser.add_argument('--bound-seconds', type=int, default=360)
    traces = parser.add_mutually_exclusive_group()
    traces.add_argument('--trace-entitlements', action='store_true',
                        help='Record the checked SpringBoardUI/BaseBoard/Security call sites')
    traces.add_argument('--trace-display-configuration', action='store_true',
                        help='Record original CGRect, selected mode and pointScale before the display assertion')
    traces.add_argument('--trace-exit', action='store_true',
                        help='Record original libc exit status and caller without changing the result')
    traces.add_argument('--trace-loader-exit', action='store_true',
                        help='Record the accepted Darling loader exit/halt caller and message')
    traces.add_argument('--trace-current-process', action='store_true',
                        help='Capture original FrontBoard currentProcess and pid registers without inferior calls')
    traces.add_argument('--trace-handle-producer', action='store_true',
                        help='Correlate original connection, dispatch block, identity and handle construction')
    traces.add_argument('--trace-process-connection', action='store_true',
                        help='Correlate original XPC connection errors, disconnect and fallback handle initialization')
    traces.add_argument('--trace-sandbox-check', action='store_true',
                        help='Observe original RunningBoard sandbox arguments, mapped backend result and errno')
    parser.add_argument('--preserve-traps', action='store_true',
                        help='Capture SIGTRAP and preserve its actual delivery and disposition')
    args = parser.parse_args()
    assert 1 <= args.bound_seconds <= (2400 if args.trace_handle_producer or args.trace_process_connection else 600)
    traced = args.trace_entitlements or args.trace_display_configuration or args.trace_exit or args.trace_loader_exit or args.trace_current_process or args.trace_handle_producer or args.trace_process_connection or args.trace_sandbox_check
    assert not traced or args.target == 'springboard'
    images = ENTITLEMENT_IMAGES if args.trace_entitlements else DISPLAY_IMAGES if args.trace_display_configuration else EXIT_IMAGES if args.trace_exit else {}
    sites = ENTITLEMENT_SITES if args.trace_entitlements else DISPLAY_SITES if args.trace_display_configuration else EXIT_SITES if args.trace_exit else {}
    if args.trace_current_process:
        images, sites = PROCESS_IMAGES, PROCESS_SITES
    if args.trace_handle_producer:
        images, sites = PROCESS_IMAGES, PRODUCER_SITES
    if args.trace_process_connection:
        images, sites = CONNECTION_IMAGES, CONNECTION_SITES
    if args.trace_sandbox_check:
        images, sites = SANDBOX_IMAGES, SANDBOX_SITES
    if args.trace_loader_exit:
        from xsim.macho import MachO
        loader = (args.provider_snapshot / 'dyld').read_bytes()
        symbols = MachO(loader).symbols
        checked = {'_exit': 0x54240, '__exit': 0xe3e3c, '_native_exit': 0xea5b0,
                   '_sys_exit': 0xfeba0, '__ZN4dyld4haltEPKc': 0x7e60,
                   '__ZL11dyldAPIhaltPKcS0_': 0x24420}
        assert all(symbols.get(name) == vm for name, vm in checked.items()), 'loader symbols changed'
        images = {'/usr/lib/dyld': hashlib.sha256(loader).hexdigest()}
        sites = {name: [['image', '/usr/lib/dyld', vm, 0, 0],
                        ['str-rdi'] if 'halt' in name else ['exit-caller']]
                 for name, vm in checked.items()}
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT / '.cache/evidence' and not evidence.exists()
    storage = BASE / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage, target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    program, image_hash = TARGETS[args.target]
    report = dict(runtime_apple_files_modified=False, breakpoints_used=traced,
                  preserves_sigtrap=args.preserve_traps,
                  target_name=args.target, original_sha256=image_hash,
                  provider_snapshot_sha256=hashlib.sha256((args.provider_snapshot / 'snapshot.json').read_bytes()).hexdigest())
    try:
        target = None
        while time.monotonic() - started < 180:
            required = list(images)
            rows = container_python(recorder, 'find-original-' + args.target, SCAN, program, json.dumps(required))
            if rows:
                target = rows[0]
                break
            time.sleep(.25)
        assert target, 'No untraced original %s within 180 seconds' % args.target
        report['target'] = target
        script = evidence / 'observe.gdb'
        if traced:
            source = Path(__file__).with_name('bootstrap_logger_observer.gdb.in')
            identity = dict(original_path=target['original_path'], original_sha256=image_hash,
                            text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
                            map_suffix='/RuntimeRoot/' + program, image_sha256=images)
            identity['preserve_sigtrap'] = args.preserve_traps
            if args.trace_current_process or args.trace_handle_producer or args.trace_process_connection:
                identity['selected_thread_only'] = True
                identity['detach_after_site'] = 'pid_return'
                identity['image_sha256'] = {}
                identity['checked_mapped_images'] = {name: dict(sha256=digest) for name, digest in images.items()}
            if args.trace_process_connection:
                identity['xpc_error_constants'] = dict(image=LIBXPC,
                    sha256=CONNECTION_IMAGES[LIBXPC], text_vm=0, fat_offset=16384,
                    anchor_vm=0x5689, symbols=dict(type_error=0x4b500,
                        connection_invalid=0x46680, connection_interrupted=0x46628))
            if args.trace_sandbox_check:
                identity['selected_thread_only'] = True
                identity['image_sha256'] = {}
                identity['checked_mapped_images'] = {name: dict(sha256=digest) for name, digest in images.items()}
                identity['checked_mapped_images'][HOST_KERNEL]['aliases'] = [
                    '/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib']
                identity['sandbox_scope'] = dict(
                    begin_site='rbs_sandbox_check_call', end_site='rbs_sandbox_check_return',
                    guarded_sites=['sandbox_check_entry', 'sandbox_backend_call',
                                   'sandbox_backend_return', 'provider_sandbox_entry',
                                   'provider_sandbox_raw_return'])
            if args.trace_loader_exit:
                # The Darwin mount namespace path is not necessarily reachable
                # through /proc/PID/root. Validate the mapped inode directly.
                identity['image_sha256'] = {}
                identity['checked_mapped_images'] = {'/usr/lib/dyld': dict(
                    sha256=images['/usr/lib/dyld'],
                    aliases=['/usr/libexec/darling/usr/lib/dyld'])}
            render_script(script, sites, {}, identity)
        else:
            source = Path(__file__).with_name('bootstrap_startup_trap_observer.gdb' if args.preserve_traps else 'bootstrap_backboardd_observer.gdb.in')
            script.write_bytes(source.read_bytes())
        report['observer_source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
        guard = ("python import pathlib,hashlib; p=pathlib.Path('/proc/%d'); "
                 "s=(p/'stat').read_text(); assert s[s.rindex(')')+2:].split()[19] == %r; "
                 "assert %r in (p/'maps').read_text(); "
                 "assert hashlib.sha256(pathlib.Path(%r).read_bytes()).hexdigest() == %r" %
                 (target['pid'], target['starttime'], target['original_path'], target['original_path'], image_hash))
        result = recorder.run('original-' + args.target + '-signal-observer', [
            'docker', 'exec', '--user', 'root', '--env', 'XSIM_OBSERVER_SIGNALS_ONLY=1',
            '--env', 'XSIM_OBSERVER_SYSCALL_TRACE=0', '--env', 'XSIM_OBSERVER_KEVENT_TRACE=0',
            'xsim-bootstrap', 'timeout', '--signal=INT', '--kill-after=15', str(args.bound_seconds),
            'gdb', '-q', '-nx', '-batch', '-iex', 'set non-stop off',
            '-p', str(target['pid']), '-ex', guard,
            '-ex', 'set logging file ' + str((evidence / 'observer-live.log').resolve()),
            '-ex', 'set logging overwrite on', '-ex', 'set logging enabled on',
            '-x', str(script.resolve())],
            timeout=args.bound_seconds + 45)
        report['observer_exit_code'] = result['exit_code']
        marker = 'XSIM_LOGGER_RESULT ' if traced else 'XSIM_FAULT_RESULT '
        records = [json.loads(line.removeprefix(marker)) for line in result['stdout'].splitlines()
                   if line.startswith(marker)]
        report['observation'] = records[-1] if records else dict(outcome='incomplete', reason='missing-result')
        if records and not traced:
            assert records[-1]['signals_only'] and records[-1]['armed_breakpoint_count'] == 0
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    report['exit_entry_observed'] = bool((args.trace_exit or args.trace_loader_exit) and
        any('exit_caller' in site for site in report.get('observation', {}).get('sites', [])))
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    observed_exit = report['exit_entry_observed'] and 'inferior_exit' in report.get('observation', {})
    return 0 if observed_exit or report.get('observation', {}).get('outcome') in ('fault-observed', 'stall-observed', 'trap-exit-observed', 'unhandled-trap-detached', 'sites-observed') else 1


if __name__ == '__main__':
    sys.exit(main())
