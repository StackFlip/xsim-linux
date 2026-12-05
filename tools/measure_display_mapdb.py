"""Receive frozen lsd prerequisites and measure them in the display composition."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.display_container import container_name
from tools import run_display_owned_server as owner
from tools import measure_bootstrap_springboard_mapdb as observer
from tools.prepare_simulator_bootstrap import resolve_runtime_job_plist
from tools.receive_bootstrap_stat_family import verify

BASE = Path(os.environ.get('XSIM_FILESYSTEM_ROOT', '/mnt/DATA/xsim-linux-cache'))
ROOT = BASE/'display-lsd-mapdb-served-20261102-r1'
PREFIX = BASE/'display-mapdb-v84-prefix'
REPO = Path(__file__).resolve().parents[1]
RT = Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
D = ['docker','exec','--user','root',container_name()]
V84 = BASE/'native-sandbox-file-read-v84/snapshot-r2'
VPIN = '1c4859bba3ae1e97c1cc732b5d490380258a6f2d8ae006a6745cc7e06b20e734'
STAT = BASE/'native-stat-family-device-v1/snapshot'
SPIN = '66527e47a87c62b2dd9e9225daa41e5db7330862d6fb072a135c413aa220d9af'
MIGRATION_COMPLETE_MODE = os.environ.get('XSIM_MIGRATION_COMPLETE_R6') == '1'
DATAMIGRATION_MODE = os.environ.get('XSIM_DATAMIGRATION_R5') == '1' or MIGRATION_COMPLETE_MODE
V86_MODE = os.environ.get('XSIM_CATALOG_V86') == '1' or DATAMIGRATION_MODE
V85_MODE = os.environ.get('XSIM_MAPDB_V85') == '1' or V86_MODE
if V85_MODE:
    ROOT = BASE/'display-mapdb-store-mapped-20261103-r2'
    PREFIX = BASE/'display-mapdb-v85-prefix'
    V84 = BASE/'native-memory-entry-file-v85/snapshot-r2'
    VPIN = '784fbf91daa273d9ce76c1f6116ce57243d95c30bc4ebaf345d5d916c2433aba'
    D += ['env','XSIM_MAPDB_V85=1']

if V86_MODE:
    ROOT = BASE/'display-catalog-populated-20261103-r3'
    PREFIX = BASE/'display-catalog-v86-prefix'
    V84 = BASE/'native-catalog-bulk-v86/snapshot'
    VPIN = 'bbbbf3c254f1434ad6d8a83c8820df76eb3e1c4139a7ae25304a61d6521c305c'
    D += ['XSIM_CATALOG_V86=1']


ENUMERATION_MODE = os.environ.get('XSIM_ENUMERATION_R4') == '1' or DATAMIGRATION_MODE
if ENUMERATION_MODE:
    assert V86_MODE
    ROOT = BASE/'display-springboard-enumeration-20261103-r4'
    D += ['XSIM_ENUMERATION_R4=1']

if DATAMIGRATION_MODE:
    ROOT = BASE/'display-datamigration-checkin-20261103-r5'
    PREFIX = BASE/'display-datamigration-v87-prefix'
    V84 = BASE/'native-store-replace-v87/snapshot-r2'
    VPIN = 'd4d19675f25b19f20a05c45e7ecd652ccac557cbd3de6a19c3a169c499658366'
    D += ['XSIM_DATAMIGRATION_R5=1']

if MIGRATION_COMPLETE_MODE:
    ROOT = BASE/'display-migration-complete-20261103-r6'
    D += ['XSIM_MIGRATION_COMPLETE_R6=1']

SERVICE_LABELS=('com.apple.notifyd','com.apple.cfprefsd.xpc.daemon','com.apple.cfprefsd.xpc.daemon.system','com.apple.containermanagerd.system','com.apple.containermanagerd','com.apple.lsd','com.apple.diagnosticd')
if MIGRATION_COMPLETE_MODE:
    SERVICE_LABELS += ('com.apple.mobile.installd',)

UI_LABELS=('com.apple.runningboardd','com.apple.backboardd','com.apple.SpringBoard')
ORIGINAL_SERVICE_LABELS = ()


def validate_composition():
    for config,labels in ((ROOT/'configuration',SERVICE_LABELS),(ROOT/'ui-configuration',UI_LABELS)):
        assert {p.stem for p in (config/'jobs').glob('*.plist')}==set(labels)
        manifest=json.loads((config/'manifest.json').read_text())
        for name,digest in manifest['generated_files'].items():assert sha(config/name)==digest,name
        for p in config.rglob('*'):
            if p.is_file():assert b'OS_ACTIVITY_DT_MODE' not in p.read_bytes(),str(p)
        for label in labels:
            if label in ORIGINAL_SERVICE_LABELS:
                path = config/'jobs'/(label+'.plist')
                original = resolve_runtime_job_plist(manifest['runtime_root'], label)
                assert path.is_symlink() and not path.readlink().is_absolute()
                assert path.resolve() == original.resolve()
                assert sha(path) == sha(original)
                continue
            env=plistlib.loads((config/'jobs'/(label+'.plist')).read_bytes())['EnvironmentVariables']
            if os.environ.get('XSIM_QUIET_OS_LOG') != '1':
                assert env['ACTIVITY_LOG_STDERR']=='1'
            assert env['DYLD_INSERT_LIBRARIES']
            assert env['XSIM_RUNTIME_HOST_INIT']==('0' if config.name=='configuration' else '1')


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value,indent=2)+'\n')


def command(label, argv, timeout=120, check=True):
    start=time.time()
    p=None;failure=None
    with (ROOT/(label+'.stdout')).open('wb') as out,(ROOT/(label+'.stderr')).open('wb') as err:
        try:p=subprocess.run(list(map(str,argv)),stdout=out,stderr=err,timeout=timeout)
        except BaseException as error:failure=error
    save(ROOT/(label+'.json'),dict(command=list(map(str,argv)),exit_code=p.returncode if p is not None else None,started_unix=start,finished_unix=time.time(),elapsed_seconds=time.time()-start,error=repr(failure) if failure else None,timeout_seconds=timeout))
    if failure is not None:raise failure
    if check and p.returncode:raise RuntimeError((label,p.returncode))
    return p.returncode


def relocate(value, replacements):
    if isinstance(value,str):
        for old,new in replacements:value=value.replace(str(old),str(new))
        return value
    if isinstance(value,list):return [relocate(v,replacements) for v in value]
    if isinstance(value,dict):return {k:relocate(v,replacements) for k,v in value.items()}
    return value


def prepare_enumeration():
    """Restage jobs on the cold v86 prefix without changing providers."""
    assert ENUMERATION_MODE
    ROOT.mkdir(exist_ok=True)
    old=BASE/'display-catalog-populated-20261103-r3'
    command('cold-census',D+['pgrep','-af','^darlingserver '],check=False)
    assert not (ROOT/'cold-census.stdout').read_bytes()
    assert PREFIX.is_dir() and not (ROOT/'overlay').exists()
    (ROOT/'overlay').symlink_to(Path('..')/old.name/'overlay',target_is_directory=True)
    for name in ('installed-report.json','receiving.json'):
        shutil.copyfile(old/name,ROOT/name)
    for name in ('.init.pid','.darlingserver.sock'):
        command('clear-cold-'+name,D+['rm','-f',PREFIX/name])
    command('generate',D+['python3',REPO/'tools/measure_display_mapdb.py','generate'])


def prepare():
    ROOT.mkdir(exist_ok=True)
    v=verify(V84,VPIN);s=verify(STAT,SPIN)
    receipt=json.loads((STAT/'installation-receipt.json').read_text())
    bootstrap=json.loads((BASE/'bootstrap-sandbox-v84-receiving-20261102-r5/prepared/candidate-state.json').read_text())
    assert all(receipt['provider_sha256'][n]==bootstrap['providers'][n] for n in ('libsystem_kernel.dylib','libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib'))
    command('cold-census',D+['pgrep','-af','^darlingserver '],check=False)
    assert (ROOT/'cold-census.stdout').read_bytes()==b''
    assert not PREFIX.exists() and not (ROOT/'overlay').exists()
    # Exclude historical backend logs, preserve cold filesystem metadata.
    code="""import subprocess,pathlib,sys
