"""Replay retained lifetime events with mount-aware aliases and package ownership."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from collections import Counter
from tools.darling_file_observer import load_events, package_index, classify, DARLING_ROOT
from tools.inventory_xsim import descendants

BASE=Path('/mnt/DATA/xsim-linux-cache')
TREE=BASE/'clean-m1d-boot-20261115-r3/b'
REPO=Path('/home/sal/dev/xsim-linux')
PROVIDER=BASE/'clean-source-conversion-20261112-r1/provider-m1d'


def canonical(path, event, mounts, root_dev):
    path=path.removesuffix(' (deleted)')
    info=mounts.get(event.get('mnt'),{})
    if info.get('internal') and event.get('dev')==root_dev:
        path=DARLING_ROOT+path
    elif info.get('fstype')=='btrfs' and info.get('root','').startswith('/xsim-linux-cache'):
        mount=info['mount_point']
        if path==mount or path.startswith(mount+'/'):
            path='/mnt/DATA'+info['root']+path[len(mount):]
    path=path.removeprefix('/Volumes/SystemRoot') or '/'
    alias=str(BASE/'display-recorder-composition-20261109-r8/overlay')
    if path.startswith(alias+'/'):path=str(TREE/'overlay')+path[len(alias):]
    return path.replace('\\040',' ')


def main(capture, output):
    capture,output=Path(capture),Path(output);output.mkdir(exist_ok=True,parents=True)
    index,_=package_index(BASE/'clean-darling-core-20261112-r1/stock-debs')
    handoff=json.loads((PROVIDER/'handoff.json').read_text())
    provider={v:k for k,v in handoff['host_install_mapping'].items()}
    provider.update({str(TREE/'overlay'/v):k for k,v in handoff['overlay_install_mapping'].items()})
    rows={};unresolved=[]
    for domain in ('container','host'):
        events=list(load_events(capture/domain/'events.jsonl'))
        seeds=[e['pid'] for e in events if e['ev']=='start' and 'tools.run_display_fixedroot' in ' '.join(e.get('argv') or []) and 'launch' in (e.get('argv') or [])]
        selected=descendants(events,seeds) if domain=='host' else None
        mounts={e['mnt']:e.get('info') or {} for e in events if e['ev']=='mount'}
        root_dev=json.loads((capture/domain/'observer-receipt.json').read_text())['root_dev']
        raw=subprocess.check_output((['docker','exec','xsim-display'] if domain=='container' else [])+['dpkg-query','-W','-f=${binary:Package}\t${Version}\n'],text=True)
        versions=dict(x.split('\t',1) for x in raw.splitlines())
        listings=subprocess.check_output((['docker','exec','xsim-display'] if domain=='container' else [])+['python3','-c',"import pathlib,json;print(json.dumps({p.name[:-5]:p.read_text().splitlines() for p in pathlib.Path('/var/lib/dpkg/info').glob('*.list')}))"],text=True)
        packages={p:k for k,paths in json.loads(listings).items() for p in paths}
        for e in events:
            path=e.get('path') or ''
            if e['ev'] not in ('open','exec','map','mapx','exe','fd') or not path.startswith('/') or not e.get('pid'):continue
            if selected is not None and e['pid'] not in selected:continue
            path=canonical(path,e,mounts,root_dev)
            live=Path(path)
            if domain=='container' and not path.startswith(('/mnt/','/home/')):
                pid=subprocess.check_output(['docker','inspect','-f','{{.State.Pid}}','xsim-display'],text=True).strip() if 'container_pid' not in locals() else container_pid
                container_pid=pid;live=Path('/proc')/pid/'root'/path.lstrip('/')
            try: resolved=str(live.resolve())
            except OSError:resolved=str(live)
            # Symlink resolution supplies Apple identity and removes duplicate overlays.
            if '/RuntimeRoot/' in resolved or '/apple-system26/' in resolved or '/ios-mount' in resolved or '.simruntime/' in path:
                suffix=(resolved.split('/RuntimeRoot/',1)[-1] if '/RuntimeRoot/' in resolved else path.split('/RuntimeRoot/',1)[-1])
                key=('Apple',suffix);category='Apple';source='read-only runtime';recipe='never copied'
            else:
                kind,cp=classify(path,str(TREE/'prefix'),index)
                name=provider.get(path) or provider.get(cp)
                package=packages.get(path) or packages.get(resolved)
                source=recipe=''
                if name:
                    category='provider';key=(category,name);source=str(PROVIDER/name);recipe='tools/build_xsim.sh'
                    live=PROVIDER/name
                elif kind=='darling':
                    category='Darling';key=(category,cp);source=','.join(index[cp]);recipe='tools/build_clean_darling_core.sh'
                elif path.startswith(('/proc/','/sys/','/dev/','/run/','/tmp/')) or any(x in path for x in ('/device/','/ui-device/','/private/var/','/frames/','/logs/','/ui-logs/','/__pycache__/','.pyc')):
                    category='generated';key=(category,path);source='lifetime or kernel state';recipe='generated during lifetime'
                elif package:
                    category='third-party';key=(domain,category,path);source=package+' '+versions.get(package,'');recipe='distribution package'
                elif path.startswith(str(REPO)) or path.startswith('/workspace/'):
                    category='ours';key=(category,path.replace('/workspace',str(REPO)));source=path;recipe='repository source' if live.is_file() else ''
                elif path.startswith(str(BASE)):
                    category='ours';key=(category,path);source=path
                else:
                    category='unresolved';key=(domain,path);source=path
            row=rows.setdefault(key,dict(category=category,path=key[-1],domain=domain,aliases=set(),uses=set(),source=source,recipe=recipe,sha256='',size='',note=''))
            row['aliases'].add(e['path']);row['uses'].add(e['ev'])
            if not row['sha256'] and category not in ('generated','Apple'):
                try:
                    if live.is_file() and live.stat().st_size < 256*1024*1024:
                        row['size']=live.stat().st_size
                        with live.open('rb') as f:row['sha256']=hashlib.file_digest(f,'sha256').hexdigest()
                except OSError:pass
    for row in rows.values():
        row['aliases']='|'.join(sorted(row['aliases']));row['uses']=','.join(sorted(row['uses']))
    values=sorted(rows.values(),key=lambda r:(r['category'],r['path']))
    with (output/'inventory-files.tsv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(values[0]),delimiter='\t');w.writeheader();w.writerows(values)
    (output/'inventory.summary.json').write_text(json.dumps(dict(counts=dict(Counter(r['category'] for r in values))),indent=2))

if __name__=='__main__':main(*sys.argv[1:])
