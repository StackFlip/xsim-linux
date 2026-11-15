"""Record installed Darling tree bytes and Unix metadata for image comparison."""
import hashlib
import json
import os
from pathlib import Path
import stat


def inventory(roots):
    rows={}
    for root in map(Path,roots):
        paths=[root,*root.rglob('*')] if root.is_dir() else [root]
        for p in paths:
            if not p.exists() and not p.is_symlink():continue
            s=p.lstat()
            row=dict(mode=oct(stat.S_IMODE(s.st_mode)),uid=s.st_uid,gid=s.st_gid,type=stat.S_IFMT(s.st_mode))
            if p.is_symlink():row['link']=os.readlink(p)
            elif p.is_file():
                with p.open('rb') as f:row['sha256']=hashlib.file_digest(f,'sha256').hexdigest()
            rows[str(p)]=row
    return rows

if __name__=='__main__':
    import sys
    print(json.dumps(inventory(sys.argv[1:]),sort_keys=True))
