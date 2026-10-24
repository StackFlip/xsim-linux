#!/usr/bin/env python3
"""Build the host/simulator ABI adapters and a separate patched Darling kernel."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from xsim.macho import MachO
from tools.patch_darling_kernel import LIBRARY,patch,set_platform
from tools.patch_darling_provider import patch as patch_provider
from tools.build_native_kqueue import build_objects as build_kqueue_objects
from tools.build_watchports import build_objects as build_watchports_objects
from tools.build_sigexc import build_objects as build_sigexc_objects
from tools.verify_spawnattr_provider import verify as verify_spawnattr_provider
from tools.build_simulator_workqueue_probe import build as build_sim_workqueue_probe, build_simple as build_sim_probe



def build_current_signal(system_root, destination, accepted, compiler='clang-19', linker='ld64.lld'):
    """Build a signal-only delta on the authenticated current provider."""
    from tools.build_sigexc import build_current_objects, CURRENT_KERNEL_SHA
    from tools.patch_darling_kernel import patch_current_signal
    system_root, destination, accepted = system_root.resolve(), destination.resolve(), accepted.resolve()
    if hashlib.sha256(accepted.read_bytes()).hexdigest() != CURRENT_KERNEL_SHA:
        raise ValueError('current signal build requires measured accepted bytes')
    destination.mkdir(parents=True, exist_ok=False)
    original = system_root / 'usr/lib/system/libsystem_kernel.dylib'
    objects = build_current_objects(destination / 'signal', original, accepted, compiler)
    host = destination / 'libxsim_signal.dylib'
    command = [linker, '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
               '-syslibroot', str(system_root), '-L' + str(system_root / 'usr/lib/system'),
               '-L' + str(system_root / 'usr/lib'), '-lsystem_kernel', '-ldyld',
               '-install_name', '/usr/lib/system/libxsim_signal.dylib', '-o', str(host), *objects]
    result = subprocess.run(command, capture_output=True, text=True)
    (destination / 'link.json').write_text(json.dumps(dict(command=command, exit_code=result.returncode,
        stdout=result.stdout, stderr=result.stderr), indent=2) + '\n')
    result.check_returncode()
    simulator = destination / 'libxsim_signal_sim.dylib'
    shutil.copyfile(host, simulator)
    set_platform(simulator, 7)
    patched = destination / 'libsystem_kernel.dylib'
    report = patch_current_signal(accepted, patched)
    report['reviewed_helper_manifest'] = json.loads((destination / 'signal/manifest.json').read_text())
    report['artifacts'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in (host, simulator, patched)}
    report['scope'] = 'Signal-only current-client delta; existing providers and syscall bindings retained'
    (destination / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def build(system_root, destination, with_work_interval=False, compiler="clang-19",linker="ld64.lld",
          with_pthread=False, with_platform=False, with_filesystem=False, with_channel=False,
          with_kernel_init=False, with_workqueue=False, with_workloop=False, with_bootargs=False,
          with_activity=False, with_proc_info=False, spawnattr_trace=False, watchports_server_source=None, with_afunix=False, pthread_provider=None, with_signal_redelivery=False,
          with_anonymous_vm=False, with_fileport=False, with_sync_ipc_validation=False,with_sync_ipc_backend=False,with_sandbox=False,with_csops_status=False):
    if with_csops_status and not (watchports_server_source and
            "('csops_status', [" in (watchports_server_source/'scripts/generate-rpc-wrappers.py').read_text()):
        raise ValueError('STATUS requires its matching authenticated server RPC')
    if with_sandbox and not with_proc_info:
        raise ValueError('Sandbox fork hooks carry the forking thread credential')
    if with_sandbox and not (with_anonymous_vm and watchports_server_source and
            "('sandbox', [" in (watchports_server_source/'scripts/generate-rpc-wrappers.py').read_text()):
        raise ValueError('Sandbox state requires the actual fork wrapper and matching server protocol')
    if with_sync_ipc_backend and not (with_sync_ipc_validation and watchports_server_source and
            "('workloop_sync_ipc_backend', [" in (watchports_server_source/'scripts/generate-rpc-wrappers.py').read_text()):
        raise ValueError('sync IPC attachment requires its diagnostic validation and exact matching server RPC')
    if with_sync_ipc_validation and not (with_workloop and watchports_server_source and
            "('workloop_sync_ipc', [" in (watchports_server_source/'scripts/generate-rpc-wrappers.py').read_text()):
        raise ValueError('sync IPC validation requires workloops and the matching server RPC')
    if with_fileport and not (with_filesystem and watchports_server_source and
            "('fileport', [" in (watchports_server_source/"scripts/generate-rpc-wrappers.py").read_text()):
        raise ValueError("the fileport backend needs the filesystem table and a server source with the fileport RPC")
    if watchports_server_source and not with_kernel_init:
        raise ValueError("watchports require the spawn adapter")
    if spawnattr_trace:
        raise ValueError("spawnattr tracing was removed: writing inherited stderr can terminate a client with SIGPIPE")
    if with_workloop and not with_workqueue:
        raise ValueError("workloop requires the real workqueue/event engine")
    pthread_manifest=None
    if pthread_provider:
        if not with_workqueue:
            raise ValueError("the frozen pthread provider requires workqueue bindings")
        from tools.run_simulator_bootstrap import verify_snapshot
        pthread_provider=pthread_provider.resolve()
        pthread_manifest=verify_snapshot(pthread_provider)
        if "libsystem_pthread.dylib" not in pthread_manifest["files"]:
            raise ValueError("frozen pthread provider has no library")
    system_root=system_root.resolve()
    destination=destination.resolve()
    destination.mkdir(parents=True,exist_ok=True)
    original=system_root/"usr/lib/system/libsystem_kernel.dylib"
    image=MachO.open(original)
    delta=image.symbols["__libkernel_voucher_functions"]-image.symbols["_mach_msg"]
    platform=MachO.open(system_root/"usr/lib/system/libsystem_platform.dylib")
    platform_delta=platform.symbols["___pfz_setup"]-platform.symbols["___libplatform_init"]
    flags=["--target=x86_64-apple-macos11.0","-std=c11","-ffreestanding","-fPIC",
           "-O2","-Wall","-Wextra","-Werror","-fno-stack-protector"]
    sources=["eventlink","mach_msg2","mach_msg_aux","voucher"]
    if with_work_interval: sources.append("work_interval")
    if with_pthread: sources.append("pthread_compat")
    if with_platform: sources.append("platform_compat")
    if with_filesystem: sources.append("filesystem")
    if with_afunix: sources.append("afunix")
    if with_fileport: sources.append("fileport")
    if with_sandbox: sources.append("sandbox")
    if with_csops_status: sources.append("csops_status")
    if with_channel: sources.append("channel")
    if with_kernel_init:
        verify_spawnattr_provider(original)
        sources += ["kernel_init", "spawnattr", "spawn_ports"]
    if with_workqueue: sources += ["workqueue","ulock"]
    if with_workloop: sources += ["workloop","voucher_trap"]
    if watchports_server_source and "kqchan_mach_port_io" in (watchports_server_source/"scripts/generate-rpc-wrappers.py").read_text(): sources.append("kqchan_rpc")
    if with_bootargs: sources += ["bootargs","bootargs_sysctl"]
    if with_activity: sources.append("activity")
    if with_proc_info: sources += ["proc_info","credentials"]
    if with_anonymous_vm: sources.append("anonymous_vm")
    # Other agents may improve a module while this build is running. Compile
    # and hash the same immutable bytes instead of hashing mutable inputs after
    # compilation. Headers live beside these copies, preserving local includes.
    source_directory=destination/"source"
    source_directory.mkdir(exist_ok=True)
    for header in (ROOT/"native").glob("*.h"):
        (source_directory/header.name).write_bytes(header.read_bytes())
    for source in sources:
        (source_directory/(source+".c")).write_bytes((ROOT/"native"/(source+".c")).read_bytes())
    objects=[]
    for source in sources:
        output=destination/(source+".o")
        extra=[f"-DXSIM_VOUCHER_POINTER_DELTA={delta}ULL"] if source=="voucher" else []
        if source=="spawn_ports" and watchports_server_source: extra.append("-DXSIM_WATCHPORTS_ENABLED")
        if source=="platform_compat":
            extra=[f"-DXSIM_PLATFORM_PFZ_POINTER_DELTA={platform_delta}ULL"]
            extra += [f"-D{name}={platform.symbols[symbol]-platform.symbols['___libplatform_init']}ULL"
                      for name,symbol in
                      (("XSIM_PLATFORM_UNFAIR_LOCK_POINTER_DELTA","_os_unfair_lock_lock"),
                       ("XSIM_PLATFORM_UNFAIR_UNLOCK_POINTER_DELTA","_os_unfair_lock_unlock"))]
        if source=="workqueue": extra=["-DXSIM_WORKQUEUE_ENABLE_FEATURES"]
        if source=="workqueue" and with_workloop: extra.append("-DXSIM_WORKLOOP_ENABLE_FEATURES")
        if source=="workloop" and with_sync_ipc_validation: extra.append("-DXSIM_SYNC_IPC_VALIDATION")
        if source=="workloop" and with_sync_ipc_backend: extra.append("-DXSIM_SYNC_IPC_BACKEND")
        if source=="ulock":
            extra=[f"-D{name}={image.symbols[symbol]-image.symbols['___linux_syscall']}LL" for name,symbol in
                   (("XSIM_ULOCK_WAIT_DELTA","_sys_ulock_wait"),("XSIM_ULOCK_WAKE_DELTA","_sys_ulock_wake"))]
        if source=="proc_info":
            extra=[f"-DXSIM_PROC_INFO_POINTER_DELTA={image.symbols['_sys_proc_info']-image.symbols['___linux_syscall']}LL"]
        if source=="credentials":
            extra=[f"-DXSIM_BSDTHREAD_CREATE_POINTER_DELTA={image.symbols['_sys_bsdthread_create']-image.symbols['___linux_syscall']}LL"]
        if source=="bootargs":
            extra=[f"-DXSIM_SYSCTL_POINTER_DELTA={image.symbols['_sys_sysctlbyname']-image.symbols['___linux_syscall']}LL"]
        if source=="bootargs_sysctl":
            extra=[f"-DXSIM_SYSCTL_MIB_POINTER_DELTA={image.symbols['_sys_sysctl']-image.symbols['___linux_syscall']}LL"]
        if source=="kernel_init":
            continuation=image.symbols["___libkernel_init"]+8-image.symbols["_mach_msg"]
            extra=[f"-DXSIM_KERNEL_INIT_CONTINUATION_DELTA={continuation}",
                   f"-DXSIM_SYS_POSIX_SPAWN_POINTER_DELTA={image.symbols['_sys_posix_spawn']-image.symbols['___linux_syscall']}LL"]
            extra.append("-DXSIM_KERNEL_INIT_SPAWNATTR")
            if with_workqueue: extra.append("-DXSIM_KERNEL_INIT_KQUEUE")
        if source=="afunix":
            helpers={"EXPAND":"vchroot_expand","UNEXPAND":"vchroot_unexpand","ATFD":"atfd",
                     "ERRNO":"errno_linux_to_bsd","CANCELED":"sys_pthread_canceled",
                     "BIND":"sys_bind","CONNECT":"sys_connect_nocancel",
                     "GETSOCKNAME":"sys_getsockname","GETPEERNAME":"sys_getpeername",
                     "ACCEPT":"sys_accept_nocancel","SENDTO":"sys_sendto_nocancel",
                     "RECVFROM":"sys_recvfrom_nocancel","SENDMSG":"sys_sendmsg_nocancel",
                     "RECVMSG":"sys_recvmsg_nocancel","FLAGS":"msgflags_bsd_to_linux"}
            extra=[f"-DXSIM_AF_{name}={image.symbols['_'+symbol]-image.symbols['___linux_syscall']}LL"
                   for name,symbol in helpers.items()]
        if source=="anonymous_vm":
            extra=["-mstackrealign",f'-DXSIM_VM_DEALLOCATE_MIG_DELTA={image.symbols["__kernelrpc_mach_vm_deallocate"]-image.symbols["___linux_syscall"]}LL']
            if with_sandbox: extra.append("-DXSIM_SANDBOX_BACKEND")
        if source=="filesystem":
            anchor=image.symbols["___linux_syscall"]
            extra=[f"-D{name}={image.symbols[symbol]-anchor}LL" for name,symbol in
                   (("XSIM_VCHROOT_POINTER_DELTA","_vchroot_expand"),
                    ("XSIM_ATFD_POINTER_DELTA","_atfd"),
                    ("XSIM_UNEXPAND_POINTER_DELTA","_vchroot_unexpand"),
                    ("XSIM_GETATTRLISTAT_POINTER_DELTA","_sys_getattrlistat"),
                    ("XSIM_ERRNO_POINTER_DELTA","_errno_linux_to_bsd"))]
            if with_fileport: extra.append("-DXSIM_FILEPORT_BACKEND")
        subprocess.run([compiler,*flags,*extra,"-c",str(source_directory/(source+".c")),
                        "-o",str(output)],check=True)
        objects.append(str(output))
    if watchports_server_source:
        objects += build_watchports_objects(destination/"watchports",image,watchports_server_source.resolve(),compiler)
    assembly_sources={}
    if with_anonymous_vm:
        source=source_directory/'anonymous_vm_forward.S'
        source.write_bytes((ROOT/'native/anonymous_vm_forward.S').read_bytes())
        extra=[]
        for symbol,prologue,define in (
            ('_mach_vm_map','554889e54156534883ec60','XSIM_VM_MAP_CONTINUATION_DELTA'),
            ('_mach_vm_deallocate','554889e54883ec20','XSIM_VM_DEALLOCATE_CONTINUATION_DELTA'),
            ('_sys_fork','554889e54883ec30','XSIM_VM_FORK_CONTINUATION_DELTA'),
            ('_sys_mmap','554889e54883ec40','XSIM_VM_MMAP_CONTINUATION_DELTA'),
            ('_sys_munmap','554889e54883ec20','XSIM_VM_MUNMAP_CONTINUATION_DELTA'),
            ('_mach_make_memory_entry_64','554889e54881eca0000000','XSIM_VM_MAKE_ENTRY_CONTINUATION_DELTA'),
            ('_sys_mprotect','554889e54883ec30','XSIM_VM_MPROTECT_CONTINUATION_DELTA'),
            ('_mach_vm_protect','554889e54883ec30','XSIM_VM_PROTECT_CONTINUATION_DELTA')):
            expected=bytes.fromhex(prologue);start=image.file_offset(image.symbols[symbol])
            if image.data[start:start+len(expected)]!=expected:
                raise ValueError('anonymous VM forwarding requires the checked Darling prologue: '+symbol)
            extra.append(f'-D{define}={image.symbols[symbol]+len(expected)-image.symbols["___linux_syscall"]}')
        output=destination/'anonymous_vm_forward.o'
        subprocess.run([compiler,'--target=x86_64-apple-macos11.0','-fPIC',*extra,'-c',str(source),'-o',str(output)],check=True)
        objects.append(str(output))
        assembly_sources[source.name]=hashlib.sha256(source.read_bytes()).hexdigest()
    if with_signal_redelivery:
        objects += build_sigexc_objects(destination/"signal", original, image, compiler)
    if with_workqueue:
        objects += build_kqueue_objects(destination/"kqueue",compiler,with_workloop=with_workloop,
            with_channel_rpc="kqchan_rpc" in sources)
    link_flags=["-arch","x86_64","-platform_version","macos","11.0","11.0",
                "-syslibroot",str(system_root),"-L"+str(system_root/"usr/lib/system"),
                "-L"+str(system_root/"usr/lib"),"-lsystem_kernel","-ldyld"]
    if with_work_interval or with_pthread or with_platform or with_channel or with_workqueue or with_kernel_init or with_afunix: link_flags.append("-lsystem_c")
    if with_work_interval or with_channel or with_workqueue or with_afunix: link_flags.append("-lsystem_malloc")
    if with_pthread or with_workqueue: link_flags.append("-lsystem_pthread")
    if with_platform or with_channel or with_workqueue: link_flags.append("-lsystem_platform")
    host=destination/"libxsim_kernel.dylib"
    subprocess.run([linker,"-dylib",*link_flags,"-current_version","1.0",
                    "-compatibility_version","1.0","-install_name",LIBRARY,
                    "-o",str(host),*objects],check=True)
    simulator=destination/"libxsim_kernel_sim.dylib"
    shutil.copyfile(host,simulator)
    set_platform(simulator,7)
    patched=destination/"libsystem_kernel.dylib"
    patch(original,patched,with_work_interval,with_kernel_init,with_platform,with_workqueue,with_workloop,with_bootargs,with_activity,with_proc_info,with_filesystem,with_afunix,with_signal_redelivery,with_anonymous_vm,with_fileport,with_sync_ipc_backend,with_sandbox,with_csops_status,
          with_thread_credentials=with_proc_info)
    if with_pthread or with_workqueue:
        workqueue_redirects={"__pthread_workqueue_supported":"_xsim_pthread_workqueue_supported",
                            "_pthread_workqueue_setup":"_xsim_pthread_workqueue_setup",
                            "__pthread_workqueue_addthreads":"_xsim_pthread_workqueue_addthreads",
                            "__pthread_workqueue_set_event_manager_priority":"_xsim_pthread_workqueue_set_event_manager_priority"} if with_workqueue else None
        if pthread_provider:
            shutil.copyfile(pthread_provider/"libsystem_pthread.dylib",destination/"libsystem_pthread.dylib")
            (destination/"pthread-provider-snapshot.json").write_bytes((pthread_provider/"snapshot.json").read_bytes())
        else:
            patch_provider(system_root/"usr/lib/system/libsystem_pthread.dylib",
                          destination/"libsystem_pthread.dylib",redirects=workqueue_redirects)
    if with_platform:
        patch_provider(system_root/"usr/lib/system/libsystem_platform.dylib",
                      destination/"libsystem_platform.dylib",platform_init=True)
    probes=["eventlink_lifecycle_probe","mach_msg2_probe","voucher_probe"]
    if with_work_interval: probes.append("work_interval_probe")
    if with_pthread: probes.append("pthread_compat_probe")
    if with_platform: probes += ["platform_compat_probe","platform_unfair_probe"]
    if with_filesystem: probes += ["filesystem_probe", "fileport_makefd_probe"]
    if with_fileport: probes.append("fileport_probe")
    if with_channel: probes.append("channel_probe")
    if with_workqueue: probes += ["workqueue_backend_probe","workqueue_probe","ulock_probe"]
    if with_activity: probes.append("activity_probe")
    if with_proc_info: probes.append("proc_identity_probe")
    if with_anonymous_vm: probes += ["anonymous_vm_probe","memory_entry_share_probe","memory_entry_concurrency_probe","anonymous_vm_max_rw_probe","file_private_memory_entry_probe"]
    for probe in probes:
        output=destination/(probe+".o")
        probe_extra=["-DXSIM_WORKQUEUE_INSTALLED"] if probe=="workqueue_probe" else []
        if probe=="fileport_makefd_probe" and with_fileport: probe_extra=["-DXSIM_FILEPORT_BACKEND"]
        subprocess.run([compiler,*flags,*probe_extra,"-c",str(ROOT/"native"/(probe+".c")),
                        "-o",str(output)],check=True)
        subprocess.run([linker,*link_flags,"-L"+str(destination),"-lSystem","-lxsim_kernel",
                        "-o",str(destination/probe),str(output)],check=True)
    if with_workqueue:
        build_sim_workqueue_probe(destination)
        build_sim_probe(ROOT/'native/mach_msg2_probe.c',destination,'mach_msg2_probe_sim')
        build_sim_probe(ROOT/'native/ulock_probe.c',destination,'ulock_probe_sim')
        build_sim_probe(ROOT/'native/dispatch_async_probe.c',destination,'dispatch_async_probe_sim')
    if with_workloop:
        build_sim_probe(ROOT/'native/voucher_trap_probe.c',destination,'voucher_trap_probe_sim',
                        ('-DXSIM_VOUCHER_TRAP_INSTALLED',))
    if with_bootargs:
        build_sim_probe(ROOT/'native/bootargs_registry_probe.c',destination,'bootargs_registry_probe_sim')
    if with_activity:
        build_sim_probe(ROOT/'native/activity_probe.c',destination,'activity_probe_sim',('-DXSIM_ACTIVITY_SIMULATOR',))
    if with_proc_info:
        build_sim_probe(ROOT/'native/proc_identity_probe.c',destination,'proc_identity_probe_sim')
    if with_filesystem:
        build_sim_probe(ROOT/'native/fileport_makefd_probe.c',destination,'fileport_makefd_probe_sim',
                        ('-DXSIM_FILEPORT_BACKEND',) if with_fileport else ())
    if with_fileport:
        build_sim_probe(ROOT/'native/fileport_probe.c',destination,'fileport_probe_sim',('-DXSIM_FILEPORT_XPC_PIPE',))
    if with_anonymous_vm:
        build_sim_probe(ROOT/'native/anonymous_vm_probe.c',destination,'anonymous_vm_probe_sim')
        build_sim_probe(ROOT/'native/memory_entry_share_probe.c',destination,'memory_entry_share_probe_sim')
        build_sim_probe(ROOT/'native/memory_entry_concurrency_probe.c',destination,'memory_entry_concurrency_probe_sim')
        build_sim_probe(ROOT/'native/file_private_memory_entry_probe.c',destination,'file_private_memory_entry_probe_sim')
        build_sim_probe(ROOT/'native/anonymous_vm_max_rw_probe.c',destination,'anonymous_vm_max_rw_probe_sim')
        build_sim_probe(ROOT/'native/firehose_os_log_probe.c',destination,'firehose_os_log_probe_sim')
    artifacts=[host,simulator,patched,*[destination/name for name in probes]]
    if with_workqueue: artifacts += [destination/name for name in ("workqueue_probe_sim","mach_msg2_probe_sim","ulock_probe_sim","dispatch_async_probe_sim")]
    if with_workloop: artifacts.append(destination/'voucher_trap_probe_sim')
    if with_bootargs: artifacts.append(destination/'bootargs_registry_probe_sim')
    if with_activity: artifacts.append(destination/'activity_probe_sim')
    if with_proc_info: artifacts.append(destination/'proc_identity_probe_sim')
    if with_filesystem: artifacts.append(destination/'fileport_makefd_probe_sim')
    if with_fileport: artifacts.append(destination/'fileport_probe_sim')
    if with_anonymous_vm: artifacts += [destination/'anonymous_vm_probe_sim',destination/'memory_entry_share_probe_sim',destination/'memory_entry_concurrency_probe_sim',destination/'file_private_memory_entry_probe_sim',destination/'anonymous_vm_max_rw_probe_sim',destination/'firehose_os_log_probe_sim']
    if with_pthread or with_workqueue: artifacts.append(destination/"libsystem_pthread.dylib")
    if with_platform: artifacts.append(destination/"libsystem_platform.dylib")
    report={"architecture":"x86_64","system_root":str(system_root),
            "original_kernel_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
            "voucher_pointer_delta":delta,"work_interval_overrides":with_work_interval,
            "pthread_compatibility":with_pthread,
            "pthread_provider":str(pthread_provider) if pthread_provider else None,
            "pthread_provider_snapshot_sha256":hashlib.sha256((pthread_provider/"snapshot.json").read_bytes()).hexdigest() if pthread_provider else None,
            "platform_compatibility":with_platform,
            "filesystem_compatibility":with_filesystem,
            "afunix_prefix_alias":with_afunix,
            "fileport_backend":with_fileport,
            "signal_default_redelivery":with_signal_redelivery,
            "channel_attributes":with_channel,
            "kernel_callback_translation":with_kernel_init,
            "spawnattr_compatibility":with_kernel_init,
            "spawnattr_trace":spawnattr_trace,
            "watchports_server_source":str(watchports_server_source) if watchports_server_source else None,
            "scheduler_promotion":"none (prioritize_launch=0 equivalent)" if watchports_server_source else None,
            "workqueue_compatibility":with_workqueue,
            "workloop_compatibility":with_workloop,
            "sync_ipc_validation":with_sync_ipc_validation,
            "sync_ipc_backend":with_sync_ipc_backend,
            "sandbox_none_backend":with_sandbox,
            "csops_status_backend":with_csops_status,
            "bootargs_compatibility":with_bootargs,
            "activity_id_transport":with_activity,
            "proc_identity_transport":with_proc_info,
            "anonymous_self_vm":with_anonymous_vm,
            "assembly_sources":assembly_sources,
            "artifacts":{path.name:{"path":str(path),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
                         for path in artifacts},
            "sources":{source:hashlib.sha256((source_directory/(source+".c")).read_bytes()).hexdigest()
                       for source in sources},
            "source_directory":str(source_directory),
            "headers":{path.name:hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in source_directory.glob("*.h")}}
    (destination/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-root",type=Path,default=Path(".cache/darling-root/usr/libexec/darling"))
    parser.add_argument("--destination",type=Path,default=Path(".cache/native-kernel"))
    parser.add_argument("--with-work-interval",action="store_true")
    parser.add_argument("--with-pthread",action="store_true")
    parser.add_argument("--pthread-provider",type=Path)
    parser.add_argument("--with-platform",action="store_true")
    parser.add_argument("--with-filesystem",action="store_true")
    parser.add_argument("--with-afunix",action="store_true")
    parser.add_argument("--with-signal-redelivery",action="store_true")
    parser.add_argument("--with-channel",action="store_true")
    parser.add_argument("--with-kernel-init",action="store_true")
    parser.add_argument("--spawnattr-trace",action="store_true",help="Retired option; inherited-stderr tracing is rejected")
    parser.add_argument("--watchports-server-source",type=Path)
    parser.add_argument("--with-workqueue",action="store_true")
    parser.add_argument("--with-workloop",action="store_true")
    parser.add_argument("--with-bootargs",action="store_true")
    parser.add_argument("--with-activity",action="store_true")
    parser.add_argument("--with-proc-info",action="store_true")
    parser.add_argument("--with-anonymous-vm",action="store_true")
    parser.add_argument("--with-fileport",action="store_true")
    parser.add_argument("--with-sync-ipc-validation",action="store_true",help="Validate actual IPC rights/chains; active-chain attachment remains unsupported")
    parser.add_argument("--with-sync-ipc-backend",action="store_true",help="Bounded current-servicer IPC attachment with serialized priority-change admission")
    parser.add_argument("--with-csops-status",action="store_true",help="Authenticated current-main production-Apple STATUS only")
    parser.add_argument("--with-sandbox",action="store_true",help="Actual no-profile self queries and delegated fork state")
    parser.add_argument("--compiler",default="clang-19")
    parser.add_argument("--linker",default="ld64.lld")
    parser.add_argument("--signal-current-library", type=Path, help="Signal-only delta on measured accepted client")
    args=parser.parse_args()
    if args.signal_current_library:
        other = [name for name, value in vars(args).items() if value and name.startswith("with_") and name != "with_signal_redelivery"]
        if not args.with_signal_redelivery or other or args.watchports_server_source or args.pthread_provider or args.spawnattr_trace:
            parser.error("current signal delta requires --with-signal-redelivery and no other feature options")
        print(json.dumps(build_current_signal(args.system_root, args.destination, args.signal_current_library, args.compiler, args.linker), indent=2))
        raise SystemExit(0)
    build(args.system_root,args.destination,args.with_work_interval,args.compiler,args.linker,
          args.with_pthread,args.with_platform,args.with_filesystem,args.with_channel,args.with_kernel_init,args.with_workqueue,args.with_workloop,args.with_bootargs,args.with_activity,args.with_proc_info,args.spawnattr_trace,args.watchports_server_source,args.with_afunix,args.pthread_provider,args.with_signal_redelivery,args.with_anonymous_vm,args.with_fileport,args.with_sync_ipc_validation,args.with_sync_ipc_backend,args.with_sandbox,args.with_csops_status)