src,dst=sys.argv[1:];pathlib.Path(dst).mkdir()
p=subprocess.Popen(['tar','-C',src,'--exclude=./private/var/log/*','-cf','-','.'],stdout=subprocess.PIPE)
r=subprocess.run(['tar','-C',dst,'-xpf','-'],stdin=p.stdout);p.stdout.close();assert p.wait()==0 and r.returncode==0
for p in pathlib.Path(dst).iterdir():
 if p.name.startswith('.init.pid') or p.name=='.darlingserver.sock':p.unlink(missing_ok=True)
"""
    command('clone-prefix',D+['python3','-c',code,BASE/'display-l10-prefix',PREFIX])
    command('clone-overlay',D+['cp','-a','--reflink=always',BASE/'display-lsd-r10-overlay',ROOT/'overlay'])
    # Relativize existing Apple symlinks without writing any target.
    code="""import pathlib,os,sys
old,new=map(pathlib.Path,sys.argv[1:])
for p in old.rglob('*'):
 if p.is_symlink():
  dst=new/p.relative_to(old);target=os.path.normpath(str(p.parent/os.readlink(p)));dst.unlink();dst.symlink_to(os.path.relpath(target,dst.parent))
"""
    command('overlay-links',D+['python3','-c',code,BASE/'display-lsd-r10-overlay',ROOT/'overlay'])
    report=json.loads((BASE/'display-lsd-r10/provider/snapshot.json').read_text())
    for name in ('libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'):
        report['files'][name]=dict(snapshot=str(STAT/name),sha256=sha(STAT/name),installed_path=('/usr/libexec/darling/usr/lib/system/libxsim_kernel_base.dylib' if name=='libxsim_kernel_base.dylib' else str(ROOT/'overlay/usr/lib/system/libxsim_kernel_base.dylib')))
    provider=ROOT/'provider';provider.mkdir()
    for n,row in report['files'].items():
        src=Path(row['snapshot'])
        if V85_MODE and n in v['files']:src=V84/n
        elif n=='darlingserver':src=V84/'production/darlingserver'
        elif n in ('libsystem_kernel.dylib','libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib','libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'):src=STAT/n
        expected=v['files'][n] if src==V84/n else v['files']['production/darlingserver'] if n=='darlingserver' else s['files'][n] if src==STAT/n else row['sha256']
        assert sha(src)==expected and not src.stat().st_mode & 0o222,str(src)
        shutil.copy2(src,provider/n);(provider/n).chmod(0o555)
        row.update(snapshot=str(provider/n),sha256=sha(provider/n))
    # Freeze the complete received composition, independently from the sender seals.
    save(provider/'snapshot.json',dict(files={p.name:sha(p) for p in provider.iterdir()}))
    (provider/'snapshot.json').chmod(0o444);provider.chmod(0o555)
    for n in ('libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib','libxsim_kernel_base_sim.dylib'):
        dest=ROOT/'overlay/usr/lib/system'/('libxsim_kernel.dylib' if n=='libxsim_kernel_sim.dylib' else 'libxsim_kernel_base.dylib' if n=='libxsim_kernel_base_sim.dylib' else n)
        command('overlay-'+n,D+['cp','--remove-destination',provider/n,dest])
    report=relocate(report,[(BASE/'display-l10-prefix',PREFIX),(BASE/'display-lsd-r10-overlay',ROOT/'overlay')])
    save(ROOT/'installed-report.json',report)
    save(ROOT/'receiving.json',dict(verdict='ACCEPT',v84_sha256=VPIN,stat_sha256=SPIN,payloads=[len(v['files']),len(s['files'])],bootstrap_hash_match=True,prefix=str(PREFIX),provider_sha256=sha(provider/'snapshot.json'),installed={n:r['sha256'] for n,r in report['files'].items()}))
    command('generate',D+['python3',REPO/'tools/measure_display_mapdb.py','generate'])


def generate():
    from tools.prepare_simulator_bootstrap import regenerate_exception_logging, prepare_logging_directories
    from tools.prepare_simulator_bootstrap import prepare
    old=BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration'
    original=json.loads((old/'manifest.json').read_text())
    env=json.loads((old/'environment.json').read_text())
    command('clone-data',['cp','-a','--reflink=always',old.parent/'device',ROOT/'device'])
    generated=prepare(RT,ROOT/'device','/Volumes/SystemRoot'+str(ROOT/'overlay'),str(PREFIX),container_name(),original['device_udid'],'ui',env['SIMULATOR_HOST_HOME'],job_labels=tuple(x for x in SERVICE_LABELS if x != "com.apple.mobile.installd"),
        framebuffer_framework=env['SIMULATOR_FRAMEBUFFER_FRAMEWORK'],hid_system_manager=env['SIMULATOR_HID_SYSTEM_MANAGER'],
        device_type_profile=Path(env['SIMULATOR_CAPABILITIES'].removeprefix('/Volumes/SystemRoot')).with_name('profile.plist'),
        device_name=env['SIMULATOR_DEVICE_NAME'],container_user='root',child_environment={**{k:env[k] for k in ('DYLD_INSERT_LIBRARIES','XSIM_RUNTIME_HOST_INIT','XSIM_IOSURFACE_HOST_BRIDGE','XSIM_CA_SOFTWARE_RENDERER')},'XSIM_RUNTIME_HOST_INIT':'0'})
    fresh=Path(generated['configuration'])
    # Retain the measured numeric parent wrapper and parent-only spawn adapter.
    parent=plistlib.loads((old/'parent-job.plist').read_bytes())
    parent=relocate(parent,[(old,fresh),(old.parent/'device',ROOT/'device'),(BASE/'display-lsd-r10-overlay',ROOT/'overlay')])
    (fresh/'parent-job.plist').write_bytes(plistlib.dumps(parent,sort_keys=False))
    fm=json.loads((fresh/'manifest.json').read_text());fm['generated_files']['parent-job.plist']=sha(fresh/'parent-job.plist');save(fresh/'manifest.json',fm)
    config=ROOT/'configuration'
    regenerate_exception_logging(fresh,config,str(PREFIX),'/Volumes/SystemRoot'+str(ROOT/'logs'),added_job_labels=(),log_all_jobs=True,mirror_os_log=True)
    (ROOT/'logs').mkdir()
    prepare_logging_directories(ROOT/'device/data')
    # Runtime UI jobs are generated separately by the established current generator.
    from tools.run_display_ls_client import prepare_ui_after_seeding
    prepare_ui_after_seeding(config,ROOT,RT)
    m=json.loads((config/'manifest.json').read_text())
    m['generated_files']={n:sha(config/n) for n in m['generated_files']}
    save(config/'manifest.json',m)
    assert not any(b'OS_ACTIVITY_DT_MODE' in p.read_bytes() for p in config.rglob('*') if p.is_file())
    if MIGRATION_COMPLETE_MODE:
        from tools.prepare_simulator_bootstrap import regenerate_installd_service, prepare_installd_directories
        before = ROOT/'configuration-before-installd'
        config.rename(before)
        regenerate_installd_service(before, config)
        prepare_installd_directories(ROOT/'device/data')
    patch_composition()
    if V86_MODE:prepare_catalog()
    validate_composition()


def prepare_catalog():
    from tools.prepare_native_overlay import prepare_applications_directory
    from tools.prepare_simulator_bootstrap import regenerate_applications_scan
    if ENUMERATION_MODE:
        from tools.prepare_native_overlay import prepare_applications_bind
        bind=prepare_applications_bind(RT,(ROOT/'overlay').resolve(),RT)
        entries={}
    else:
        bind=None
        entries=prepare_applications_directory(RT,ROOT/'overlay',RT)
    for name in ('configuration','ui-configuration'):
        config=ROOT/name
        backup=ROOT/(name+'-before-applications')
        config.rename(backup)
        regenerate_applications_scan(backup,config,entries,directory_bind=bind)
    patch_composition()
    validate_composition()


def prepare_replay():
    """Preserve attempt one and restore the accepted display adapter environment."""
    env=json.loads((BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration/environment.json').read_text())
    injection=env['DYLD_INSERT_LIBRARIES']
    code="""from pathlib import Path
