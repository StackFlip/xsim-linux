"""Run a measured provider-m1d inventory lifetime on the display owner's tree."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT/'.cache/evidence/clean-build/20261115-one-command-r1'
BASE = Path('/mnt/DATA/xsim-linux-cache/clean-one-command-20261115-r1')
TREE = Path('/mnt/DATA/xsim-linux-cache/clean-m1d-boot-20261115-r3/b')


def run(attempt):
    evidence = EVIDENCE/f'lifetime-{attempt}'
    output = BASE/f'lifetime-{attempt}'
    evidence.mkdir(parents=True, exist_ok=False)
    output.mkdir(parents=True, exist_ok=False)
    def command(label, argv, **kwargs):
        start = time.time()
        result = subprocess.run(argv, capture_output=True, text=True, **kwargs)
        (evidence/(label+'.json')).write_text(json.dumps(dict(command=argv, started_unix=start,
            elapsed_seconds=time.time()-start, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr), indent=2))
        result.check_returncode()
        return result
    command('disk-floor', [sys.executable, 'tools/disk_floor.py'])
    previous = json.loads((ROOT/'.cache/evidence/clean-build/20261115-m1d-repeat-r1/prepare-lifetime-1.json').read_text())['command']
    previous[-1] = previous[-1].replace("A=R.parent/'repeat-prior-pass4'", "A=Path("+repr(str(output/'prior-tree'))+")")
    command('prepare', previous)
    repair = """from pathlib import Path
import json
from tools.prepare_provider_boot_pair import sha
root=Path('/mnt/DATA/xsim-linux-cache/clean-m1d-boot-20261115-r3/b')
old='/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay'
new=str(root/'overlay')
changed=[]
for name in ('configuration','ui-configuration'):
 for p in (root/name).rglob('*'):
  if p.is_file() and not p.is_symlink() and p.suffix in ('.json','.plist','.sh'):
   text=p.read_text()
   if old in text:
    p.write_text(text.replace(old,new)); changed.append(str(p))
 manifest=root/name/'manifest.json'
 data=json.loads(manifest.read_text())
 data.pop('fixed_overlay',None)
 data['generated_files']={n:sha(manifest.parent/n) for n in data['generated_files']}
 manifest.write_text(json.dumps(data,indent=2))
print(json.dumps(changed))
"""
    command('repair-owned-overlay-references',['docker','exec','--user','root','xsim-display','python3','-c',repair])
    environment = os.environ.copy()
    environment.update(json.loads((ROOT/'.cache/evidence/clean-build/20261115-m1d-repeat-r1/baseline-launch.json').read_text())['environment'])
    processes = []
    try:
        for name, argv in (
            ('load', [sys.executable, '-m', 'tools.lifetime_load', str(evidence/'load.jsonl'), str(evidence/'load-stop')]),
            ('container', ['docker','exec','--user','root','xsim-display','python3','-m','tools.darling_file_observer','observe',str(output/'container'),str(TREE/'prefix'),'0.5',str(output/'container-stop'),'/',str(BASE.parent),'/ios-mount-root']),
            ('host', ['docker','run','--rm','--name',f'xsim-clean-inventory-{attempt}','--network','none','--privileged','--pid','host','xsim-native-builder:24.04','nsenter','-t','1','-m','--','/usr/bin/python3','-c',
             "import os; os.chdir("+repr(str(ROOT))+"); from tools.darling_file_observer import observe; observe("+repr(str(output/'host'))+", '', ['/', '/mnt/DATA', '/home'], .5, "+repr(str(output/'host-stop'))+", comm='')"]),
        ):
            stream = (evidence/(name+'.log')).open('w')
            processes.append((name, subprocess.Popen(argv, stdout=stream, stderr=subprocess.STDOUT), argv, stream))
        deadline = time.monotonic()+60
        while not all((output/name/'observer-ready').exists() for name in ('host','container')):
            if time.monotonic()>deadline or any(p.poll() is not None for _,p,_,_ in processes):
                raise RuntimeError('file observer did not become ready')
            time.sleep(.2)
        command('disk-floor-launch',[sys.executable,'tools/disk_floor.py'])
        command('lifetime',[sys.executable,'-m','tools.run_display_fixedroot','launch'],env=environment)
    finally:
        for name in ('host','container'):
            command('stop-'+name,['docker','exec','--user','root','xsim-display','touch',str(output/(name+'-stop'))])
        (evidence/'load-stop').touch()
        for name,p,argv,stream in processes:
            try: rc=p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                p.terminate(); rc=p.wait(timeout=30)
            stream.close()
            (evidence/(name+'-exit.json')).write_text(json.dumps(dict(command=argv,exit_code=rc)))
        command('retain-tree',['docker','exec','--user','root','xsim-display','cp','-a','--reflink=always',str(TREE),str(output/'tree')])
        command('retain-server-logs',['docker','exec','--user','root','xsim-display','sh','-c',f'find {TREE}/prefix -name dserver.log -exec cp {{}} {output}/dserver.log \\;'])
        command('read-permissions',['docker','exec','--user','root','xsim-display','chmod','-R','a+rX',str(output/'host'),str(output/'container')])
        command('idle',['docker','top','xsim-display','-eo','pid,ppid,args'])


if __name__ == '__main__':
    run(int(sys.argv[1]))
