#!/usr/bin/env python3
"""Isolated display HID owner setup and recorded commands. Never addresses another live owner."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
B = Path('/mnt/DATA/xsim-linux-cache')
A = B / 'display-hid-aux-r1'
P, O, S = (B / ('display-hid-aux-r1-' + x) for x in ('prefix', 'overlay', 'server'))
E = ROOT / '.cache/evidence/display-backboardd-hid-20261029-r1'
OWNER = 'xsim-display-aux'
PROVIDER = B / 'display-state-control-r3-provider'
SOURCE = Path(json.loads((PROVIDER/'snapshot.json').read_text())['coherent_source_snapshot']).parent
D = ['docker', 'exec', '--user', 'root', OWNER]
G = D[:2] + ['--user','root','--env','DPREFIX='+str(P),OWNER,'timeout','--kill-after=5','130','darling','shell']
SUFFIX = 'root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
RUNTIME = B / 'runtime26-mount' / SUFFIX

def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def save(name, value):
    E.mkdir(parents=True, exist_ok=True)
    (E/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
def record(name, command, timeout=160, check=True):
    if 'docker' in command:
        for token in ('xsim-display','xsim-native','xsim-native-aux','xsim-bootstrap'):
            if token in command: raise ValueError('protected container')
    start=time.monotonic()
    try:
        r=subprocess.run(list(map(str,command)),capture_output=True,text=True,timeout=timeout)
        code,out,err=r.returncode,r.stdout,r.stderr
    except subprocess.TimeoutExpired as ex:
        code=None;out=ex.stdout or b'';err=ex.stderr or b''
        out=out.decode(errors='replace') if isinstance(out,bytes) else out
        err=err.decode(errors='replace') if isinstance(err,bytes) else err
    save(name,dict(command=list(map(str,command)),exit_code=code,stdout=out,stderr=err,elapsed_seconds=time.monotonic()-start,unix_time=time.time()))
    if check and code!=0: raise RuntimeError(f'{name}: {code}: {err[-1500:]}')
    return out

def frozen(path):
    manifest=path/'snapshot.json'; v=json.loads(manifest.read_text()); rows={}
    if manifest.stat().st_mode & 0o222: raise ValueError('writable manifest '+str(manifest))
    for name, item in v['files'].items():
        p=path/name
        if not p.resolve().is_relative_to(path.resolve()): raise ValueError('snapshot escape')
        expected=item['sha256'] if isinstance(item,dict) else item
        if sha(p)!=expected or p.stat().st_mode & 0o222: raise ValueError('hash/mode '+str(p))
        rows[name]=expected
    return dict(path=str(path),sha256=sha(manifest),files=rows)

def setup():
    E.mkdir(parents=True,exist_ok=True); A.mkdir(exist_ok=True);S.mkdir(exist_ok=True)
    snapshots=[SOURCE,B/'display-host-bridge-installable-v3',B/'display-sfb-iosurface-padding-addon-v2',B/'display-ca-identity-host-handoff-v2',B/'display-hid-touch-property-host-handoff-20261024-sol-r1',B/'bootstrap-host-rendezvous-numeric-v53-v2',B/'native-iokit-power-v68-provider-r1']
    receipts=[frozen(p) for p in snapshots];save('snapshots',receipts)
    save('provider-pair',dict(normalized=sha(PROVIDER/'snapshot.json'),coherent=receipts[0],server=receipts[0]['files']['darlingserver']))
    dmg='/media/sal/e68d6ba3-d975-474d-b87d-c01031d6341e/home/sal/Downloads/iOS_26.5_Universal_Simulator_23F77.dmg'
    command=['docker','create','--name',OWNER,'--user','root','--workdir','/workspace','--cap-add','SYS_ADMIN','--cap-add','SYS_PTRACE','--security-opt','seccomp=unconfined','--security-opt','apparmor=unconfined','--device','/dev/fuse']
    for src,dst in [(str(ROOT),'/workspace'),(str(B),str(B)),(dmg,'/runtime-image.dmg')]:
        command+=['--mount',f'type=bind,source={src},target={dst}'+(',readonly' if dst=='/runtime-image.dmg' else '')]
    command+=['--env','DPREFIX='+str(P),'sha256:7e840cb0b503d565efa98bfe6bdad121bbcba203b1d4c0a4de819dde905376b3','sleep','infinity']
    
    if not (E/'container-create.json').exists(): record('container-create',command)
    record('container-start',['docker','start',OWNER])
    record('install-python',D+['sh','-c','apt-get update -qq && apt-get install -y -qq python3'],180)
    record('mount-dir',D+['mkdir','-p','/ios-mount-root'])
    if not (E/'mount-runtime.json').exists(): record('mount-runtime',['docker','exec','--user','root','--env','LD_LIBRARY_PATH='+str(B/'display-root-runtime-environment-v5/fuse-lib'),'-d',OWNER,str(B/'apfs-fuse/build/apfs-fuse'),'-o','ro,allow_other','/runtime-image.dmg','/ios-mount-root'])
    record('runtime-ready',D+['timeout','40','sh','-c','while ! test -r "/ios-mount-root/'+SUFFIX+'/usr/lib/libSystem.B.dylib"; do sleep .1; done'])
    record('runtime-mount',D+['cat','/proc/self/mountinfo'])
    record('overlay-resume',D+['python3','/workspace/tools/prepare_native_overlay.py','/ios-mount-root/'+SUFFIX,str(O),'--mounted-source','/ios-mount-root/'+SUFFIX,'--adapter',str(SOURCE/'libxsim_kernel_sim.dylib'),'--sim-kernel-bridge',str(SOURCE/'libsystem_sim_kernel.dylib')])
    from run_simulator_bootstrap import INSTALLED
    for name,dest in {**INSTALLED,'host-launchd':'/usr/libexec/darling/sbin/launchd'}.items():
        if name=='darlingserver':
            shutil.copyfile(SOURCE/name,S/name);(S/name).chmod(0o555)
        record('install-'+name,['docker','cp',str(SOURCE/name),OWNER+':'+dest])
    record('installed-executable-modes',D+['chmod','555','/usr/bin/darlingserver','/usr/libexec/darling/usr/libexec/darling/mldr','/usr/libexec/darling/sbin/launchd'])
    record('installed-hashes',D+['sha256sum',*INSTALLED.values(),'/usr/libexec/darling/sbin/launchd',str(O/'usr/lib/system/libxsim_kernel.dylib'),str(O/'usr/lib/system/libsystem_sim_kernel.dylib')])
    power=A/'iokit_power_bridge';shutil.copyfile(snapshots[-1]/'production/iokit_power_bridge',power);power.chmod(0o555)
    record('power-start',['systemd-run','--user','--unit','xsim-display-hid-aux-r1-power',str(power),'--socket',str(A/'power.sock'),'--log',str(A/'power.jsonl'),'--owner','display-hid-aux'])
    for _ in range(100):
        if (A/'power.sock').exists():break
        time.sleep(.1)
    from start_display_native import CAPABILITIES
    record('server-start',['docker','exec','--privileged','--user','root','--env','DPREFIX='+str(P),'--env','XSIM_IOKIT_POWER_BRIDGE='+str(A/'power.sock'),'--env','DSERVER_LOG_LEVEL=debug',OWNER,'sh','-c','ulimit -r 63 && exec setpriv --bounding-set='+CAPABILITIES+' timeout --kill-after=5 40 darling shell /usr/bin/true > '+str(S/'server.log')+' 2>&1'],60)
    save('owner',dict(container=OWNER,prefix=str(P),overlay=str(O),server=str(S),assets=str(A),acceptance=[False]*4,dmg_sha256_inherited='e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'))
    record('setup-inventory',D+['ps','-eo','pid,ppid,stat,args'])

def compare_installed(expected, output):
    actual={line.split(None,1)[1]:line.split(None,1)[0] for line in output.splitlines()}
    if actual!=expected:raise ValueError('installed provider mismatch')
    return actual

def ensure_alias(root, expected):
    target=root/'ios-mount-root';alias=root/'ios-mount'
    original=target/SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib'
    if sha(original)!=expected:raise ValueError('original runtime hash mismatch')
    created=False
    if alias.is_symlink():
        if os.readlink(alias)!='ios-mount-root':raise ValueError('mismatching preexisting alias')
    elif alias.exists():raise ValueError('mismatching preexisting path')
    else:alias.symlink_to('ios-mount-root');created=True
    return dict(created=created,target='ios-mount-root',original_sha256=expected)

def replace_owned_absolute(root, receipt):
    row=json.loads(Path(receipt).read_text())
    proof=json.loads(row['stdout'])['alias']
    alias=root/'ios-mount'
    if row['exit_code']!=0 or not proof['created'] or proof['target']!='/ios-mount-root':raise ValueError('no owned alias receipt')
    if not alias.is_symlink() or os.readlink(alias)!='/ios-mount-root':raise ValueError('owned alias changed')
    alias.unlink()

def read_lifetime(pid, proc_root=Path('/proc')):
    proc=proc_root/str(pid)
    first=(proc/'stat').read_text().rsplit(')',1)[1].split()
    row=dict(pid=pid,birth=first[19],state=first[0],ppid=int(first[1]),
             namespace=os.readlink(proc/'ns/pid'),exe=os.readlink(proc/'exe'),
             sha256=sha(proc/'exe'),argv=(proc/'cmdline').read_bytes().decode().split('\0')[:-1],
             tracers={t.name:next(l for l in (t/'status').read_text().splitlines()
                                if l.startswith('TracerPid:')) for t in (proc/'task').iterdir()})
    last=(proc/'stat').read_text().rsplit(')',1)[1].split()
    if first[19]!=last[19]:raise ValueError('lifetime changed during read')
    return row

def compare_lifetimes(baseline, rows):
    if baseline['container']!=OWNER or baseline['prefix']!=str(P):
        raise ValueError('wrong owner or prefix')
    expected=baseline['identities']
    if len(expected)!=2:raise ValueError('two baseline identities required')
    if len(rows)!=2 or len({r['pid'] for r in rows})!=2:
        raise ValueError('two distinct owned identities required')
    for before,after in zip(expected,rows):
        for key in ('pid','birth','namespace','exe','sha256','argv','ppid'):
            if before[key]!=after[key]:raise ValueError('stale or changed identity: '+key)
        if after['state'] not in ('R','S','I') or not after['tracers'] or any(
                v.split(':',1)[1].strip()!='0' for v in after['tracers'].values()):
            raise ValueError('owned process is stopped, dead or traced')
    server,host=rows
    if server['exe']!='/usr/bin/darlingserver' or server['argv']!=['darlingserver',str(P),'0','0','4','0']:
        raise ValueError('wrong server prefix or argv')
    if host['exe']!='/usr/libexec/darling/usr/libexec/darling/mldr' or [a for a in host['argv'] if a]!=['/sbin/launchd'] or host['ppid']!=server['pid']:
        raise ValueError('wrong host relationship or argv')
    return rows

def authenticate_lifetimes(baseline_path):
    baseline=json.loads(Path(baseline_path).read_text())
    return compare_lifetimes(baseline,[read_lifetime(r['pid']) for r in baseline['identities']])

def mount_alias(expected, replace_receipt=None, baseline_path=None):
    # The server has a nested mount namespace. Verify both views explicitly.
    views={}
    identities=authenticate_lifetimes(baseline_path) if baseline_path else None
    pids=('self',*[str(r['pid']) for r in identities]) if identities else ('self','2545','2560')
    for pid in pids:
        proc=Path('/proc')/pid
        mounts=(proc/'mountinfo').read_text()
        line=next(l for l in mounts.splitlines() if l.split()[4]=='/ios-mount-root')
        if 'ro' not in line.split()[5].split(','):raise ValueError('runtime mount not read-only')
        image=proc/'root/ios-mount-root'/SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib'
        if sha(image)!=expected:raise ValueError('namespace original mismatch')
        views[pid]=dict(mount_namespace=os.readlink(proc/'ns/mnt'),runtime_mount=line,original_sha256=expected)
    if replace_receipt:replace_owned_absolute(Path('/'),replace_receipt)
    result=ensure_alias(Path('/'),expected)
    for pid in pids:
        image=Path('/proc')/pid/'root/ios-mount'/SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib'
        assert sha(image)==expected
    if baseline_path:authenticate_lifetimes(baseline_path)
    print(json.dumps(dict(alias=result,views=views)))

def verify_idle(evidence=None, baseline_path=None):
    global E
    old=ROOT/'.cache/evidence/display-backboardd-hid-parent-20261029-r2'
    E=evidence or ROOT/'.cache/evidence/display-backboardd-hid-alias-20261029-r3'
    prior=json.loads((old/'provider-final-verification.json').read_text())
    actual=compare_installed(prior['installed'],record('final-installed-hashes',D+['sha256sum',*prior['installed']]))
    save('provider-final-verification',dict(passed=True,installed=actual,snapshot_sha256=sha(PROVIDER/'snapshot.json')))
    retained=json.loads((old/'retained-identities.json').read_text())
    if baseline_path:
        rows=json.loads(record('retained-identities',D+['python3','/workspace/tools/run_display_hid_aux.py','identity','--baseline',str(baseline_path)]))
    else:
        rows=json.loads(record('retained-identities',retained['command']))
        baseline=json.loads(retained['stdout'])
        for pid in (2545,2560):
            before=next(r for r in baseline if r['pid']==pid)
            after=next(r for r in rows if r['pid']==pid)
            assert all(before[k]==after[k] for k in ('birth','namespace','argv')) and after['state'] not in ('Z','T','t')
    assert all(all(v.split(':')[1].strip()=='0' for v in r['tracers'].values()) for r in rows)
    record('retained-container',['docker','inspect',OWNER])
    power_state=record('power-unit',['systemctl','--user','show','xsim-display-hid-aux-r1-power.service','-p','ActiveState','-p','MainPID','-p','ExecStart'])
    power_pid=record('power-pid',['systemctl','--user','show','xsim-display-hid-aux-r1-power.service','-p','MainPID','--value']).strip()
    power_process=record('power-process',['cat',f'/proc/{power_pid}/stat',f'/proc/{power_pid}/status',f'/proc/{power_pid}/cmdline'])
    before_power=json.loads((old/'power-process.json').read_text())['stdout'].splitlines()[0]
    assert power_process.splitlines()[0].rsplit(')',1)[1].split()[19]==before_power.rsplit(')',1)[1].split()[19]
    assert 'ActiveState=active' in power_state
    record('owned-logs-archive',D+['tar','-cf',str(A/(E.name+'-final-logs.tar')),'-C',str(A),'oslog','surface.log','sfb.log','hid.log'])
    record('power-inhibitor',['systemd-inhibit','--list','--no-pager'])
    frozen_inputs=[B/'display-host-bridge-installable-v3',B/'display-hid-touch-property-host-handoff-20261024-sol-r1',B/'native-iokit-power-v68-provider-r1']
    save('input-power-frozen',[frozen(p) for p in frozen_inputs])
    record('power-hash',['sha256sum',str(A/'iokit_power_bridge')])
    sockets=dict(frame_absent=not (A/'frame.sock').exists(),input_absent=not (A/'input.sock').exists(),power_present=(A/'power.sock').exists())
    save('socket-restoration',sockets);assert all(sockets.values())
    originals=json.loads(record('originals-final',D+['python3','/workspace/tools/observe_display_backboardd_hid.py']));assert not originals
    alias=json.loads(record('mount-alias-final',D+['python3','/workspace/tools/run_display_hid_aux.py','alias','--original-sha',sha(B/'host-runtime-mount'/SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib')]+(['--baseline',str(baseline_path)] if baseline_path else [])))
    assert alias['alias']['created'] is False
    record('mount-alias-state',D+['ls','-ld','/ios-mount','/ios-mount-root'],check=False)
    save('owner-verification',dict(server_and_host_birth_namespace_unchanged=True,no_tracers=True,original_launches=len(list(E.glob("attempt*/original-reserved.json"))),acceptance=[False]*4))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['setup','verify','alias','identity']);parser.add_argument('--original-sha');parser.add_argument('--evidence',type=Path);parser.add_argument('--replace-owned-receipt',type=Path);parser.add_argument('--baseline',type=Path);args=parser.parse_args()
    if args.action=='identity':
        if not args.baseline:parser.error('identity requires --baseline')
        print(json.dumps(authenticate_lifetimes(args.baseline)))
    elif args.action=='setup':setup()
    elif args.action=='alias':mount_alias(args.original_sha,args.replace_owned_receipt,args.baseline)
    else:verify_idle(args.evidence,args.baseline)