import shutil
r=Path('/mnt/DATA/xsim-linux-cache/display-lsd-mapdb-served-20261102-r1');a=r/'attempt1';a.mkdir()
keep={'attempt1','overlay','device','configuration','ui-configuration','ui-device','provider','provider-complete','receiving.json','installed-report.json','composition.json','server-preflight-refusal'}
for p in list(r.iterdir()):
 if p.name not in keep:shutil.move(str(p),a/p.name)
p=Path('/mnt/DATA/xsim-linux-cache/display-mapdb-v84-prefix')
for name in ('.init.pid','.darlingserver.sock'):
 f=p/name
 if f.exists() or f.is_symlink():f.rename(a/('candidate-'+name))
f=p/'private/var/log/dserver.log'
if f.exists():f.rename(a/'backend.log')
(r/'logs').mkdir();(r/'ui-logs').mkdir()
"""
    command('archive-attempt1',D+['python3','-c',code])
    command('patch-composition',D+['python3',REPO/'tools/measure_display_mapdb.py','patch-composition'])


def patch_composition():
    injection=json.loads((BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration/environment.json').read_text())['DYLD_INSERT_LIBRARIES']
    for config in (ROOT/'configuration',ROOT/'ui-configuration'):
        for p in config.rglob('*'):
            if p.suffix=='.plist':
                data=plistlib.loads(p.read_bytes())
                if 'EnvironmentVariables' in data and p.name!='parent-job.plist':
                    data['EnvironmentVariables']['DYLD_INSERT_LIBRARIES']=injection
                    if config.name=='configuration':
                        data['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT']='0'
                    else:data['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT']='1'
                if 'Bootstrap' in data:
                    for domain in ('Self','Child'):data['Bootstrap'][domain]['DYLD_INSERT_LIBRARIES']=injection
                    data['Bootstrap']['Child'].pop('XSIM_RUNTIME_HOST_INIT',None)
                p.write_bytes(plistlib.dumps(data,sort_keys=False))
            elif p.name=='environment.json':
                data=json.loads(p.read_text());data['DYLD_INSERT_LIBRARIES']=injection;data['XSIM_RUNTIME_HOST_INIT']='0' if config.name=='configuration' else '1';save(p,data)
        manifest=json.loads((config/'manifest.json').read_text())
        manifest['generated_files']={n:sha(config/n) for n in manifest['generated_files']};save(config/'manifest.json',manifest)
    save(ROOT/'composition.json',dict(manifest_sha256=sha(ROOT/'configuration/manifest.json'),ui_manifest_sha256=sha(ROOT/'ui-configuration/manifest.json'),prefix=str(PREFIX),display_adapter_injection=injection))


def stage_services():
    from tools.prepare_simulator_bootstrap import regenerate_exception_logging
    config=ROOT/'configuration'
    output=ROOT/'services'
    labels=('com.apple.notifyd','com.apple.cfprefsd.xpc.daemon','com.apple.cfprefsd.xpc.daemon.system','com.apple.containermanagerd.system','com.apple.containermanagerd','com.apple.lsd')
    regenerate_exception_logging(config,output,str(PREFIX),'/Volumes/SystemRoot'+str(ROOT/'logs'),added_job_labels=labels,log_all_jobs=True,mirror_os_log=True)
    for label in labels:
        p=output/'jobs'/(label+'.plist');job=plistlib.loads(p.read_bytes())
        job['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT']='0'
        p.write_bytes(plistlib.dumps(job,sort_keys=False))
    manifest=json.loads((output/'manifest.json').read_text());manifest['generated_files']={n:sha(output/n) for n in manifest['generated_files']};save(output/'manifest.json',manifest)
    save(ROOT/'services-composition.json',dict(manifest_sha256=sha(output/'manifest.json'),labels=labels))


def prepare_complete_replay():
    code="""from pathlib import Path
