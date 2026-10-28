#!/usr/bin/env python3
"""Receive a frozen correction on bootstrap; retain a trace-free original run."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools import run_bootstrap_lsd_user_container as c
from tools.run_simulator_bootstrap import verify_snapshot
DATA=c.LARGE
OUT=DATA/'bootstrap-lsd-resource-consumer-20261028-r1'
SENDER=DATA/'native-lsd-resource-identifier-20261028-r1/frozen-receiving/provider'
SENDER_PIN='b5b08f266d2accbef088c7ceca2b8b9e18d702996b45266e31d213b9a70cf8f8'
ROLLBACK_PIN='252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8'
ADAPTERS={'libxsim_kernel.dylib':'c60c2744e0e6051f852358d7c7e7b82aa0713b149a1c11c26c553897589f4660',
          'libxsim_kernel_sim.dylib':'a55b29acfc0861103aca7967e1f2aa8c31864090d46d8b0757d967dddbf7ae52'}
PREFIX=DATA/'brip'

def complete(path,pin):
    assert c.sha(path/'snapshot.json')==pin
    manifest=verify_snapshot(path)
    actual={str(p.relative_to(path)) for p in path.rglob('*') if p.is_file()}
    assert actual==set(manifest['files'])|{'snapshot.json'}, 'incomplete manifest'
    return manifest

def dependencies_match(sender,base):
    changed=[]
    for name in c.owned_state('candidate')['providers']:
        if sender['files'][name]!=base['files'][name]:changed.append(name)
    assert set(changed)==set(ADAPTERS),changed
    for name,pin in ADAPTERS.items():assert sender['files'][name]==pin
    return changed

def freeze(path,metadata):
    metadata.update(runtime_apple_files_modified=False,files={str(p.relative_to(path)):c.sha(p) for p in path.rglob('*') if p.is_file() and p!=path/'snapshot.json'})
    c.save(path/'snapshot.json',metadata)
    for p in path.rglob('*'):
        if p.is_file():p.chmod(p.stat().st_mode & ~0o222)
    complete(path,c.sha(path/'snapshot.json'))

def replace(value,old,new):
    if isinstance(value,str):return value.replace(str(old),str(new)).replace(str(DATA/'b54p'),str(PREFIX))
    if isinstance(value,list):return [replace(v,old,new) for v in value]
    if isinstance(value,dict):return {k:replace(v,old,new) for k,v in value.items()}
    return value

def relative_runtime_link(path, target):
    """Keep host escape semantics when Darling follows overlay links."""
    return os.path.relpath(target, Path(path).parent)


def repair_overlay_links(overlay, receipt, reverse=False):
    """Reversible authored link repair; never writes a runtime target."""
    overlay=Path(overlay);receipt=Path(receipt)
    if reverse:
        record=json.loads(receipt.read_text())
        for row in record:
            path=overlay/row['path']
            assert os.readlink(path)==row['new']
            path.unlink();path.symlink_to(row['old'])
        return
    assert not receipt.exists()
    record=[]
    for path in overlay.rglob('*'):
        if path.is_symlink() and os.readlink(path).startswith('/ios-mount-root/'):
            old=os.readlink(path);new=relative_runtime_link(path,old)
            record.append(dict(path=str(path.relative_to(overlay)),old=old,new=new,
                               old_sha256=__import__('hashlib').sha256(old.encode()).hexdigest(),
                               new_sha256=__import__('hashlib').sha256(new.encode()).hexdigest()))
    c.save(receipt,record)
    for row in record:
        path=overlay/row['path'];path.unlink();path.symlink_to(row['new'])


def prepare():
    sender=complete(SENDER,SENDER_PIN)
    rollback=complete(SENDER.parent/'rollback',ROLLBACK_PIN)
    state=c.owned_state('candidate');base=Path(state['source_snapshot']);baseline=complete(base,state['source_snapshot_sha256'])
    changed=dependencies_match(sender,baseline)
    build=json.loads((SENDER/'build/adapter-build.json').read_text())
    assert build['changed_objects']==['filesystem.o']
    for n,digest in build['object_sha256'].items():
        # Sender names historical aliases for a few unchanged objects.
        assert digest in sender['files'].values()
    assert all(baseline['files'][n]==rollback['files'][n] for n in state['providers'])
    provider=OUT/'provider';shutil.copytree(base,provider)
    for n in ADAPTERS:
        (provider/n).chmod(0o644);shutil.copyfile(SENDER/n,provider/n)
    (provider/'snapshot.json').unlink()
    # Freeze the whole sender as provenance, retaining its sources and build pins.
    shutil.copytree(SENDER,provider/'received-sender')
    c.save(provider/'receiving-provenance.json',dict(sender=str(SENDER),sender_sha256=SENDER_PIN,base=str(base),base_sha256=state['source_snapshot_sha256'],rollback_sender_sha256=ROLLBACK_PIN,changed=changed,build=build))
    freeze(provider,dict(kind='Bootstrap corrected resource identifiers',sender_sha256=SENDER_PIN,base_sha256=state['source_snapshot_sha256']))
    rollback_out=OUT/'rollback';shutil.copytree(Path(c.owned_state('accepted')['source_snapshot']),rollback_out)
    complete(rollback_out,c.owned_state('accepted')['source_snapshot_sha256'])
    assert not PREFIX.exists()
    c.run('clone-prefix',['cp','-a','--reflink=always',state['names']['prefix'],str(PREFIX)])
    marker=PREFIX/'.init.pid'
    if marker.exists():marker.rename(PREFIX/'.init.pid.retained-copy')
    c.run('clone-bridge',['cp','-a','--reflink=always',state['names']['prefix']+'-bridge',str(PREFIX)+'-bridge'])
    old=Path(state['configuration']).parent
    for name in ['overlay','configuration','device']:
        c.run('clone-'+name,['cp','-a','--reflink=always',str(old/name),str(OUT/name)])
    # Relative original-image links must retain their exact read-only targets.
    for p in (OUT/'overlay').rglob('*'):
        if p.is_symlink():
            original=old/'overlay'/p.relative_to(OUT/'overlay')
            target=original.resolve(strict=True)
            p.unlink();p.symlink_to(relative_runtime_link(p,target))
    adapter=OUT/'overlay/usr/lib/system/libxsim_kernel.dylib'
    adapter.unlink();shutil.copyfile(provider/'libxsim_kernel_sim.dylib',adapter)
    for p in (OUT/'configuration').rglob('*'):
        if p.suffix=='.plist':p.write_bytes(plistlib.dumps(replace(plistlib.loads(p.read_bytes()),old,OUT),sort_keys=False))
        elif p.suffix=='.json':c.save(p,replace(json.loads(p.read_text()),old,OUT))
    spec=replace(json.loads((c.OLD/'future-run-spec.json').read_text()),old,OUT)
    spec['manifest_sha256']=c.sha(OUT/'configuration/manifest.json');spec['job_sha256']=c.sha(OUT/'configuration/jobs/com.apple.lsd.plist')
    c.save(OUT/'run-spec.json',spec)
    state.update(source_snapshot=str(provider),source_snapshot_sha256=c.sha(provider/'snapshot.json'),configuration=str(OUT/'configuration'),run_spec=str(OUT/'run-spec.json'))
    state['names'].update(prefix=str(PREFIX),overlay=str(OUT/'overlay'))
    state['providers'].update(ADAPTERS)
    c.save(OUT/'candidate-state.json',state)
    source=OUT/'source';source.mkdir()
    for name in ['tools/receive_bootstrap_resource_identifier.py','tools/run_bootstrap_lsd_user_container.py','tests/test_bootstrap_resource_identifier_receiving.py','tests/test_bootstrap_lsd_user_container.py']:
        p=source/name;p.parent.mkdir(exist_ok=True);shutil.copyfile(ROOT/name,p)
    freeze(source,dict(kind='Exact receiving controller sources'))
    c.save(OUT/'consumer-refusal.json',dict(attached=False,reason='Full CSI consumer renderer is unimplemented and unqualified. Trace-free fallback selected; no return bytes, parser, constructor or CFData inference.'))

def execution_paths(prepared, output):
    assert prepared.resolve()!=output.resolve(), 'fresh execution output required'
    assert (prepared/'candidate-state.json').is_file()
    output.mkdir(parents=True,exist_ok=False)
    return prepared/'candidate-state.json', output


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--client-identity-observation',action='store_true')
    parser.add_argument('--prepared-root',type=Path,default=OUT)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if not args.prepare and args.output is None:parser.error('--output is required for execution')
    if args.prepare:
        assert args.output is None and args.prepared_root==OUT
        return prepare()
    state,output=execution_paths(args.prepared_root,args.output)
    c.OUT=output;c.POWER=DATA/'bootstrap-lsd-user-container-20261028-r1/power.sock'
    c.PARENT_START_OBSERVATION=True
    c.CLIENT_IDENTITY_OBSERVATION=args.client_identity_observation
    c.CANDIDATE_STATE=state;c.POST_HELPER_SECONDS=180;c.LIVE_RUNTIME=True
    c.run('owner-before-staging',c.inner('inspect'))
    c.run('stage-runtime',c.inner('stage-runtime','candidate'))
    try:c.measure()
    finally:
        c.run('reverse-runtime',c.inner('reverse-runtime','candidate'),check=False)
        c.run('final-settled',['python3','-B',str(ROOT/'tools/run_bootstrap_lsd_user_container.py'),'--verify-restored']+c.control_options(),240,False)

if __name__=='__main__':main()
