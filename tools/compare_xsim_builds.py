"""Compare complete provider bytes, retaining exact differing byte ranges."""
import hashlib
import json
from pathlib import Path
import sys


def difference(left,right):
    a,b=Path(left).read_bytes(),Path(right).read_bytes()
    spans=[]; start=None
    for i in range(max(len(a),len(b))):
        changed=a[i:i+1]!=b[i:i+1]
        if changed and start is None:start=i
        if not changed and start is not None:
            spans.append([start,i]);start=None
    if start is not None:spans.append([start,max(len(a),len(b))])
    return dict(identical=a==b,left_sha256=hashlib.sha256(a).hexdigest(),right_sha256=hashlib.sha256(b).hexdigest(),
                left_size=len(a),right_size=len(b),ranges=spans)


def compare(left,right):
    return {p.name:difference(p,Path(right)/p.name) if (Path(right)/p.name).is_file() else {'missing':True}
            for p in sorted(Path(left).iterdir()) if p.is_file() and p.name!='snapshot.json'}


if __name__=='__main__':
    Path(sys.argv[3]).write_text(json.dumps(compare(sys.argv[1],sys.argv[2]),indent=2)+'\n')