import shutil,json,plistlib,hashlib
r=Path('/mnt/DATA/xsim-linux-cache/display-lsd-mapdb-served-20261102-r1');a=r/'attempt2';a.mkdir()
keep={'attempt1','attempt2','overlay','device','configuration','services','ui-configuration','ui-device','provider','provider-complete','receiving.json','installed-report.json','composition.json','server-preflight-refusal'}
for p in list(r.iterdir()):
 if p.name not in keep:shutil.move(str(p),a/p.name)
shutil.move(str(r/'configuration'),a/'configuration');shutil.move(str(r/'services'),r/'configuration')
config=r/'configuration'
for p in config.rglob('*'):
 if p.is_file():p.write_bytes(p.read_bytes().replace(str(r/'services').encode(),str(config).encode()))
p=config/'jobs/com.apple.diagnosticd.plist';job=plistlib.loads(p.read_bytes());job['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT']='0';p.write_bytes(plistlib.dumps(job,sort_keys=False))
m=json.loads((config/'manifest.json').read_text());m['generated_files']={n:hashlib.sha256((config/n).read_bytes()).hexdigest() for n in m['generated_files']};(config/'manifest.json').write_text(json.dumps(m,indent=2))
p=Path('/mnt/DATA/xsim-linux-cache/display-mapdb-v84-prefix')
for name in ('.init.pid','.darlingserver.sock'):
 f=p/name
 if f.exists() or f.is_symlink():f.rename(a/('candidate-'+name))
f=p/'private/var/log/dserver.log'
if f.exists():f.rename(a/'backend.log')
(r/'logs').mkdir();(r/'ui-logs').mkdir()
(r/'composition.json').write_text(json.dumps(dict(manifest_sha256=hashlib.sha256((config/'manifest.json').read_bytes()).hexdigest(),ui_manifest_sha256=hashlib.sha256((r/'ui-configuration/manifest.json').read_bytes()).hexdigest(),service_labels=sorted(x.stem for x in (config/'jobs').iterdir()),prefix=str(p)),indent=2))
"""
    command('archive-attempt2-and-promote-services',D+['python3','-c',code])


def prepare_wire_replay():
    code="""from pathlib import Path
import shutil
r=Path('/mnt/DATA/xsim-linux-cache/display-lsd-mapdb-served-20261102-r1');a=r/'attempt3';a.mkdir()
keep={'attempt1','attempt2','attempt3','overlay','device','configuration','ui-configuration','ui-device','provider','provider-complete','receiving.json','installed-report.json','composition.json','server-preflight-refusal'}
for p in list(r.iterdir()):
 if p.name not in keep:shutil.move(str(p),a/p.name)
p=Path('/mnt/DATA/xsim-linux-cache/display-mapdb-v84-prefix')
for name in ('.init.pid','.darlingserver.sock'):
 f=p/name
 if f.exists() or f.is_symlink():f.rename(a/('candidate-'+name))
f=p/'private/var/log/dserver.log'
if f.exists():f.rename(a/'backend.log')
(r/'logs').mkdir();(r/'ui-logs').mkdir()
"""
    command('archive-attempt3',D+['python3','-c',code])


def repair_runtime_alias():
    from tools import measure_bootstrap_bundle_node as view
    row=json.loads((ROOT/'candidate-installed.stdout').read_text())['server'][0]
    assert row['argv'].split()[1]==str(PREFIX)
    view.ANALYSIS_MOUNT=BASE/'runtime26-mount'
    for i,argv in enumerate(view.analysis_view_commands(row['pid'])):
        command('runtime-alias-cover-'+str(i),D+argv)
    command('runtime-alias-mountinfo',D+['cat','/proc/'+str(row['pid'])+'/mountinfo'])


def configuration(process, role):
    if DATAMIGRATION_MODE and role in ('backboardd', 'lsd'):
        from tools.measure_display_datamigration import configuration as migration_configuration
        return migration_configuration(process, role)
    cfg=observer.configuration(process,role)
    if role=='springboard':
        cfg['stages']['lookup']['remove']=['send','sync','serialized','copy_store']
        cfg['stages']['serialized']['static_add']=['send','receive','xpc_return']
        cfg['stages']['serialized']['remove']=['lookup']
    if role=='lsd':
        cfg['stages']['read_request']['capture']['completion_invoke']='word(rdx+16)'
        cfg['stages']['reply_bridge']['next_address']="saved['read_request']['completion_invoke']"
        cfg['initial']=['registration','listener','wire_receive','read_request']
        cfg['stages']['registration']=dict(vm=0x159082,capture=dict(node='rsi'),remove=['registration'],next_address='word(rsp)',add=['registration_return'])
        cfg['stages']['registration_return']=dict(vm=0,capture=dict(status=observer.SIGNED),remove=['registration_return'])
        cfg['stages']['listener']['remove']=['registration','registration_return']
        if V85_MODE:
            cfg['stages']['read_request']['remove']=['registration','registration_return','listener','listener_return','wire_receive']
            cfg['stages']['read_request']['static_add'] += ['make_entry_return']
            cfg['stages']['make_entry_return']=dict(vm=0x30d0e,image='dispatch',capture=dict(result='rax & 0xffffffff',port='word(rbp-0x2c) & 0xffffffff',size='rbx',source='word(rbp-0x38)'),once=False)
    return cfg


def wire_configuration(process, migration=False):
    """Capture packed async requests and decoded incoming Mach envelopes.

    The pack site precedes enqueue and destination-port assignment. It does
    not supply a numeric Mach send result for the asynchronous request.
    """
    cfg=observer.configuration(process,'springboard')
    cfg['initial']=['lookup','client_wire','client_receive','completion']
    stages=cfg['stages']
    stages['lookup']=dict(vm=0x3862,image='xpc',capture=dict(name='string(rdi)'),accept='string(rdi)=="com.apple.lsd.mapdb"',next_address='word(rsp)',add=['lookup_done'])
    stages['lookup_done']=dict(vm=0,capture=dict(code=observer.SIGNED))
    stages['client_wire']=dict(vm=0xcce8,image='xpc',capture=dict(connection='r13',wire='mach_message(rax)'),accept="'67657453657276657253746f7265' in mach_message(rax)['bytes']",remember=True,once=False)
    stages['client_receive']=dict(vm=0x14f7,image='xpc',capture=dict(connection='r15',wire='mach_message(rsi)'),accept="'62706c697374' in mach_message(rsi)['bytes']",once=False)
    stages['completion']['once']=False
    stages['completion']['capture']['error_bytes']='opaque(r9,128) if r9 else None'
    if V85_MODE:
        cfg['initial']=['client_wire','client_receive','completion','vm_mapped']
        stages['vm_mapped']=dict(vm=0x10b61,image='xpc',capture=dict(result='rax & 0xffffffff',port='word(rbp-0x24) & 0xffffffff',address='word(rbp-0x30)',size='r15'),once=False)
        stages['completion'].update(once=True,accept='rsi != 0',remove=['client_wire','client_receive','vm_mapped'],static_add=['ca_commit'])
        ca=ca_configuration(process)
        cfg['images']['ca']=ca['images']['ca']
        stages['ca_commit']=ca['stages']['ca_commit']
    if migration:
        cfg['images']['bks']=dict(image='/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices',sha256=sha(BASE/'thin-x86_64/BackBoardServices.x86_64'),text_vm=0,fat_offset=16384)
        # Full original image hash, rather than the analysis slice hash.
        cfg['images']['bks']['sha256']=sha(RT/'System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices')
        cfg['initial'].remove('client_wire')
        cfg['initial'].append('migration_endpoint')
        stages['migration_endpoint']=dict(vm=0x511ce,image='bks',capture=dict(mach_name='string(word(rdx+16))',service='string(word(rcx+16))',instance='r8',chain='return_chain(rbp)'),static_add=['migration_endpoint_return'])
        stages['migration_endpoint_return']=dict(vm=0x511d4,image='bks',capture=dict(endpoint='rax'),static_add=['migration_send'])
        stages['migration_send']=dict(vm=0x51320,image='bks',capture=dict(target='rdi',completion='rdx',selector='string(rsi)',chain='return_chain(rbp)'),static_add=['migration_reply'])
        stages['migration_reply']=dict(vm=0x5163b,image='bks',capture=dict(error='rsi',shell='word(rdi+0x28)',chain='return_chain(rbp)'),remember=True,static_add=['shell_checked'])
        stages['shell_checked']=dict(vm=0x51707,image='bks',capture=dict(status="word(saved['migration_reply']['shell']+0x30)"),once=True)
    return cfg


def images_ready(maps, cfg):
    return all(any('r-x' in row and row.endswith(image['image']) for row in maps.splitlines())
               for image in [cfg,*cfg['images'].values()])


def ca_configuration(process):
    cfg=observer.configuration(process,'springboard')
    cfg['images']['ca']=dict(image='/System/Library/Frameworks/QuartzCore.framework/QuartzCore',sha256='548b9d4ae89c727c43d76d24d3c902fa502545d449984ba66d6534f7eab9561b',text_vm=0,fat_offset=16384)
    cfg['initial']=['ca_commit']
    cfg['stages']=dict(ca_commit=dict(vm=0x11adee,image='ca',capture=dict(context='rdi',transaction='rsi',chain='return_chain(rbp)'),once=False))
    return cfg


def replay_v85():
    assert V85_MODE
    code="""from pathlib import Path
