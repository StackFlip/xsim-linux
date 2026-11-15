"""Classify passive lifetime file events; retain missing/transient evidence."""
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
from tools.mapped_file_identity import mapped_file_identity
from tools.darling_file_observer import load_events, package_index, classify, DARLING_ROOT


def collect(events, selected=None):
    paths={}
    for event in events:
        path=event.get('path')
        if not path or not path.startswith('/') or event.get('ev') not in ('open','exec','map','mapx','exe','fd'):
            continue
        if event.get('pid') == 0:continue
        if selected is not None and event.get('pid') not in selected:continue
        paths.setdefault(path,set()).add(event['ev'])
    return paths


def descendants(events, seeds):
    parents={e['pid']:e.get('ppid') for e in events if e.get('ev') in ('actor','ancestry')}
    result=set(seeds)
    while True:
        new={pid for pid,parent in parents.items() if parent in result}-result
        if not new:return result
        result.update(new)


def analyze(root, prefix, stock, stage, provider, output, host_seed):
    root,output=Path(root),Path(output)
    container=list(load_events(root/'container/events.jsonl'))
    host=list(load_events(root/'host/events.jsonl'))
    if int(host_seed)==0:
        launch=json.loads((root/'tree/launch.json').read_text())
        seeds=[e['pid'] for e in host if e.get('ev')=='start' and 'tools.run_display_fixedroot' in ' '.join(e.get('argv') or []) and 'launch' in (e.get('argv') or [])]
    else: seeds=[int(host_seed)]
    index, shipped=package_index(stock)
    mapping=json.loads((Path(provider)/'handoff.json').read_text())
    provider_paths={v:k for k,v in mapping['host_install_mapping'].items()}
    provider_paths.update({str(Path(prefix).parent/'overlay'/v):k for k,v in mapping['overlay_install_mapping'].items()})
    paths=collect(container)
    host_paths=collect(host,descendants(host,seeds))
    all_paths=[('container',p,k) for p,k in paths.items()]+[('host',p,k) for p,k in host_paths.items()]
    rows=[]
    hash_cache={}
    package_files={}
    for listing in Path('/var/lib/dpkg/info').glob('*.list'):
        for entry in listing.read_text(errors='replace').splitlines():
            package_files.setdefault(entry,listing.name[:-5])
    package_versions={}
    result=subprocess.run(['dpkg-query','-W','-f=${binary:Package}\t${Version}\n'],capture_output=True,text=True,check=True)
    for line in result.stdout.splitlines():
        name,version=line.split('\t',1);package_versions[name]=version
    for domain,path,kinds in sorted(all_paths):
        live=Path(path) if domain=='host' else Path('/proc/1/root')/path.lstrip('/')
        # This analyzer runs inside the display container; host files share the canonical bind paths.
        if domain=='container':live=Path(path)
        if path.startswith('/Volumes/SystemRoot/'):
            live=Path(path.removeprefix('/Volumes/SystemRoot'))
        try: resolved=str(live.resolve())
        except OSError: resolved=path
        record=dict(domain=domain,path=path,uses=','.join(sorted(kinds)),category='',package='',source='',recipe='',sha256='',size='',note='')
        if path.startswith(('/proc/','/sys/','/dev/')):
            record.update(category='generated',recipe='kernel virtual filesystem')
        elif '/ios-mount' in path or '/RuntimeRoot/' in path or 'iOS 26.5.simruntime' in path or '/apple-system26/' in path or '/ios-mount' in resolved or '/apple-system26/' in resolved:
            record.update(category='Apple',recipe='read-only runtime image')
        elif path in provider_paths:
            record.update(category='provider',source=provider_paths[path],recipe='tools/build_xsim.sh')
        else:
            kind, canonical=classify(path,prefix,index)
            if canonical in provider_paths:
                record.update(category='provider',source=provider_paths[canonical],recipe='tools/build_xsim.sh')
            elif kind=='darling':
                record.update(category='Darling',package=','.join(index[canonical]),source=canonical,recipe='tools/build_clean_darling_core.sh')
                rel=canonical.lstrip('/')
                record['note']='source build path present' if any((p/rel).exists() for p in Path(stage).iterdir()) else 'source build path absent'
            elif path.startswith(('/mnt/DATA/','/home/sal/dev/xsim-linux/','/workspace/')):
                record.update(category='ours',note='recipe attribution pending')
            else:
                package=package_files.get(str(live)) or package_files.get(resolved)
                record.update(category='third-party',package=package or '',source=package_versions.get(package,''),note='installed distribution package' if package else 'no package or recipe identified')
        if live.is_file():
            try:
                record['size']=live.stat().st_size
                if record['category']!='generated' and live.stat().st_size <= 256*1024*1024:
                    identity=(live.stat().st_dev,live.stat().st_ino,live.stat().st_size,live.stat().st_mtime_ns)
                    if identity not in hash_cache:
                        with live.open('rb') as stream: hash_cache[identity]=hashlib.file_digest(stream,'sha256').hexdigest()
                    record['sha256']=hash_cache[identity]
                if live.is_symlink():record['note']+='; link='+os.readlink(live)
            except OSError as e:record['note']+='; '+str(e)
        else:record['note']+='; absent or not a regular file at analysis'
        rows.append(record)
    packages={}
    retained=[]
    for row in rows:
        if row['category']=='third-party' and row['package']:
            key=(row['domain'],row['package'])
            if key not in packages:
                summary=dict(row);summary.update(path='package:'+row['package'],sha256='',size='',note='Observed files listed in inventory-files.tsv');packages[key]=summary
        else:retained.append(row)
    with output.with_name('inventory-files.tsv').open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(rows)
    rows=retained+list(packages.values())
    with output.open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(rows)
    counts={c:sum(r['category']==c for r in rows) for c in {r['category'] for r in rows}}
    output.with_suffix('.summary.json').write_text(json.dumps(dict(counts=counts,host_selected=len(descendants(host,seeds))),indent=2))


def inspect_process(pid):
    proc = Path('/proc')/str(pid)
    return [dict(path=fields[5], **mapped_file_identity(proc, fields))
            for line in (proc/'maps').read_text().splitlines()
            if len(fields := line.split(maxsplit=5)) == 6 and fields[5].startswith('/')]


if __name__=='__main__':
    if sys.argv[1] == '--inspect-process':
        print(json.dumps(inspect_process(int(sys.argv[2])), indent=2))
    else:
        analyze(*sys.argv[1:])
