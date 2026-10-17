#!/usr/bin/env python3
"""Run the kernel acceptance regression against one installed auxiliary provider.

Every gate records its exact command, exit code, stdout, stderr, elapsed time,
probe hash, the installed provider hashes read from the live container and the
original Apple image hash. A gate passes only when the probe exits zero and
prints every required fragment. No gate claims a Simulator boot or GUI.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
CACHE='/mnt/DATA/xsim-linux-cache'
DARWIN_WORKSPACE='/Volumes/SystemRoot/workspace'
INSTALLED=('/usr/bin/darlingserver','/usr/libexec/darling/usr/lib/dyld',
           '/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib',
           '/usr/libexec/darling/usr/lib/system/libsystem_pthread.dylib',
           '/usr/libexec/darling/usr/lib/system/libsystem_platform.dylib',
           '/usr/libexec/darling/usr/lib/system/libxsim_kernel.dylib')
SIMULATOR_ENVIRONMENT=('DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT')
DATA_ENVIRONMENT=('HOME','CFFIXED_USER_HOME','SIMULATOR_SHARED_RESOURCES_DIRECTORY','IPHONE_SHARED_RESOURCES_DIRECTORY')

# name, probe relative to the repository, simulator namespace, timeout, arguments, required output fragments
GATES=(
    ('proc-identity','.cache/native-kernel-aux/proc_identity_probe_sim',True,90,(),
     ('proc_info_size=56 errno=0','registry_process_id_stable_across_exec=1 fork_unique_id_distinct=1 parent_id_actual=1 exec_generation_changes=1 main_executable_uuid_actual=1 short_buffer12_invalid_pointer14=1 original_threadname_fallback=1 child_wait_cleanup=1')),
    ('memory-copy','.cache/native-proc-partial-copy/proc_partial_copy_probe_sim',True,90,(),
     ('valid_buffer_return=56 errno=0','public_return=0 errno=14 actual_bytes_matching_control=28 writable_prefix_copied=28 untouched_bytes=28 unexpected_bytes=0','cross_page_copyout_reports_EFAULT=1 valid_control_size56=1')),
    ('receive-right-handoff','.cache/native-receive-right/mach_receive_right_probe_sim',True,90,(),
     ('actual_kqueue_receive_result=1 filter=-8 mach_result=0','actual_move_receive=1','receive_type=0x30000 retained_send_payload=0xfeed1234 kqueue_and_port_cleanup=1')),
    ('wait-timer','.cache/native-wait-timer/wait_timer_probe',False,60,(),
     ('finite_receive=0','payload_ok=1\ninfinite_receive=0','intentional_timeout=0x10004003','sender=0 join=0 drain=0 cleanup=0')),
    ('wait-timer-mig418','.cache/native-display-context-v3/bootstrap-timeout-probe',False,60,(),
     ('actual bounded context acquisition: result=0','actual infinite receive: options=2 timeout=0 result=0x0','exact_payload=1')),
    ('mach-msg2-roundtrip','.cache/native-kernel-aux/mach_msg2_probe_sim',True,90,(),
     ('scalar_receive=0 id=123 value=12345678 extra=87654321','vector_roundtrip=0 id=456 value=cafebabe','small_auxiliary_buffer=0x10004013','auxiliary_receive=0 eof=0 id=789 value=feedabba','real_auxiliary_header_send=0','legacy_auxiliary_primary_receive=0','destroy_port=0')),
    ('workqueue','.cache/native-kernel-aux/workqueue_probe_sim',True,60,(),
     ('main_platform7=1 genuine_apple_libc_uuid=1','real_setup=0','maintenance_linux_nice=19','workers=3 maintenance=1 pipe_events=1 mach_events=1 failure=0')),
    ('workloop','.cache/native-workloop/workloop_probe_sim',True,60,('{overlay}/usr/lib/system/libxsim_kernel.dylib',),
     ('main_platform7=1 genuine_apple_libc_uuid=1 public_kevent_id=1','workloop_public_setup=0 features=d0','sync_wait_blocked=1 real_wake=1','real_callback_threads=1 keyed_payloads=1 descriptors_closed=1 state_removed=1')),
    ('workloop-poll','.cache/native-workloop/workloop_poll_probe_sim',True,60,('{overlay}/usr/lib/system/libxsim_kernel.dylib',),
     ('public_setup=0 features=d0','actual_zero_arena_result=1 mach_result=0x10004004','genuine_mach_payloads=4 caller_residuals=1 zero_arena_message_preserved=1 callback_arena_lifetime=1 fallback_priority=1 cleanup=1 failure=0')),
    ('workloop-auxiliary','.cache/native-workloop-aux/workloop_aux_probe_sim',True,60,('{overlay}/usr/lib/system/libxsim_kernel.dylib',),
     ('main_platform7=1 genuine_apple_libc_uuid=1','public_setup=0 features=d0',
      'actual_auxiliary_short_arena_result=1 mach_result=0x10004004',
      'actual_linear_auxiliary=40 exact_opaque_bytes32=1 primary_and_auxiliary_residual=32632',
      'linear_auxiliary_ext3=40 exact_opaque_bytes32=1 auxiliary_short_arena_preserves_message=1 callback_auxiliary_lifetime=1',
      'genuine_mach_payloads=4 caller_residuals=1 zero_arena_message_preserved=1 callback_arena_lifetime=1 fallback_priority=1 cleanup=1 failure=0')),
    ('mach-timer','.cache/native-mach-timer/mach_timer_probe_sim',True,90,(),
     ('main_platform7=1 genuine_apple_libc_uuid=1','timer_create_real_receive_right=1',
      'actual_timer_receive=0 size=48 id=0 zeros=1 deadline_reached=1',
      'cancel_actual_deadline=1 empty_receive_result=0x10004003',
      'timer_expiry_messages=3 preallocated_message_reuse=1 cancel_actual_deadline=1 empty_receive_timed_out=1 active_timer_destroy_cycles=32 non_timer_rejected=1 destroyed_port_invalid=1 server_transport_after_timer_cleanup=1')),
    ('posix-spawn','.cache/large/native-posix-spawn-probe/posix_spawn_probe_sim',True,120,(),
     ('supplied_libc_callbacks_ready=1 version=2 genuine_apple_libc_uuid=1',
      'original_libsystem_supplied_callbacks=3',
      'real_spawn_exec=1 actual_fd91_payload=1 child_parent_identity=1 user_atfork_suppressed=1 waitpid_cleanup=1',
      'actual_missing_path_spawn=2','actual_bad_fd_action_spawn=9',
      'public_posix_spawn_and_spawnp=1 actual_file_actions=1 multithread_spawn=1 missing_path_ENOENT2=1 bad_fd_EBADF9=1 spawn_user_atfork_suppression=1 ordinary_fork_user_handlers=3 parent_continuation=1')),
    ('bootargs-registry','.cache/native-kernel-aux/bootargs_registry_probe_sim',True,60,(),
     ('name2oid_result=0 errno=0','numeric_copy_result=0 errno=0 size=1 bytes=0','numeric_empty_nul=1 write_errno1=1 short_mib_errno12=1 unknown_errno2=1 invalid_errno14=1 original_numeric_osrelease=20.6.0')),
    # The probe validates real server-wide ID ranges; an existing server need not start at 1.
    ('activity','.cache/native-kernel-aux/activity_probe_sim',True,90,(),
     ('main_platform7=1 genuine_apple_libc_uuid=1','real_range4=','actual_invalid_output_result=1','server_wide_fork_ranges=1 concurrent_thread_ranges=32 overlaps=0 actual_waitpid_and_join_cleanup=1')),
    ('voucher-trap','.cache/native-kernel-aux/voucher_trap_probe_sim',True,60,(),
     ('empty_recipe=0 voucher=0','user_data_recipe=0','real_send_right=0x10000 extract=0 size=4 value=0xfeed1234','truncated_recipe=4 voucher=0')),
    ('dispatch-async','.cache/native-kernel-aux/dispatch_async_probe_sim',True,60,(),
     ('Original Apple dispatch asynchronous probe entered main','apple_dispatch_wait=0 callbacks=3 failures=0 default=1 low=1 background=1')),
    ('ulock','.cache/native-kernel-aux/ulock_probe_sim',True,60,(),
     ('no_errno_timeout=-60 preserved_errno=123','normal_timeout=-1 errno=60','no_errno_mismatch=0 preserved_errno=321','real_wake=0 preserved_errno=456 worker_result=0 worker_errno=123')),
    ('mach-aux-transport','.cache/native-mach-aux-v5/mach_aux_probe_sim',True,120,(),
     ('invalid_auxiliary_copyin=0x10000002 source_receive_right_preserved=1','observed_main52_aux40_send=0','small_auxiliary_receive=0x10004004 required_auxiliary=40 real_message_preserved=1',
      'vector_receive=0 exact_opaque_bytes32=1 normalized_size40_reserved0=1 actual_descriptors2=1','retained_send_actual_payload=0xfeed1234 moved_receive_delivery=1',
      'legacy_primary_delivery=1 auxiliary_omitted_on_actual_consumption=1','invalid_auxiliary_copyout=0x10004008',
      'invalid_destination_cycles100=1 queued_auxiliary_port_destruction100=1 normal_right_cleanup=1',
      'display_shape_send=0 options=0x500000031 bits=0x80130013 main52_aux40=1',
      'display_shape_service_receive=0 id=0x77303074 complex=1 descriptors=2 move_receive_delivered=1 make_send_delivered=1 voucher_delivered=1 auxiliary_size=40 reserved=0 exact_opaque_bytes32=1',
      'display_shape_sync_reply_receive=0 id=0x77303075 value=0x5ca1ab1e reply_auxiliary40=1','display_shape_cleanup=1')),
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(command,timeout):
    started=time.monotonic()
    result=subprocess.run(command,capture_output=True,text=True,timeout=timeout)
    return {'command':command,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,
            'elapsed_seconds':time.monotonic()-started}


def server_pid(container,prefix):
    processes=run(['docker','exec',container,'ps','-e','-o','pid=,stat=,args='],30)
    matches=[int(line.split()[0]) for line in processes['stdout'].splitlines()
             if 'darlingserver '+prefix+' ' in line and not line.split()[1].startswith('Z')]
    if len(matches)!=1:
        raise RuntimeError('Expected exactly one live server for the explicit prefix: '+processes['stdout'])
    return matches[0]


def installed_hashes(container):
    result=run(['docker','exec',container,'sha256sum',*INSTALLED],30)
    if result['exit_code']:
        raise RuntimeError('Cannot read installed provider hashes: '+result['stderr'])
    return {line.split()[1]:line.split()[0] for line in result['stdout'].splitlines()}


def gate_command(args,name,probe,simulator,timeout,arguments):
    overlay='/Volumes/SystemRoot'+args.overlay
    data='/Volumes/SystemRoot'+args.data
    environment=[]
    if simulator:
        environment=['env',*[f'{key}={overlay}' for key in SIMULATOR_ENVIRONMENT],
                     *[f'{key}={data}' for key in DATA_ENVIRONMENT],f'TMPDIR={data}/tmp/']
    program=('/Volumes/SystemRoot'+CACHE+'/'+probe[len('.cache/large/'):] if probe.startswith('.cache/large/')
             else DARWIN_WORKSPACE+'/'+probe)
    user=['--user',args.user] if args.user else []
    return ['docker','exec',*user,'--env','DPREFIX='+args.prefix,args.container,'timeout','--kill-after=5',str(timeout),
            'darling','shell',*environment,program,*[argument.format(overlay=overlay) for argument in arguments]]


def main(args):
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    selected=[gate for gate in GATES if not args.gate or gate[0] in args.gate]
    unknown=set(args.gate or ())-{gate[0] for gate in GATES}
    if unknown:
        raise SystemExit('Unknown gates: '+', '.join(sorted(unknown)))
    provider={'container':args.container,'prefix':args.prefix,'overlay':args.overlay,
              'installed':installed_hashes(args.container),
              'overlay_files':{name:digest(ROOT/'.cache/large'/Path(args.overlay).name/'usr/lib/system'/name)
                               for name in ('libxsim_kernel.dylib','libsystem_sim_kernel.dylib')},
              'kernel_manifest':str(args.manifest),'kernel_manifest_sha256':digest(args.manifest),
              'apple_image':args.apple_image,'apple_image_sha256':args.apple_image_sha256,
              'runtime_root':'/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'}
    if args.snapshot:
        snapshot=args.snapshot.resolve();files=json.loads(snapshot.read_text())['files']
        actual={Path(path).name:sha for path,sha in provider['installed'].items()}
        actual['libxsim_kernel_sim.dylib']=provider['overlay_files']['libxsim_kernel.dylib']
        actual['libsystem_sim_kernel.dylib']=provider['overlay_files']['libsystem_sim_kernel.dylib']
        mismatched=[name for name,sha in actual.items() if files.get(name)!=sha]
        if mismatched:raise RuntimeError('Installed provider differs from frozen snapshot: '+', '.join(mismatched))
        provider.update({'provider_snapshot':str(snapshot),'provider_snapshot_sha256':digest(snapshot)})
    summary={'provider':provider,'server_pid_before':server_pid(args.container,args.prefix),'gates':{},
             'gui_boot_verified':False,'simulator_boot_verified':False}
    for name,probe,simulator,timeout,arguments,fragments in selected:
        command=gate_command(args,name,probe,simulator,timeout,arguments)
        record=run(command,timeout+30)
        combined=record['stdout']+record['stderr']
        missing=[fragment for fragment in fragments if fragment not in combined]
        record.update({'gate':name,'program':str(ROOT/probe),'program_sha256':digest(ROOT/probe),
                       'simulator_namespace':simulator,'required_fragments':list(fragments),'missing_fragments':missing,
                       'passed':record['exit_code']==0 and not missing,'provider':provider,
                       'server_pid_after':server_pid(args.container,args.prefix),'gui_boot_verified':False})
        (output/(name+'.json')).write_text(json.dumps(record,indent=2)+'\n')
        summary['gates'][name]={'passed':record['passed'],'exit_code':record['exit_code'],
                                'elapsed_seconds':record['elapsed_seconds'],'missing_fragments':missing,
                                'server_pid_after':record['server_pid_after']}
        print(json.dumps({'gate':name,'passed':record['passed'],'exit_code':record['exit_code'],
                          'elapsed_seconds':round(record['elapsed_seconds'],2),'missing':missing}))
    summary['server_pid_after']=server_pid(args.container,args.prefix)
    summary['server_restarted']=summary['server_pid_after']!=summary['server_pid_before']
    summary['all_selected_passed']=bool(selected) and all(gate['passed'] for gate in summary['gates'].values()) and not summary['server_restarted']
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({'all_selected_passed':summary['all_selected_passed'],'server_restarted':summary['server_restarted'],
                      'summary':str(output/'summary.json')}))
    return 0 if summary['all_selected_passed'] else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container',default='xsim-native-aux')
    parser.add_argument('--user',help='Explicit Linux user who owns the Darling prefix')
    parser.add_argument('--prefix',default=CACHE+'/native-aux-prefix')
    parser.add_argument('--overlay',default=CACHE+'/ios26-aux-overlay')
    parser.add_argument('--data',default=CACHE+'/native-aux-data')
    parser.add_argument('--manifest',type=Path,default=ROOT/'.cache/native-kernel-aux/manifest.json')
    parser.add_argument('--snapshot',type=Path,help='Record and verify the frozen installed provider snapshot')
    parser.add_argument('--apple-image',default='/media/sal/e68d6ba3-d975-474d-b87d-c01031d6341e/home/sal/Downloads/iOS_26.5_Universal_Simulator_23F77.dmg')
    parser.add_argument('--apple-image-sha256',required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/evidence/native-aux-acceptance')
    parser.add_argument('--gate',action='append',help='run only the named gate (repeatable)')
    raise SystemExit(main(parser.parse_args()))