import shutil
r=Path('/mnt/DATA/xsim-linux-cache/display-mapdb-store-mapped-20261103-r2');a=r/'attempt1';a.mkdir()
keep={'attempt1','overlay','device','configuration','ui-configuration','ui-device','provider','receiving.json','installed-report.json','composition.json'}
for p in list(r.iterdir()):
 if p.name not in keep:shutil.move(str(p),a/p.name)
p=Path('/mnt/DATA/xsim-linux-cache/display-mapdb-v85-prefix')
for name in ('.init.pid','.darlingserver.sock'):
 f=p/name
 if f.exists() or f.is_symlink():f.rename(a/('candidate-'+name))
f=p/'private/var/log/dserver.log'
if f.exists():f.rename(a/'backend.log')
(r/'logs').mkdir();(r/'ui-logs').mkdir()
"""
    command('archive-first-lifecycle',D+['python3','-c',code])


def observe(configuration_factory=None, role_pairs=None, add_mapped_images=True, stop_path=None):
    """Use R11's authenticated hardware observer, with unchanged mapdb sites."""
    from tools.observe_bootstrap_container_result import controlled_debugger
    from tools.run_display_ls_client import MainSpec, mapped_main_spec, authenticate
    import struct
    import threading
    failures=[]
    ca='--ca' in sys.argv
    stop=Path(stop_path) if stop_path is not None else ROOT/('ca-stop' if ca else 'observer-stop')
    ownership=owner.OwnedTree(ROOT/('observer-ownership-'+str(os.getpid())))
    def worker(role,relative):
        try:
            out=ROOT/('observe-'+role+('-ca' if ca else ''));out.mkdir()
            raw=(RT/relative).read_bytes();at=16384+32;uuid=None
            for _ in range(struct.unpack_from('<I',raw,16384+16)[0]):
                cmd,size=struct.unpack_from('<II',raw,at)
                if cmd==27:uuid=raw[at+8:at+24].hex()
                at+=size
            spec=MainSpec(str(RT/relative),sha(RT/relative),uuid,(),sha('/usr/libexec/darling/usr/libexec/darling/mldr'))
            deadline=time.monotonic()+(12660 if os.environ.get("XSIM_DISPLAY_KEEP_SERVING") == "1" else 10800 if DATAMIGRATION_MODE else 1800 if V86_MODE else 700)
            while time.monotonic()<deadline:
                if stop.exists():return
                selected=None
                for p in Path('/proc').iterdir():
                    if not p.name.isdigit():continue
                    try:
                        maps=(p/'maps').read_text()
                        factory=configuration_factory or configuration
                        if str(RT/relative) not in maps or not images_ready(maps,factory(dict(pid=int(p.name),start='0'),role)):continue
                        ident=owner.identity(int(p.name));proof=authenticate(int(p.name),mapped_main_spec(int(p.name),spec),ident['birth'])
                        selected=ident,maps,proof;break
                    except (OSError,ValueError):continue
                if selected:break
                time.sleep(.05)
            else:raise RuntimeError('target unavailable '+role)
            ident,maps,proof=selected
            save(out/'authentication.json',proof)
            process=dict(pid=ident['pid'],start=ident['birth'])
            cfg=configuration_factory(process,role) if configuration_factory else ca_configuration(process) if ca else wire_configuration(process, migration=DATAMIGRATION_MODE or '--migration' in sys.argv) if role=='springboard' and '--wire-client' in sys.argv else configuration(process,role)
            if add_mapped_images:
                from tools.observe_bootstrap_bundle_node import configuration as mapped_configuration
                cfg['images'].update(mapped_configuration(process,maps)['images'])
            if DATAMIGRATION_MODE and '--resume' in sys.argv:
                from tools.measure_display_datamigration import resume_configuration
                cfg=resume_configuration(cfg,role)
            if '--no-registration' in sys.argv and role=='lsd':cfg['initial'].remove('registration')
            cfg.update(stop_path=str(stop),profile_seconds=12660 if os.environ.get("XSIM_DISPLAY_KEEP_SERVING") == "1" else 10800 if DATAMIGRATION_MODE else 1800 if V86_MODE else 60 if ca else 650)
            save(out/'config.json',cfg)
            script=out/'observer.gdb';script.write_text(observer.render(cfg,REPO))
            result=controlled_debugger(['gdb','-q','-nx','-batch','-p',str(ident['pid']),'-x',str(script)],stop,12760 if os.environ.get('XSIM_DISPLAY_KEEP_SERVING') == '1' else 10900 if DATAMIGRATION_MODE else 1900 if V86_MODE else 750,out/'stdout',out/'stderr')
            save(out/'result.json',result)
        except BaseException as error:failures.append(dict(role=role,error=repr(error)))
    pairs=[('lsd','usr/libexec/lsd'),('springboard','System/Library/CoreServices/SpringBoard.app/SpringBoard')]
    if DATAMIGRATION_MODE:pairs.append(('backboardd','usr/libexec/backboardd'))
    if role_pairs is not None:pairs=role_pairs
    if '--role' in sys.argv:pairs=[p for p in pairs if p[0]==sys.argv[sys.argv.index('--role')+1]]
    ts=[threading.Thread(target=worker,args=p) for p in pairs]
    for t in ts:t.start()
    (ROOT/'observer-ready').touch()
    for t in ts:t.join()
    ownership.finish()
    save(ROOT/('ca-observer-result.json' if ca else 'observer-result.json'),dict(errors=failures))


