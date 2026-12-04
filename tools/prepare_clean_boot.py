"""Prepare the clean boot tree, with all executable providers from one receipt."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
from tools.build_xsim import sha
from tools.metal_host_config import DEFAULT_METAL_TARGET_PROG, verify_metal_snapshot
from tools.prepare_simulator_bootstrap import prepare, regenerate_exception_logging, resolve_runtime_job_plist
from tools.prepare_display_secondboot import fix_overlay_root, FIXED_OVERLAY

BASE=Path('/mnt/DATA/xsim-linux-cache')
RT=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
PROFILE=BASE/'apple-system26/Library/Developer/CoreSimulator/Profiles/DeviceTypes/iPhone 17e.simdevicetype/Contents/Resources/profile.plist'
CS=BASE/'apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A'
DATA=BASE/'display-settings-progress-20261110-r28-a/data-snapshots/shutdown'


# afunix.c currently expands /tmp through its symlink before choosing /v.
# launchd/src/ipc.c uses launchd-%u.XXXXXX/sock; budget five PID digits.
LAUNCHD_SOCKET_SUFFIX = '/private/tmp/launchd-99999.XXXXXX/sock'
MAX_PREFIX_BYTES = 103 - len(LAUNCHD_SOCKET_SUFFIX.encode())


def validate_prefix(prefix):
    length = len(os.fsencode(Path(prefix).resolve()))
    if length > MAX_PREFIX_BYTES:
        raise ValueError(
            f'prefix path is {length} bytes; limit is {MAX_PREFIX_BYTES} bytes '
            f'for launchd socket {LAUNCHD_SOCKET_SUFFIX} (103-byte expanded limit)'
        )


def resolve_metal_snapshot(output, enable_metal=True, metal_snapshot=None, require_metal=False):
    if not enable_metal:
        return None
    if metal_snapshot is not None:
        return Path(metal_snapshot)
    env_snap = os.environ.get('XSIM_METAL_HOST_SNAPSHOT')
    if env_snap:
        return Path(env_snap)
    candidate = Path(output) / 'metal-host'
    if candidate.exists() or candidate.is_symlink():
        return candidate
    if require_metal:
        raise FileNotFoundError(
            f'Metal requested (--metal) but no frozen Metal host snapshot found (checked XSIM_METAL_HOST_SNAPSHOT and {candidate})'
        )
    return None


def prepare_tree(output, root, resume=False, *, enable_metal=True, metal_snapshot=None, metal_target_prog=None, require_metal=False, extra_original_jobs=()):
    output,root=Path(output),Path(root)
    validate_prefix(root / "prefix")
    if not resume and root.exists():
        raise FileExistsError(root)
    metal_snap = resolve_metal_snapshot(output, enable_metal=enable_metal, metal_snapshot=metal_snapshot, require_metal=require_metal)
    target_prog = None
    if metal_snap is not None:
        verify_metal_snapshot(metal_snap)
        metal_snap = metal_snap.resolve()
        target_prog = metal_target_prog if metal_target_prog is not None else (os.environ.get('XSIM_METAL_HOST_TARGET_PROG') or DEFAULT_METAL_TARGET_PROG)
    root.mkdir(exist_ok=resume)
    prefix=root/'prefix'
    # A newly installed provider set gets a new prefix; initialise via its stock layout.
    # Leave it absent so Darling runs setupPrefix and creates account databases.
    for name in ('device','ui-device'):
        if not (resume and (root/name).is_dir()):
            subprocess.run(['cp','-a','--reflink=auto',DATA/name,root/name],check=True)
    overlay=root/'overlay';overlay.mkdir(exist_ok=resume)
    expand_dirs={(),('usr',),('usr','lib'),('usr','lib','system')}
    def mirror(src,dst,rel=()):
        dst.mkdir(exist_ok=True)
        for p in src.iterdir():
            q=dst/p.name
            sub=(*rel,p.name)
            if p.is_dir() and not p.is_symlink() and sub in expand_dirs:
                mirror(p,q,sub)
            elif sub==('Applications',) and p.is_dir() and not p.is_symlink():
                q.mkdir(exist_ok=True)
            else:
                target='/Volumes/SystemRoot'+str(p)
                if resume and q.is_symlink():
                    if str(q.readlink()) != target:raise ValueError('overlay link differs: '+str(q))
                elif resume and q.is_file() and not q.is_symlink():
                    pass
                else:q.symlink_to(target)
        if rel==():
            (dst/'Applications').mkdir(exist_ok=True)
    mirror(RT,overlay)
    provider=output/'provider'
    manifest=json.loads((provider/'snapshot.json').read_text())
    files={}
    for name,digest in manifest['files'].items():
        if name.endswith('_sim.dylib') or name=='libsystem_sim_kernel.dylib':
            target=overlay/'usr/lib/system'/name.replace('_sim.dylib','.dylib') if name!='libsystem_sim_kernel.dylib' else overlay/'usr/lib/system'/name
        else:
            target=Path('/usr/bin/darlingserver') if name=='darlingserver' else Path('/usr/libexec/darling/usr/libexec/darling/mldr') if name=='mldr' else Path('/usr/libexec/darling/sbin/launchd') if name=='host-launchd' else Path('/usr/libexec/darling/usr/lib/dyld') if name=='dyld' else Path('/usr/libexec/darling/usr/lib/system')/name
        assert sha(provider/name)==digest
        target.unlink(missing_ok=True);shutil.copyfile(provider/name,target);target.chmod(0o555 if name in ('darlingserver','mldr','dyld','host-launchd') else 0o444)
        files[name]=dict(snapshot=str(provider/name),source=str(provider/name),installed_path=str(target),sha256=digest)
    bridge=output/'host-kit/bridge'
    inject_paths=['/Volumes/SystemRoot'+str(bridge/n) for n in ('XsimXPCShmemSim.dylib','XsimIOSurfaceHostSim.dylib','XsimHIDHostSim.dylib','XsimRuntimeHostInitSim.dylib','XsimCASoftwareSim.dylib')]
    if metal_snap is not None:
        inject_paths.append('/Volumes/SystemRoot'+str(metal_snap/'XsimMetalHostSim.dylib'))
    inject=':'.join(inject_paths)
    service=('com.apple.notifyd','com.apple.cfprefsd.xpc.daemon','com.apple.cfprefsd.xpc.daemon.system','com.apple.containermanagerd.system','com.apple.containermanagerd','com.apple.lsd','com.apple.diagnosticd','com.apple.mobile.installd','com.apple.systemstatusd','com.apple.iconservices.iconservicesagent')
    quiet_os_log = os.environ.get('XSIM_QUIET_OS_LOG') == '1'
    overlay_darwin_root='/Volumes/SystemRoot'+str(overlay)
    for dirname,data,labels in (('configuration','device',service),('ui-configuration','ui-device',('com.apple.runningboardd','com.apple.backboardd','com.apple.SpringBoard'))):
        child_env={'DYLD_INSERT_LIBRARIES':inject,'XSIM_RUNTIME_HOST_INIT':'0' if data=='device' else '1','XSIM_IOSURFACE_HOST_BRIDGE':'1','XSIM_CA_SOFTWARE_RENDERER':'1'}
        if metal_snap is not None:
            child_env['XSIM_METAL_HOST_BRIDGE']='1'
            if target_prog:
                child_env['XSIM_METAL_HOST_TARGET_PROG']=target_prog
        generated=prepare(RT,root/data,overlay_darwin_root,str(prefix),os.environ.get('XSIM_DISPLAY_CONTAINER', 'xsim-clean-boot'),'43b7326b-fa62-45de-8bdf-7836e1d245ca','ui','/home/sal',framebuffer_framework='/Volumes/SystemRoot'+str(CS/'Resources/Platforms/iphoneos/Library/PrivateFrameworks/SimFramebuffer.framework/SimFramebuffer'),hid_system_manager='/Volumes/SystemRoot'+str(CS/'Resources/Platforms/iphoneos/Library/Frameworks/SimulatorHID.framework'),device_type_profile=PROFILE,device_name='iPhone 17e',job_labels=labels,container_user='root',child_environment=child_env)
        config=root/dirname
        regenerate_exception_logging(Path(generated['configuration']),config,str(prefix),'/Volumes/SystemRoot'+str(root/('logs' if data=='device' else 'ui-logs')),log_all_jobs=True,mirror_os_log=not quiet_os_log)
        for p in config.rglob('*'):
            if p.suffix=='.plist' and p.is_file():
                v=plistlib.loads(p.read_bytes())
                def stable(v):
                    if isinstance(v,dict):return {k:overlay_darwin_root if k=='SIMULATOR_ROOT' else stable(x) for k,x in v.items()}
                    if isinstance(v,list):return [stable(x) for x in v]
                    return v
                v=stable(v)
                if p.name=='parent-job.plist':
                    v['ProgramArguments'].insert(0,'/Volumes/SystemRoot'+str(output/'helpers/bootstrap-numeric-exec'))
                    v['EnvironmentVariables']['DYLD_INSERT_LIBRARIES']='/Volumes/SystemRoot'+str(output/'display/spawn/XsimBootstrapSpawn.dylib')
                p.write_bytes(plistlib.dumps(v,sort_keys=False))
        envp=config/'environment.json';env=json.loads(envp.read_text());env['SIMULATOR_ROOT']=overlay_darwin_root;envp.write_text(json.dumps(env,indent=2))
        mpath=config/'manifest.json';m=json.loads(mpath.read_text())
        m['runtime_applications']=dict(kind='read-only-directory-bind',options=['bind','ro'],source=str(RT/'Applications'),target=str(overlay/'Applications'))
        m['launch_helper_snapshot']=dict(path=str(output/'helpers'),sha256=sha(output/'helpers/snapshot.json'))
        m['generated_files']={n:sha(config/n) for n in m['generated_files']}
        mpath.write_text(json.dumps(m,indent=2))
    # Rebase bootstrap's Self environment as well as Child, and remove the
    # generator's superseded nested configuration before the measured run.
    for dirname in ('configuration','ui-configuration'):
        config=root/dirname
        bp=config/'launchd_bootstrap.plist';v=plistlib.loads(bp.read_bytes())
        env=json.loads((config/'environment.json').read_text())
        v['Bootstrap']['Self'].update(env)
        # launchd-wide defaults override per-job values. Each UI job selects
        # initialization itself; the global value must not disable it.
        v['Bootstrap']['Child'].pop('XSIM_RUNTIME_HOST_INIT', None)
        if metal_snap is not None:
            v['Bootstrap']['Child'].pop('XSIM_CA_SOFTWARE_RENDERER', None)
        bp.write_bytes(plistlib.dumps(v,sort_keys=False))
        shutil.rmtree(root/('device' if dirname=='configuration' else 'ui-device')/'ui')
    if metal_snap is not None:
        bb_path=root/'ui-configuration/jobs/com.apple.backboardd.plist'
        bb=plistlib.loads(bb_path.read_bytes())
        bb.setdefault('EnvironmentVariables',{})['XSIM_CA_SOFTWARE_RENDERER']='0'
        bb_path.write_bytes(plistlib.dumps(bb,sort_keys=False))
    # Original jobs are explicitly shipped unchanged via relative symlinks across LaunchDaemons and LaunchAngels.
    default_originals=('com.apple.systemstatusd','com.apple.iconservices.iconservicesagent')
    original_labels=list(default_originals)
    for label in (extra_original_jobs or ()):
        if label not in original_labels:
            original_labels.append(label)
    extra_manifest_entries=[]
    for label in original_labels:
        source=resolve_runtime_job_plist(RT,label)
        p=root/'configuration/jobs'/(label+'.plist')
        p.unlink(missing_ok=True)
        p.symlink_to(os.path.relpath(source,p.parent))
        if label not in default_originals:
            extra_manifest_entries.append((label,source,f'jobs/{label}.plist',p))
    for dirname in ('configuration','ui-configuration'):
        cdir=root/dirname
        mpath=cdir/'manifest.json';m=json.loads(mpath.read_text())
        if dirname=='configuration' and extra_manifest_entries:
            for label,source,rel,link_path in extra_manifest_entries:
                digest=sha(link_path)
                m['generated_files'][rel]=digest
                m.setdefault('source_files',[]).append(dict(runtime_path=str(source.relative_to(RT)),sha256=digest,label=label,changed_fields=[],symlink=os.readlink(link_path)))
        m['generated_files']={n:sha(cdir/n) for n in m['generated_files']}
        mpath.write_text(json.dumps(m,indent=2))
    fix_overlay_root(root)
    for n in ('logs','ui-logs'):(root/n).mkdir(exist_ok=True)
    report=dict(files=files,overlay=str(overlay),prefix=str(prefix))
    (root/'installed-report.json').write_text(json.dumps(report,indent=2))
    (root/'receiving.json').write_text(json.dumps(dict(provider_sha256=sha(provider/'snapshot.json'))))
    composition=dict(prefix=str(prefix),data_source=str(DATA))
    if metal_snap is not None:
        composition['metal']=dict(snapshot=str(metal_snap),snapshot_sha256=sha(metal_snap/'snapshot.json'),target_prog=target_prog)
    (root/'composition.json').write_text(json.dumps(composition,indent=2))
    (root/'server-log-level').write_text('warning\n')
    # --help initializes account files through Darling without starting its server.
    subprocess.run(['env', 'DPREFIX='+str(prefix), 'darling', '--help'], check=True)
    from tools.clean_prefix_accounts import add_account
    account = add_account(prefix)
    (root/'host-account.json').write_text(json.dumps(account, indent=2))
    subprocess.run(['chown','-R','1000:1000',root],check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('root', type=Path)
    parser.add_argument('--resume', action='store_true')
    metal_group = parser.add_mutually_exclusive_group()
    metal_group.add_argument('--metal', action='store_true')
    metal_group.add_argument('--no-metal', action='store_true')
    parser.add_argument('--metal-snapshot', type=Path, default=None)
    parser.add_argument('--metal-target-prog', default=None)
    args = parser.parse_args(argv)
    if args.no_metal:
        enable_metal = False
        require_metal = False
    elif args.metal:
        enable_metal = True
        require_metal = True
    else:
        enable_metal = os.environ.get('XSIM_METAL_ENABLE') != '0'
        require_metal = False
    prepare_tree(
        args.output,
        args.root,
        resume=args.resume,
        enable_metal=enable_metal,
        metal_snapshot=args.metal_snapshot,
        metal_target_prog=args.metal_target_prog,
        require_metal=require_metal,
    )


if __name__=='__main__':
    main()
