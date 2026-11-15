"""Receipts for desktop capture qualification and retained display device data."""
from tools.display_container import container_name
import json
import os
from pathlib import Path
import subprocess
import time


def command(root, name, args, **kwargs):
    started = time.time()
    result = subprocess.run(list(map(str, args)), capture_output=True, text=True, **kwargs)
    (Path(root)/(name+'.json')).write_text(json.dumps(dict(command=list(map(str,args)),
        exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr,
        started_unix=started, elapsed_seconds=time.time()-started), indent=2)+'\n')
    result.check_returncode()
    return result


def snapshot(root, phase):
    root = Path(root)
    target = root/'data-snapshots'/phase
    if target.exists():
        raise FileExistsError(target)
    # Live data is copied without changing its owner or contents. Migration copy
    # is a file-by-file reflink, not an atomic btrfs subvolume snapshot.
    prefix = [] if Path('/.dockerenv').exists() else ['docker','exec','--user','root',container_name()]
    command(root, 'snapshot-mkdir-'+phase, prefix+['mkdir','-p',target])
    for name in ('device', 'ui-device'):
        command(root, 'snapshot-'+phase+'-'+name, prefix+['cp','-a','--reflink=always',root/name,target/name])
    command(root, 'snapshot-size-'+phase, prefix+['du','-sb',target])


def qualify_desktop(root, display):
    root = Path(root)
    env = dict(os.environ, DISPLAY=display)
    # This disposable X11 window receives no synthetic input.
    window = subprocess.Popen(['xmessage','-name','xsim-capture-qualification','-geometry','160x80+0+0','Capture qualification'],env=env,stdout=subprocess.DEVNULL,stderr=(root/'qualification-window.stderr').open('w'))
    try:
        end = time.monotonic()+5
        while time.monotonic()<end:
            tree = subprocess.run(['xwininfo','-root','-tree'],env=env,capture_output=True,text=True)
            found = next((line.split()[0] for line in tree.stdout.splitlines() if 'xsim-capture-qualification' in line), None)
            if found:
                command(root, 'desktop-capture-qualification', ['import','-window',found,root/'desktop-capture-qualification.png'],env=env,timeout=20)
                return
            time.sleep(.1)
        raise RuntimeError('desktop qualification window absent on '+display)
    finally:
        window.terminate()
        window.wait(timeout=5)