def server_alive_for_cleanup():
    """A dead server has no jobs to unload; Darling would start another one."""
    command('cleanup-server-census', D + ['pgrep', '-af', '^darlingserver '], check=False)
    rows = (ROOT / 'cleanup-server-census.stdout').read_text().splitlines()
    return any(row.split()[1:3] == ['darlingserver', str(PREFIX)] for row in rows)


def _unload_parent_with_server_watch(
    shell,
    parent,
    *,
    timeout=20.0,
    poll_interval=0.1,
    server_alive_fn=None,
):
    """Run launchctl unload while polling server liveness; never abort finally cleanup."""
    custom_fn = server_alive_fn is not None
    if server_alive_fn is None:
        server_alive_fn = server_alive_for_cleanup
    liveness_interval = max(1.0, poll_interval)
    argv = list(map(str, list(shell) + ['/bin/launchctl', 'unload', parent]))
    started = time.time()
    mono_start = time.monotonic()
    last_liveness_check = mono_start - liveness_interval
    exit_code = None
    failure = None
    server_live = True
    with (ROOT / 'unload-parent.stdout').open('wb') as out, (ROOT / 'unload-parent.stderr').open('wb') as err:
        proc = subprocess.Popen(argv, stdout=out, stderr=err)
        try:
            while True:
                rc = proc.poll()
                if rc is not None:
                    exit_code = rc
                    break
                now = time.monotonic()
                elapsed = now - mono_start
                if elapsed >= timeout:
                    failure = f"TimeoutExpired({timeout}s)"
                    break
                if custom_fn or (now - last_liveness_check) >= liveness_interval:
                    last_liveness_check = now
                    try:
                        alive = bool(server_alive_fn())
                    except Exception as exc:
                        failure = f"server_check_error:{exc!r}"
                        alive = False
                    if not alive:
                        server_live = False
                        failure = 'server_exited_during_unload'
                        break
                time.sleep(min(poll_interval, 0.05, max(0.05, timeout - elapsed)))
        finally:
            if proc.poll() is None:
                term = getattr(proc, 'terminate', None)
                if callable(term):
                    term()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        killer = getattr(proc, 'kill', None)
                        if callable(killer):
                            killer()
                        proc.wait(timeout=3)
    save(
        ROOT / 'unload-parent.json',
        dict(
            command=argv,
            exit_code=exit_code,
            started_unix=started,
            finished_unix=time.time(),
            elapsed_seconds=time.time() - started,
            error=failure,
            timeout_seconds=timeout,
            server_live_after_unload=server_live,
        ),
    )
    if not server_live:
        return False
    if failure is not None:
        try:
            return bool(server_alive_fn())
        except Exception:
            return False
    return True


def restore_accepted_providers(report, accepted):
    """Restore runtime payloads even when the candidate omits provenance files."""
    for name, row in accepted['files'].items():
        if name.endswith('.json'):
            continue
        installed = report['files'][name]
        if 'installed_path' not in installed or name in ('libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib'):
            continue
        command('restore-' + name, ['docker', 'cp', row['snapshot'],
                container_name()+':' + installed['installed_path']])
        if name in ('darlingserver', 'mldr', 'host-launchd', 'dyld'):
            command('restore-mode-' + name, D + ['chmod', '555', installed['installed_path']])


def launch_helpers(config):
    """Use the verified helper snapshot selected by the prepared composition."""
    manifest = json.loads((Path(config) / 'manifest.json').read_text())
    selected = manifest.get('launch_helper_snapshot')
    if selected is None:
        root = BASE / 'bootstrap-host-rendezvous-numeric-v53-v2'
    else:
        root = Path(selected['path'])
        verify(root, selected['sha256'])
    return tuple('/Volumes/SystemRoot' + str(root / name) for name in
                 ('bootstrap-host-rendezvous', 'bootstrap-numeric-exec'))


def applications_binding(config):
    """Bind the original apps at the root InstalledContentLibrary actually scans."""
    config = Path(config)
    manifest = json.loads((config / 'manifest.json').read_text())
    env = json.loads((config / 'environment.json').read_text())
    root = env['IPHONE_SIMULATOR_ROOT']
    host_prefix = '/Volumes/SystemRoot/'
    if not root.startswith(host_prefix) or '..' in Path(root).parts:
        raise ValueError('scanner root must be an absolute SystemRoot path')
    configured = Path('/') / root[len(host_prefix):] / 'Applications'
    bind = dict(manifest['runtime_applications'])
    if bind['kind'] != 'read-only-directory-bind' or bind['options'] != ['bind', 'ro']:
        raise ValueError('Applications requires a read-only directory bind')
    bind['target'] = str(configured)
    return bind, configured


