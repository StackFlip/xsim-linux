"""Observe original modern bootstrap arguments, results and scoped Mach traffic.

This reads registers and memory only. Numeric Mach names are task-local;
request/receive contents and genuine audit trailers are separate evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
sys.path.insert(0, str(ROOT))
from tools.observe_logger_reader import render_script
from tools.observe_original_startup_fault import SCAN
from tools.run_simulator_bootstrap import Recorder, container_python, verify_snapshot
from xsim.macho import MachO

LIBXPC = '/RuntimeRoot/usr/lib/system/libxpc.dylib'
LIBXPC_SHA256 = 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'
HOST_KERNEL = '/usr/lib/system/libsystem_kernel.dylib'
LIBDISPATCH = '/RuntimeRoot/usr/lib/system/libdispatch.dylib'
LIBDISPATCH_SHA256 = 'c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'
RUNNINGBOARD = '/RuntimeRoot/System/Library/PrivateFrameworks/RunningBoard.framework/RunningBoard'
RUNNINGBOARD_SHA256 = '7c4cf339b4402081ceba326ec881105babfba768b1ee920c9a53b473d7b71173'
APP_SERVER_SUPPORT = '/RuntimeRoot/System/Library/PrivateFrameworks/AppServerSupport.framework/AppServerSupport'
APP_SERVER_SUPPORT_SHA256 = 'db2b42c05d7cf683180b3fc97f1bea45c68d8a04248ede3f5d7cd08ab80968ae'
RBS = '/RuntimeRoot/System/Library/PrivateFrameworks/RunningBoardServices.framework/RunningBoardServices'
RBS_SHA256 = 'dc488f5c6f09de666210a5fe3d34e9ccc843f79ddbf0ea1fecfa3b6dfe25db5c'
PARENT = '/RuntimeRoot/sbin/launchd_sim'
PARENT_SHA256 = '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'
PROGRAMS = {
    'launchd_sim': ('sbin/launchd_sim', PARENT_SHA256),
    'springboard': ('System/Library/CoreServices/SpringBoard.app/SpringBoard',
        'e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb'),
    'runningboardd': ('usr/libexec/runningboardd',
        '808ddfa7f8e255655ed1d6a0ff8e24ba8c6d602715b3117c3ce2238cb4579592'),
}
SERVICE_NAMES = ['com.apple.runningboard', 'com.apple.runningboard.watchdog',
                 'com.apple.runningboard.resource_notify']
CLIENT_IDENTITY_SCAN = r'''
import hashlib,json,pathlib,sys
suffix,digest=sys.argv[1:3];out=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  first=(p/'stat').read_text();start=first[first.rindex(')')+2:].split()[19]
  maps=(p/'maps').read_text();matching=[]
  for line in maps.splitlines():
   fields=line.split(maxsplit=5)
   if len(fields)==6 and fields[1]=='r-xp' and fields[5].endswith(suffix):matching.append(fields[5])
  if not matching:continue
  status=(p/'status').read_text();actual=hashlib.sha256(pathlib.Path(matching[0]).read_bytes()).hexdigest()
  last=(p/'stat').read_text()
  if last[last.rindex(')')+2:].split()[19]!=start or actual!=digest:continue
  out.append(dict(pid=int(p.name),starttime=start,original_path=matching[0],original_sha256=actual,
   argv=[x.decode(errors='replace') for x in (p/'cmdline').read_bytes().split(b'\0') if x],
   namespace_pid=int(next(l.split()[-1] for l in status.splitlines() if l.startswith('NSpid:'))),
   tracer_pid=int(next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))),status=status))
 except OSError:pass
print(json.dumps(out))
'''
DEFINITIONS = {
    'checkin_entry': (LIBXPC, 0x15cdd, 'checkin-entry'),
    'checkin_port': (LIBXPC, 0x15d57, 'port-extracted'),
    'checkin_result': (LIBXPC, 0x15d87, 'checkin-result'),
    'lookup_entry': (LIBXPC, 0x3862, 'lookup-entry'),
    'lookup_port': (LIBXPC, 0x3986, 'port-extracted'),
    'lookup_result': (LIBXPC, 0x39c6, 'lookup-result'),
    'interface_entry': (LIBXPC, 0x3254, 'interface-entry'),
    'interface_pipe_call': (LIBXPC, 0x32db, 'interface-pipe-call'),
    'interface_pipe_result': (LIBXPC, 0x32e0, 'interface-pipe-result'),
    'interface_error_result': (LIBXPC, 0x3319, 'interface-error-result'),
    'interface_result': (LIBXPC, 0x333b, 'interface-result'),
    'mach_entry': (HOST_KERNEL, 0x68bb0, 'mach-entry'),
    'mach_result': (HOST_KERNEL, 0x68c93, 'mach-result'),
}
PEER_DEFINITIONS = {
    name: spec for name, spec in DEFINITIONS.items()
    if name.startswith(('interface_', 'mach_'))
} | {
    'connection_created': (LIBXPC, 0xc852, 'connection-created'),
    'activate_entry': (LIBXPC, 0x3b46, 'activate-entry'),
    'activate_port': (LIBXPC, 0x3bee, 'port-extracted'),
    'activate_result': (LIBXPC, 0x3c1c, 'activate-result'),
    'channel_connect': (LIBDISPATCH, 0x1b6d8, 'channel-connect'),
    'mach_event_entry': (LIBXPC, 0xfb37, 'mach-event-entry'),
    'checkin_message': (LIBXPC, 0xfbfc, 'checkin-message'),
    'peer_requirement_result': (LIBXPC, 0xfc75, 'peer-requirement-result'),
    'checkin_audit_pointer': (LIBXPC, 0xfc85, 'checkin-audit-pointer'),
    'checkin_close': (LIBXPC, 0x1008a, 'checkin-close'),
    'listener_callback_call': (LIBXPC, 0x101cd, 'listener-callback-call'),
    'listener_callback_return': (LIBXPC, 0x101d2, 'listener-callback-return'),
    'listener_invalidation_reason': (LIBXPC, 0x101e1, 'listener-invalidation-reason'),
    'listener_resumed': (LIBXPC, 0x10242, 'listener-resumed'),
    'listener_rejected': (LIBXPC, 0x102ae, 'listener-rejected'),
    'listener_cancel_entry': (LIBXPC, 0xdf88, 'listener-cancel-entry'),
    'listener_block_entry': (RUNNINGBOARD, 0x3f554, 'listener-block-entry'),
    'process_lookup_call': (RUNNINGBOARD, 0x3f704, 'process-lookup-call'),
    'process_lookup_raw_result': (RUNNINGBOARD, 0x3f707, 'process-lookup-raw-result'),
    'process_lookup_retained_result': (RUNNINGBOARD, 0x3f718, 'process-lookup-retained-result'),
    'process_lookup_zero_branch': (RUNNINGBOARD, 0x3f81c, 'process-lookup-zero-branch'),
    'method_lookup_entry': (RUNNINGBOARD, 0x53a89, 'method-lookup-entry'),
    'method_identifier_call': (RUNNINGBOARD, 0x53aca, 'method-lookup-identifier-call'),
    'method_identifier_result': (RUNNINGBOARD, 0x53ad8, 'method-lookup-identifier-result'),
    'method_identifier_null': (RUNNINGBOARD, 0x53b06, 'method-lookup-identifier-null'),
    'method_lower_call': (RUNNINGBOARD, 0x53af3, 'method-lookup-lower-call'),
    'method_lookup_result': (RUNNINGBOARD, 0x53b09, 'method-lookup-result'),
    'lower_lookup_entry': (RUNNINGBOARD, 0x53c05, 'lower-lookup-entry'),
    'lower_cache_result': (RUNNINGBOARD, 0x53cb4, 'lower-lookup-cache-result'),
    'lower_resolve_call': (RUNNINGBOARD, 0x53da7, 'lower-lookup-resolve-call'),
    'lower_identity_call': (RUNNINGBOARD, 0x53dd6, 'lower-lookup-identity-call'),
    'lower_identity_result': (RUNNINGBOARD, 0x53de4, 'lower-lookup-identity-result'),
    'lower_identity_null': (RUNNINGBOARD, 0x53ecd, 'lower-lookup-identity-null'),
    'lower_lookup_result': (RUNNINGBOARD, 0x543bf, 'lower-lookup-result'),
    'resolver_lookup_entry': (RUNNINGBOARD, 0x57e95, 'resolver-lookup-entry'),
    'resolver_pid_call': (RUNNINGBOARD, 0x57ed7, 'resolver-lookup-pid-call'),
    'resolver_pid_result': (RUNNINGBOARD, 0x57edd, 'resolver-lookup-pid-result'),
    'resolver_nonpositive': (RUNNINGBOARD, 0x57f4a, 'resolver-lookup-nonpositive'),
    'resolver_properties_call': (RUNNINGBOARD, 0x57ef4, 'resolver-lookup-properties-call'),
    'resolver_properties_result': (RUNNINGBOARD, 0x57efa, 'resolver-lookup-properties-result'),
    'resolver_raw_result': (RUNNINGBOARD, 0x53dad, 'lower-lookup-resolver-raw-result'),
    'properties_service_entry': (APP_SERVER_SUPPORT, 0x11d9, 'properties-service-entry'),
    'properties_pid_set': (APP_SERVER_SUPPORT, 0x120b, 'properties-service-pid-set'),
    'properties_service_call': (APP_SERVER_SUPPORT, 0x1223, 'properties-service-call'),
    'properties_service_result': (APP_SERVER_SUPPORT, 0x1228, 'properties-service-result'),
    'properties_attrs_result': (APP_SERVER_SUPPORT, 0x12ba, 'properties-service-attrs-result'),
}

LIFECYCLE_DEFINITIONS = {
    'lifecycle_call': (RUNNINGBOARD, 0x53e8d, 'lifecycle-call'),
    'lifecycle_result': (RUNNINGBOARD, 0x53e93, 'lifecycle-result'),
    'lifecycle_block_entry': (RUNNINGBOARD, 0x5443b, 'block-entry'),
    'lifecycle_cache_call': (RUNNINGBOARD, 0x54453, 'block-cache-call'),
    'lifecycle_cache_result': (RUNNINGBOARD, 0x54459, 'block-cache-result'),
    'lifecycle_add_call': (RUNNINGBOARD, 0x544a0, 'add-call'),
    'lifecycle_add_result': (RUNNINGBOARD, 0x544a6, 'add-result'),
    'lifecycle_add_entry': (RUNNINGBOARD, 0x58b69, 'add-entry'),
    'lifecycle_task_call': (RUNNINGBOARD, 0x58f79, 'task-call'),
    'lifecycle_task_result': (RUNNINGBOARD, 0x58f7f, 'task-result'),
    'lifecycle_audit_call': (RUNNINGBOARD, 0x58f94, 'audit-call'),
    'lifecycle_audit_result': (RUNNINGBOARD, 0x58f9a, 'audit-result'),
    'lifecycle_nil_branch': (RUNNINGBOARD, 0x58fc3, 'nil-branch'),
    'lifecycle_task_entry': (RBS, 0x26f66, 'task-entry'),
    'lifecycle_precheck_call': (RBS, 0x26f78, 'precheck-call'),
    'lifecycle_precheck_result': (RBS, 0x26f7d, 'precheck-result'),
    'lifecycle_precheck_denied': (RBS, 0x26f9f, 'precheck-denied'),
    'lifecycle_sandbox_call': (RBS, 0x274ed, 'sandbox-call'),
    'lifecycle_sandbox_result': (RBS, 0x274f2, 'sandbox-result'),
    'lifecycle_task_init': (RBS, 0x27007, 'task-init-entry'),
    'lifecycle_mach_call': (RBS, 0x27055, 'task-mach-call'),
    'lifecycle_mach_result': (RBS, 0x2705a, 'task-mach-result'),
    'lifecycle_mach_retry_call': (RBS, 0x27078, 'task-mach-call'),
    'lifecycle_mach_retry_result': (RBS, 0x2707d, 'task-mach-result'),
    'lifecycle_task_audit_call': (RBS, 0x270d7, 'task-audit-call'),
    'lifecycle_task_audit_result': (RBS, 0x270dc, 'task-audit-result'),
}


def lifecycle_metadata(target_pid, requestor_pid):
    return dict(target_namespace_pid=target_pid, requestor_namespace_pid=requestor_pid,
        maximum_scopes=4, maximum_records=256,
        site_actions={name: action for name, (_, _, action) in LIFECYCLE_DEFINITIONS.items()},
        block_invoke=dict(image_suffix=RUNNINGBOARD, file_offset=0x5443b+16384),
        add_return=dict(image_suffix=RUNNINGBOARD, file_offset=0x544a6+16384),
        task_return=dict(image_suffix=RUNNINGBOARD, file_offset=0x58f7f+16384),
        cache_globals=dict(image_suffix=RBS, fat_offset=16384, allowed_vm=0x7f008, once_vm=0x7f010))


MANAGER_DEFINITIONS = {'handler_entry': ('/RuntimeRoot/sbin/launchd_sim', 4295095316, 'handler-entry'), 'handler_pid_call': ('/RuntimeRoot/sbin/launchd_sim', 4295095454, 'handler-pid-call'), 'handler_pid_result': ('/RuntimeRoot/sbin/launchd_sim', 4295095459, 'handler-pid-result'), 'helper_call': ('/RuntimeRoot/sbin/launchd_sim', 4295095607, 'helper-call'), 'helper_entry': ('/RuntimeRoot/sbin/launchd_sim', 4295196281, 'helper-entry'), 'csops_call': ('/RuntimeRoot/sbin/launchd_sim', 4295196312, 'csops-call'), 'csops_result': ('/RuntimeRoot/sbin/launchd_sim', 4295196317, 'csops-result'), 'csops_errno_pointer': ('/RuntimeRoot/sbin/launchd_sim', 4295196326, 'csops-errno-pointer'), 'csops_success_mask': ('/RuntimeRoot/sbin/launchd_sim', 4295196348, 'csops-success-mask'), 'helper_result': ('/RuntimeRoot/sbin/launchd_sim', 4295095612, 'helper-result'), 'denial_branch': ('/RuntimeRoot/sbin/launchd_sim', 4295095692, 'denial-branch'), 'error_serialize_call': ('/RuntimeRoot/sbin/launchd_sim', 4295095745, 'error-serialize-call'), 'handler_close': ('/RuntimeRoot/sbin/launchd_sim', 4295095677, 'handler-close'), 'backend_entry': ('/usr/lib/system/libsystem_kernel.dylib', 367104, 'backend-entry'), 'backend_result': ('/usr/lib/system/libsystem_kernel.dylib', 367149, 'backend-result'), 'public_raw_result': ('/usr/lib/system/libsystem_kernel.dylib', 271910, 'public-raw-result')}
MANAGER_CALLERS = {'handler_caller': {'image_suffix': '/RuntimeRoot/sbin/launchd_sim', 'file_offset': 118707, 'bytes_before_return': '89da4c89f1e8a25e0000e9edfeffff4c89e74889c64889da4c89f1e861640000e9d7feffff4c89e74889c64889da4c89'}, 'helper_caller': {'image_suffix': '/RuntimeRoot/sbin/launchd_sim', 'file_offset': 144700, 'bytes_before_return': '00008945d4488b7dc8e8699900003945d474114c89e7be00000004e83d89010084c0744c4c89ff4489eee855b2ffff48'}}


PARENT_TEXT_VM = 0x100000000


def manager_site_specs(definitions, parent_image=PARENT, parent_fat_offset=16384):
    return {name:[['image',image,vm,PARENT_TEXT_VM if image==parent_image else 0,
                    parent_fat_offset if image==parent_image else 0],[]]
            for name,(image,vm,_)in definitions.items()}


def metadata(snapshot, role):
    manifest = verify_snapshot(snapshot)
    image = (snapshot / 'libsystem_kernel.dylib').read_bytes()
    macho = MachO(image)
    if role == 'launchd_sim':
        definitions = dict(MANAGER_DEFINITIONS)
        definitions['handler_success'] = (PARENT, 0x10001f540, 'handler-success')
        backend = macho.symbols['_sys_csops_audittoken']
        public = macho.symbols['_csops_audittoken']
        assert macho.data[macho.file_offset(public):macho.file_offset(public)+5] == bytes.fromhex('b8aa000000')
        definitions['backend_entry'] = (HOST_KERNEL, backend, 'backend-entry')
        definitions['public_raw_result'] = (HOST_KERNEL, public+10, 'public-raw-result')
        tail_dispatch = macho.data[macho.file_offset(backend):macho.file_offset(backend)+2] == bytes.fromhex('ff25')
        if tail_dispatch:
            # Bytes after this jump belong to the previous implementation and
            # are unreachable on the installed status adapter path.
            del definitions['backend_result']
        else:
            assert macho.data[macho.file_offset(backend):macho.file_offset(backend)+4] == bytes.fromhex('554889e5')
            assert macho.data[macho.file_offset(backend+45):macho.file_offset(backend+45)+6] == bytes.fromhex('4883c4205dc3')
            definitions['backend_result'] = (HOST_KERNEL, backend+45, 'backend-result')
        checked = {PARENT:dict(sha256=PARENT_SHA256), HOST_KERNEL:dict(
            sha256=manifest['files']['libsystem_kernel.dylib'],
            aliases=['/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib'])}
        sites = manager_site_specs(definitions)
        capture = dict(site_actions={name:action for name,(_,_,action)in definitions.items()},
                       maximum_scopes=16,maximum_nested_scopes=4,maximum_records=512,
                       maximum_record_bytes=2*1024*1024,**MANAGER_CALLERS)
        capture['backend_entry_kind'] = 'tail-dispatch' if tail_dispatch else 'frame'
        return sites,checked,capture
    assert macho.symbols['_mach_msg_overwrite_trap_impl'] == 0x68bb0
    assert macho.data[macho.file_offset(0x68c93):macho.file_offset(0x68c93)+6] == bytes.fromhex('4883c4405dc3')
    checked = {LIBXPC: dict(sha256=LIBXPC_SHA256), HOST_KERNEL: dict(
        sha256=manifest['files']['libsystem_kernel.dylib'],
        aliases=['/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib'])}
    definitions = DEFINITIONS
    if role == 'runningboardd':
        definitions = PEER_DEFINITIONS
        checked[LIBDISPATCH] = dict(sha256=LIBDISPATCH_SHA256)
        checked[RUNNINGBOARD] = dict(sha256=RUNNINGBOARD_SHA256)
        checked[APP_SERVER_SUPPORT] = dict(sha256=APP_SERVER_SUPPORT_SHA256)
    sites = {name: [['image', image, vm, 0, 0 if image == HOST_KERNEL else 16384], []]
             for name, (image, vm, _) in definitions.items()}
    capture = dict(service_names=SERVICE_NAMES,
        site_actions={name: action for name, (_, _, action) in definitions.items()},
        observe_listener_receives=role == 'runningboardd', maximum_packet_bytes=2048,
        receive_seeded_only=role == 'runningboardd', maximum_channels=64,
        maximum_activations=64, maximum_records=2048,
        maximum_record_bytes=4*1024*1024, maximum_nonclient_receives_per_port=8,
        maximum_checkins=64, maximum_received_extent=1024*1024, maximum_reason_bytes=256,
        checkin_listener_name='com.apple.runningboard' if role == 'runningboardd' else None)
    if role == 'runningboardd':
        capture['properties_backend_caller'] = dict(image_suffix=RUNNINGBOARD,
            file_offset=338921,
            bytes_before_return='3d62660700488d5db848c70300000000488b3520f908004889d9ff15976c07004889c7e8ff8a04004989c6488b1b4889')
    return sites, checked, capture


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--provider-snapshot', type=Path, required=True)
    p.add_argument('--target', choices=PROGRAMS, required=True)
    p.add_argument('--bound-seconds', type=int, default=1050)
    p.add_argument('--lifecycle', action='store_true', help='Observe the selected lower lifecycle and task-name decision')
    args = p.parse_args()
    assert 1 <= args.bound_seconds <= 1500
    sites, checked, capture = metadata(args.provider_snapshot, args.target)
    if args.lifecycle:
        assert args.target == 'runningboardd'
        checked[RBS] = dict(sha256=RBS_SHA256)
        sites.update({name: [['image', image, vm, 0, 16384], []]
                      for name, (image, vm, _) in LIFECYCLE_DEFINITIONS.items()})
        sites['lifecycle_sandbox_result'][1] = ['darwin-errno']
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT/'.cache/evidence' and not evidence.exists()
    storage = BASE / ('evidence-' + evidence.name)
    storage.mkdir(); evidence.symlink_to(storage, target_is_directory=True)
    rec = Recorder(evidence); started = time.monotonic()
    program, digest = PROGRAMS[args.target]
    report = dict(runtime_apple_files_modified=False, target_name=args.target,
        original_sha256=digest, provider_snapshot_sha256=hashlib.sha256(
            (args.provider_snapshot/'snapshot.json').read_bytes()).hexdigest(),
        source_sha256={name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in (
            'tools/observe_original_bootstrap_ports.py', 'tools/bootstrap_port_capture.py',
            'tools/bootstrap_logger_observer.gdb.in', 'tools/observer_mapped_image.py',
            'tools/manager_properties_capture.py', 'tools/lifecycle_process_capture.py')})
    try:
        target = None
        while time.monotonic()-started < 600:
            rows = container_python(rec, 'find-original-'+args.target, SCAN, program, json.dumps(list(checked)))
            if rows:
                target = rows[0]; break
            time.sleep(.5)
        assert target, 'No untraced original with required mappings within600s'
        report['target'] = target
        if args.target == 'launchd_sim':
            for role,key in [('runningboardd','requestor'),('springboard','target')]:
                contexts = container_python(rec,key+'-identity-context',CLIENT_IDENTITY_SCAN,
                    '/RuntimeRoot/'+PROGRAMS[role][0],PROGRAMS[role][1])
                report[key+'_identity_context'] = contexts
                assert len(contexts)==1,'Absent or ambiguous '+key+' identity'
                capture[key+'_namespace_pid'] = contexts[0]['namespace_pid']
        if args.target == 'runningboardd':
            clients = container_python(rec, 'client-audit-pid-context', CLIENT_IDENTITY_SCAN,
                                       '/RuntimeRoot/'+PROGRAMS['springboard'][0],
                                       PROGRAMS['springboard'][1])
            report['client_audit_pid_context'] = clients
            if len(clients) == 1:
                capture['client_audit_pid'] = clients[0]['namespace_pid']
            report['client_audit_pid_context_limit'] = (
                'Captured namespace PID only; no independent task audit version query. '
                'Absent or ambiguous client leaves audit selection unresolved.')
        identity = dict(original_path=target['original_path'], original_sha256=digest,
            text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
            map_suffix='/RuntimeRoot/'+program, preserve_sigtrap=True,
            selected_thread_only=True, checked_mapped_images=checked,
            **{('manager_properties'if args.target=='launchd_sim'else'bootstrap_ports'):capture})
        if args.lifecycle:
            assert len(clients) == 1, 'Selected lifecycle capture needs the actual current SpringBoard identity'
            requestor_pid = int(next(line.split()[-1] for line in target['status'].splitlines()
                                     if line.startswith('NSpid:')))
            identity['lifecycle_process'] = lifecycle_metadata(clients[0]['namespace_pid'], requestor_pid)
        script = evidence/'observe.gdb'; render_script(script, sites, {}, identity)
        guard = ("python import pathlib,hashlib; p=pathlib.Path('/proc/%d'); s=(p/'stat').read_text(); "
                 "assert s[s.rindex(')')+2:].split()[19]==%r; assert %r in (p/'maps').read_text(); "
                 "assert hashlib.sha256(pathlib.Path(%r).read_bytes()).hexdigest()==%r" %
                 (target['pid'],target['starttime'],target['original_path'],target['original_path'],digest))
        result = rec.run('original-'+args.target+'-bootstrap-observer',[
            'docker','exec','--user','root','xsim-bootstrap','timeout','--signal=INT','--kill-after=15',str(args.bound_seconds),
            'gdb','-q','-nx','-batch','-iex','set non-stop off','-p',str(target['pid']),'-ex',guard,
            '-ex','set logging file '+str((evidence/'observer-live.log').resolve()),
            '-ex','set logging overwrite on','-ex','set logging enabled on','-x',str(script.resolve())],
            timeout=args.bound_seconds+45)
        report['observer_exit_code'] = result['exit_code']
        records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in result['stdout'].splitlines()
                   if line.startswith('XSIM_LOGGER_RESULT ')]
        report['observation'] = records[-1] if records else dict(outcome='incomplete')
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic()-started
    (evidence/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report.get('observation',{}).get('outcome') in (
        'fault-observed','stall-observed','unhandled-trap-detached','trap-exit-observed') else 1


if __name__ == '__main__':
    sys.exit(main())
