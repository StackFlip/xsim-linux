"""Prepare the display-owned lookup replay, preserving the saved-reply composition."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tools import run_display_savedreply as launcher
from tools.measure_display_render_present import relocate_replay

BASE = Path('/mnt/DATA/xsim-linux-cache')
ROOT = BASE / 'display-sfb-lookup-20261109-r2'
PRIOR = BASE / 'display-springboard-savedreply-20261108-r1'
PREFIX = BASE / 'display-lookup-r2-prefix'
OLD_PREFIX = BASE / 'display-savedreply-prefix'


def command(label, cmd):
    started = time.monotonic()
    result = subprocess.run([str(s) for s in cmd], capture_output=True, text=True)
    launcher.save(ROOT / (label+'.json'), dict(command=cmd, exit_code=result.returncode,
        elapsed_seconds=time.monotonic()-started, stdout=result.stdout, stderr=result.stderr))
    result.check_returncode()


def prepare():
    assert not (ROOT/'configuration').exists() and not PREFIX.exists()
    clone = "import subprocess,pathlib,sys; src,dst=sys.argv[1:]; pathlib.Path(dst).mkdir(); p=subprocess.Popen(['tar','-C',src,'--exclude=./private/var/log/*','--exclude=./.darlingserver.sock','--exclude=./.init.pid*','-cf','-','.'],stdout=subprocess.PIPE); r=subprocess.run(['tar','-C',dst,'-xpf','-'],stdin=p.stdout); p.stdout.close(); assert p.wait()==0 and r.returncode==0"
    command('clone-prefix', ['docker','exec','-u','root','xsim-display','python3','-c',clone,str(OLD_PREFIX),str(PREFIX)])
    replacements = [(PRIOR, ROOT), (OLD_PREFIX, PREFIX)]
    for name in ('configuration','ui-configuration','ui-device','overlay'):
        command('clone-'+name,['cp','-a','--reflink=always',str(PRIOR/name),str(ROOT/name)])
    for name in ('installed-report.json','receiving.json'):
        command('copy-'+name,['cp',str(PRIOR/name),str(ROOT/name)])
    for name in ('configuration','ui-configuration'):
        for p in (ROOT/name).rglob('*'):
            if not p.is_file() or p.is_symlink(): continue
            p.chmod(0o644)
            import plistlib
            if p.suffix == '.plist':
                p.write_bytes(plistlib.dumps(relocate_replay(plistlib.loads(p.read_bytes()),replacements)))
            elif p.suffix == '.json':
                launcher.save(p,relocate_replay(json.loads(p.read_text()),replacements))
        p=ROOT/name/'manifest.json'; m=json.loads(p.read_text())
        m['generated_files']={n:hashlib.sha256((p.parent/n).read_bytes()).hexdigest() for n in m['generated_files']}
        launcher.save(p,m)
    setup = "from pathlib import Path; import shutil,sys; sys.path.insert(0,'/home/sal/dev/xsim-linux'); from tools.prepare_simulator_bootstrap import prepare_device_data,prepare_installd_directories; r=Path(sys.argv[1]); o=Path(sys.argv[2]); (r/'device').mkdir(); [shutil.copy2(p,r/'device'/p.name) for p in (o/'device').iterdir() if p.is_file()]; prepare_device_data(r/'device/data'); prepare_installd_directories(r/'device/data')"
    command('prepare-device',['docker','exec','-u','root','xsim-display','python3','-c',setup,str(ROOT),str(PRIOR)])
    command('device-owner',['docker','exec','-u','root','xsim-display','chown','-R','1000:1000',str(ROOT/'device'),str(ROOT/'ui-device')])
    for name in ('logs','ui-logs'): (ROOT/name).mkdir(exist_ok=True)
    (ROOT/'server-log-level').write_text('warning\n')
    launcher.save(ROOT/'composition.json',dict(prior=str(PRIOR),prefix=str(PREFIX),provider_set_changed=True,
        host_provider=str(ROOT/'provider'),server_log_level='warning'))


if __name__ == '__main__':
    if sys.argv[1] == 'prepare': prepare()
    elif sys.argv[1] == 'cpu':
        while not (ROOT/'launcher-result.json').exists():
            with (ROOT/'cpu-supplement.jsonl').open('a') as stream:
                stream.write(json.dumps(dict(unix=time.time(), **launcher.process_cpu()))+'\n')
            time.sleep(10)
    else:
        os.environ['XSIM_DISPLAY_HOST_PROVIDER']=str(ROOT/'provider')
        sys.exit(launcher.main(ROOT,PREFIX))