def fixed_overlay_commands(config):
    descriptor = json.loads((Path(config)/'manifest.json').read_text()).get('fixed_overlay')
    if descriptor is None: return []
    from tools.prepare_display_secondboot import FIXED_OVERLAY
    source, target = Path(descriptor['source']), Path(descriptor['target'])
    if target != FIXED_OVERLAY or '..' in source.parts or not source.is_relative_to(BASE) or source.name != 'overlay' or source == target:
        raise ValueError('fixed overlay requires an owned composition and the single stable target')
    return [['mount', '--no-canonicalize', '--bind', str(source), str(target)],
            ['mount', '--no-canonicalize', '-o', 'remount,bind,ro', str(target)]]


def runtime_alias_commands(mount):
    # A host alias can be an ordinary directory after its host FUSE mount exits.
    # Propagation changes require a mountpoint; establish one inside the already
    # authenticated server namespace before changing it. No host mount changes.
    return [['mount', '--no-canonicalize', '--bind', mount, mount],
            ['mount', '--no-canonicalize', '--make-private', mount],
            ['mount', '--no-canonicalize', '--bind', '/ios-mount-root', mount],
            ['mount', '--no-canonicalize', '-o', 'remount,bind,ro', mount]]


_INSTALL_PROVIDERS_SCRIPT = """
import hashlib, json, shutil, sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text())
skip = {'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib', 'libxsim_kernel_base_sim.dylib'}
execs = {'darlingserver', 'mldr', 'host-launchd', 'dyld'}

def sha(path):
    with Path(path).open('rb') as fh:
        return hashlib.file_digest(fh, 'sha256').hexdigest()

copied = []
skipped = []
for name, row in report['files'].items():
    if 'installed_path' not in row or name in skip:
        continue
    src = Path(row['snapshot'])
    dst = Path(row['installed_path'])
    want_sha = row['sha256']
    assert sha(src) == want_sha, f'snapshot sha mismatch: {src}'
    want_mode = 0o555 if name in execs else 0o444
    if dst.exists() and not dst.is_symlink() and dst.is_file() and sha(dst) == want_sha:
        if (dst.stat().st_mode & 0o777) != want_mode:
            dst.chmod(want_mode)
        skipped.append(name)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.unlink(missing_ok=True)
        shutil.copyfile(src, dst)
        dst.chmod(want_mode)
        assert sha(dst) == want_sha, f'installed sha mismatch: {dst}'
        copied.append(name)

print(json.dumps({'copied': copied, 'skipped': skipped, 'total': len(copied) + len(skipped)}))
""".strip()

_MOUNT_PRIVATE_NAMESPACE_SCRIPT = """
import json, subprocess, sys

for cmd in json.loads(sys.argv[1]):
    subprocess.run(cmd, check=True)
""".strip()


