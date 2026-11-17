"""Copy an existing build locally, then apply and verify a new build's receipt."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tools.run_filesystem_matrix import verify


def copy_build(previous, source, destination, *, hardlink=False):
    previous, source, destination = map(Path, (previous, source, destination))
    if destination.exists():
        raise FileExistsError(destination)
    subprocess.run(['cp','-al' if hardlink else '-a', *([] if hardlink else ['--reflink=auto']),previous,destination],check=True)
    receipt=json.loads((source/'receipt.json').read_text())
    before=json.loads((previous/'receipt.json').read_text())['outputs']
    changed=[]
    for name,row in receipt['outputs'].items():
        target=destination/name
        if before.get(name)==row and not name.startswith(('controller/', 'validators/bindings.json')):
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        target.unlink(missing_ok=True)
        if 'symlink' in row:
            target.symlink_to(row['symlink'])
        else:
            shutil.copy2(source/name,target)
        changed.append(name)
    (destination/'receipt.json').unlink(missing_ok=True)
    shutil.copy2(source/'receipt.json',destination/'receipt.json')
    return dict(changed=changed,verification=verify(destination))

if __name__=='__main__':
    print(json.dumps(copy_build(*sys.argv[1:4], hardlink='--hardlink' in sys.argv[4:]),indent=2))
