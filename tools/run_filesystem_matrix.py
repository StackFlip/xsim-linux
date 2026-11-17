"""Serial private-filesystem lifetime matrix using the existing Qt controller."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE = Path('/mnt/DATA/xsim-linux-cache/fs1')
E = Path('/home/sal/dev/xsim-linux/.cache/evidence/robustness/20261116-filesystems-r2')
CONTAINER = 'xsim-clean-fs-r2'

def record(label, args, **kwargs):
    started = time.time()
    p = subprocess.run(list(map(str, args)), capture_output=True, text=True, **kwargs)
    value = dict(command=list(map(str,args)), exit_code=p.returncode, stdout=p.stdout,
                 stderr=p.stderr, started_unix=started, elapsed_seconds=time.time()-started)
    (E/(label+'.json')).write_text(json.dumps(value, indent=2))
    p.check_returncode()
    return value

def container(label, args):
    return record(label, ['docker','exec','-u','root',CONTAINER,*args])

def verify(output):
    output=Path(output)
    receipt=json.loads((output/'receipt.json').read_text())
    bad=[]
    for name,row in receipt['outputs'].items():
        p=output/name
        if 'sha256' in row:
            with p.open('rb') as stream:
                digest=hashlib.file_digest(stream,'sha256').hexdigest()
            if digest!=row['sha256']:bad.append(name)
        elif os.readlink(p)!=row['symlink']:bad.append(name)
    if bad:raise ValueError(bad)
    return dict(records=len(receipt['outputs']),bad=bad)

def prepare(fs, kind):
    label=fs+'-'+kind
    root=BASE/fs
    source=Path('/mnt/DATA/xsim-linux-cache/ip2/b3') if kind=='old' else BASE/'b1'
    output=root/kind
    if not output.exists():
        output.mkdir(parents=True)
        record(label+'-copy',['cp','-a','--reflink=auto',str(source)+'/.',output])
    for name in (() if (E/(fs+'-verify.json')).exists() and kind=='old' else ('tools/prepare_clean_boot.py','tools/display_data_snapshots.py')):
        record(label+'-restore-'+Path(name).stem,['cp',source/'controller'/name,output/'controller'/name])
    record(label+'-restore-bindings',['cp',source/'validators/bindings.json',output/'validators/bindings.json'])
    prior=E/(fs+'-verify.json')
    if kind=='old' and prior.exists() and json.loads(prior.read_text()).get('exit_code')==0:
        (E/(label+'-verify.json')).write_text(prior.read_text())
    else:
        (E/(label+'-verify.json')).write_text(json.dumps(verify(output),indent=2))
    # Explicit controller portability fixes; provider bytes are untouched.
    for name in ('prepare_clean_boot.py','display_data_snapshots.py','run_display_minutetimer.py'):
        record(label+'-controller-'+name,['cp',Path(__file__).parent/name,output/'controller/tools'/name])
    bindings=output/'validators/bindings.json'
    rows=json.loads(bindings.read_text())
    for row in rows:row['target']=str(output/'validators'/Path(row['target']).name)
    bindings.write_text(json.dumps(rows,indent=2))
    system=root/'system'
    container(label+'-system',['sh','-c',f'mkdir -p {system}; if [ ! -d {system}/darling ]; then cp -a --reflink=auto /usr/libexec/darling {system}/darling; cp -a /usr/bin {system}/bin; fi; mount --bind {system}/darling /usr/libexec/darling; mount --bind {system}/bin /usr/bin'])
    tree=root/('t'+kind)
    if not (tree/'installed-report.json').exists():
        container(label+'-prepare',['sh','-c',f'cd {output}/controller && python3 -B -m tools.prepare_clean_boot {output} {tree} --resume'])
    return output,tree

def live_servers(text):
    rows = [line.split(None,3) for line in text.splitlines()[1:]]
    return [line for line in rows if len(line)>=3 and line[2]=='darlingserver' and not line[1].startswith('Z')]

def run_one(fs,kind):
    label=fs+'-'+kind
    output,tree=prepare(fs,kind)
    while True:
        names=record(label+'-rebase-list',['docker','ps','--filter','name=xsim-rebase-','--format','{{.Names}}'])['stdout'].splitlines()
        active=[]
        for name in names:
            rows=record(label+'-rebase-'+name,['docker','top',name,'-eo','pid,stat,comm,args'])['stdout'].splitlines()[1:]
            active += live_servers('PID STAT COMMAND COMMAND\n'+'\n'.join(rows))
        if not active:break
        with (E/'report.md').open('a') as f:f.write('\nWaiting for rebase live server: '+repr(active)+'\n')
        time.sleep(30)
    record(label+'-disk',[sys.executable,'/home/sal/dev/xsim-linux/tools/disk_floor.py'])
    (E/(label+'-pins.json')).write_text(json.dumps(dict(provider_sha256=hashlib.sha256((output/'provider/snapshot.json').read_bytes()).hexdigest(),build_receipt_sha256=hashlib.sha256((output/'receipt.json').read_bytes()).hexdigest()),indent=2))
    env=dict(os.environ, PYTHONPATH=str(output/'controller'), PYTHONDONTWRITEBYTECODE='1',
        XSIM_BUILD_OUTPUT=str(output),XSIM_DISPLAY_CONTAINER=CONTAINER,XSIM_RENDER_OUTPUT=str(tree),
        XSIM_RENDER_PREFIX=str(tree/'prefix'),XSIM_DISPLAY_HOST_PROVIDER=str(output/'display'),
        XSIM_FRAME_INTERVAL='10',XSIM_PREFERENCES_WATCH='1',XSIM_PREFERENCES_FOLLOW_HANDSHAKE='1',
        XSIM_CLEAN_GATE='0',XSIM_SETTINGS_INTERACT='1',XSIM_SETTINGS_SECOND_BOOT='1',
        XSIM_REGISTRATION_ONLY='0',XSIM_DISPLAY_KEEP_SERVING='1',XSIM_DISPLAY_SYSTEMSTATUS='1',
        XSIM_DISPLAY_FRAME_CAPTURE='1',XSIM_DISPLAY_DATA_SNAPSHOTS='1')
    # Host controller runs in this container's mount namespace and host chroot.
    value=record(label+'-lifetime',[sys.executable,'-B','-m','tools.run_display_fixedroot','launch'],cwd=output/'controller',env=env)
    result=json.loads((tree/'fixedroot-result.json').read_text())
    with (E/'report.md').open('a') as f:f.write('\n'+label+': '+json.dumps(result)+'; wall '+str(value['elapsed_seconds'])+'s.\n')

if __name__=='__main__':
    if sys.argv[1]=='verify':print(json.dumps(verify(sys.argv[2])))
    else:run_one(*sys.argv[1:3])