def execute(observer_command=None):
    from tools.run_display_host_services import Services
    ROOT.mkdir(exist_ok=True)
    validate_composition()
    command('disk-floor',['python3',REPO/'tools/disk_floor.py'])
    command('entry',D+['python3',REPO/'tools/run_display_owned_server.py','audit',BASE/'display-ofd-r7-provider/snapshot.json'])
    entry=json.loads((ROOT/'entry.stdout').read_text());assert not entry['server'] and not entry['originals']
    report=json.loads((ROOT/'installed-report.json').read_text())
    receiving=json.loads((ROOT/'receiving.json').read_text())
    snapshot=Path(report['files']['darlingserver']['snapshot']).parent
    frozen=verify(snapshot,receiving['provider_sha256'])
    assert all(Path(row['snapshot'])==snapshot/name and frozen['files'][name]==row['sha256'] for name,row in report['files'].items())
    owner.OUTPUT=ROOT
    owner.host_start_bridge()
    services=None;obs=None;loaded=False
    shell=D+['env','DPREFIX='+str(PREFIX),'darling','shell']
    parent='/Volumes/SystemRoot'+str(ROOT/'configuration/parent-job.plist')
    fast_shutdown=os.environ.get('XSIM_FAST_SHUTDOWN')=='1'
    try:
        command('install-providers',D+['python3','-c',_INSTALL_PROVIDERS_SCRIPT,str(ROOT/'installed-report.json')])
        if not fast_shutdown:
            command('disk-floor-server',['python3',REPO/'tools/disk_floor.py'])
        command('start-server',['docker','exec','--privileged','--user','root','-d',container_name(),'python3',REPO/'tools/run_display_owned_server.py','serve',ROOT,'candidate',PREFIX])
        deadline=time.monotonic()+60
        while not (ROOT/'candidate/startup-completed').exists():
            if time.monotonic()>deadline:raise RuntimeError('server startup timeout')
            time.sleep(.02)
        command('candidate-installed',D+['python3',REPO/'tools/run_display_owned_server.py','audit',ROOT/'installed-report.json'])
        server=json.loads((ROOT/'candidate-installed.stdout').read_text())['server'][0]
        pid=server['pid']
        # Server namespace is owned by this prefix; never alter the shared mount.
        command('private-view-auth',D+['python3','-c',"import os,sys;from pathlib import Path;p=Path('/proc')/sys.argv[1];assert os.readlink(p/'ns/mnt')!=os.readlink('/proc/self/ns/mnt');assert sys.argv[2].encode() in (p/'cmdline').read_bytes()",str(pid),str(PREFIX)])
        ns=D+['nsenter','-t',str(pid),'-m','--']
        mount_cmds=[]
        if os.environ.get('XSIM_BUILD_OUTPUT'):
            from tools.build_validation_payload import bind_commands
            mount_cmds.extend(bind_commands(os.environ['XSIM_BUILD_OUTPUT']))
        for alias in ('host-runtime-mount','runtime26-mount'):
            mount_cmds.extend(runtime_alias_commands(BASE/alias))
        mount_cmds.extend(fixed_overlay_commands(ROOT/'configuration'))
        if ENUMERATION_MODE:
            from tools.measure_bootstrap_applications_regular import bind_commands
            bind, configured_apps = applications_binding(ROOT/'configuration')
            ns_prefix=['nsenter','--target',str(pid),'--mount','--']
            for args in bind_commands(pid,bind):
                mount_cmds.append(args[len(ns_prefix):] if args[:len(ns_prefix)]==ns_prefix else args)
        if mount_cmds:
            command('mount-private-namespace',ns+['python3','-c',_MOUNT_PRIVATE_NAMESPACE_SCRIPT,json.dumps([list(map(str,c)) for c in mount_cmds])])
        if ENUMERATION_MODE:
            command('applications-mountinfo',D+['cat','/proc/'+str(pid)+'/mountinfo'])
            command('applications-prefix-stat',D+['python3','-c',
                "import os,json,stat;from pathlib import Path;p=Path('/proc')/str("+str(pid)+")/'root'/"+repr(str(configured_apps).lstrip('/'))+"/'BarcodeScanner.app/Info.plist';s=p.lstat();assert stat.S_ISREG(s.st_mode);print(json.dumps(dict(path=str(p),mode=oct(s.st_mode),size=s.st_size,unix=__import__('time').time())))"])
        services=Services(ROOT,prefix=PREFIX)
        obs_cmd=D+(observer_command or ['python3',str(REPO/'tools/measure_display_mapdb.py'),'observe','--wire-client'])
        if fast_shutdown:
            obs=subprocess.Popen(obs_cmd,stdout=(ROOT/'observer-launch.stdout').open('wb'),stderr=(ROOT/'observer-launch.stderr').open('wb'))
            services.start()
        else:
            services.start()
            obs=subprocess.Popen(obs_cmd,stdout=(ROOT/'observer-launch.stdout').open('wb'),stderr=(ROOT/'observer-launch.stderr').open('wb'))
        assert not services.readiness_errors
        while not(ROOT/'observer-ready').exists():
            if obs.poll() is not None:raise RuntimeError('observer discovery failed')
            time.sleep(.02)
        if not fast_shutdown:
            command('disk-floor-original',['python3',REPO/'tools/disk_floor.py'])
        command('load-parent',shell+['/bin/launchctl','load',parent],60);loaded=True
        env=json.loads((ROOT/'configuration/environment.json').read_text())
        env['XSIM_RUNTIME_HOST_INIT']='0'
        helper, numeric = launch_helpers(ROOT / 'configuration')
        library='/Volumes/SystemRoot'+str(ROOT/'overlay/usr/lib/system/host/liblaunch_sim.dylib')
        command('register-host',shell+['env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',helper,'register-parent',library,env['XPC_SIMULATOR_LAUNCHD_NAME']],160)
        if os.environ.get('XSIM_REGISTRATION_ONLY') == '1':
            time.sleep(60)
            return
        runtime_helper=Path(os.environ['XSIM_BUILD_OUTPUT'])/'helpers/bootstrap-runtime-launch' if os.environ.get('XSIM_BUILD_OUTPUT') else BASE/'bootstrap-gate-publication-owner-20261027-r1/helper-frozen/bootstrap-runtime-launch'
        verify(runtime_helper.parent,sha(runtime_helper.parent/'snapshot.json'))
        request=shell+['env','-i','XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1',numeric,'/Volumes/SystemRoot'+str(runtime_helper),library,env['XPC_SIMULATOR_LAUNCHD_NAME'],env['HOME'],'/Volumes/SystemRoot'+str(ROOT/'import.stdout'),'/Volumes/SystemRoot'+str(ROOT/'import.stderr'),env['SIMULATOR_ROOT']+'/bin/launchctl','bootstrap','system','/Volumes/SystemRoot'+str(ROOT/'ui-configuration/jobs'),'--']+[k+'='+v for k,v in sorted(env.items())]
        command('import-ui',request,180,check=False)
        # Bounded observation with progress communicated by the parent agent.
        until=time.monotonic()+(12660 if os.environ.get("XSIM_DISPLAY_KEEP_SERVING") == "1" else 10800 if DATAMIGRATION_MODE else 1800 if V86_MODE else 650)
        enumeration_seen=None
        while time.monotonic()<until and not(ROOT/'finish').exists():
            if observer_command is not None and obs.poll() is not None:
                save(ROOT/'observer-exited.json',dict(exit_code=obs.returncode,unix_time=time.time()))
                break
            if MIGRATION_COMPLETE_MODE and enumeration_seen is None:
                log = ROOT/'observe-springboard/stdout'
                if log.exists() and '"kind": "migration_reply"' in log.read_text(errors='replace'):
                    enumeration_seen=time.monotonic()
                    save(ROOT/'checkin-window.json',dict(seen_unix=time.time(),minimum_seconds=600))
            if V86_MODE and not MIGRATION_COMPLETE_MODE and enumeration_seen is None:
                for log in (ROOT/'ui-logs').glob('*SpringBoard*.stderr.log'):
                    if 'LSEnumerator' in log.read_text(errors='replace'):
                        enumeration_seen=time.monotonic()
                        save(ROOT/'enumeration-window.json',dict(seen_unix=time.time(),minimum_seconds=600))
            if enumeration_seen is not None and time.monotonic()-enumeration_seen>=610 and os.environ.get("XSIM_DISPLAY_KEEP_SERVING") != "1":break
            time.sleep(.02)
    finally:
        command('stop-observers',D+['touch',ROOT/'observer-stop'])
        if obs is not None:obs.wait(timeout=60)
        if fast_shutdown:
            server_live = True
        else:
            server_live = observer_command is None or server_alive_for_cleanup()
            if loaded and server_live:
                server_live = _unload_parent_with_server_watch(shell, parent)
        if services is not None:
            if not server_live:
                save(ROOT/'retired-server-jobs.json',dict(reason='owned server already exited',labels=services.jobs))
                services.jobs=[]
            services.close()
        if (ROOT/'candidate').exists():
            command('stop-candidate',D+['touch',ROOT/'candidate/stop'])
            deadline=time.monotonic()+90
            while not(ROOT/'candidate/final.json').exists():
                if time.monotonic()>deadline:raise RuntimeError('candidate not reaped')
                time.sleep(.02)
        if not os.environ.get('XSIM_BUILD_OUTPUT'):
            restore_accepted_providers(report, json.loads((BASE/'display-ofd-r7-provider/snapshot.json').read_text()))
        command('closing-audit',D+['python3',REPO/'tools/run_display_owned_server.py','audit',ROOT/'installed-report.json' if os.environ.get('XSIM_BUILD_OUTPUT') else BASE/'display-ofd-r7-provider/snapshot.json'])
        bridge=json.loads((ROOT/'bridge-identity.json').read_text());assert owner.identity(bridge['pid'])['birth']==bridge['birth'];os.kill(bridge['pid'],15)


if __name__=='__main__':
    {'prepare-enumeration':prepare_enumeration,'prepare-catalog':prepare_catalog,'prepare':prepare,'generate':generate,'replay-v85':replay_v85,'prepare-replay':prepare_replay,'patch-composition':patch_composition,'stage-services':stage_services,'prepare-complete-replay':prepare_complete_replay,'prepare-wire-replay':prepare_wire_replay,'repair-runtime-alias':repair_runtime_alias,'observe':observe,'execute':execute}[sys.argv[1]]()
