"""Freeze/receive the CSStore COPY component only in the kernel owner."""
import argparse
import json
from pathlib import Path
import shutil
import tarfile
from tools import build_memory_entry_copy_v85 as builder
from tools.build_filesystem_identity import verify_snapshot, sha
from tools.memory_entry_store_reply import measure, DMG_SHA
from tools.observe_native_getcwd import record

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
WORK = CACHE / 'native-memory-entry-file-v85'
EVIDENCE = ROOT / '.cache/evidence/native-memory-entry-store-reply-20261103-r4'
PREVIOUS = WORK / 'snapshot'
OLD_PREFIX = CACHE / 'nme85p'
OLD_OVERLAY = CACHE / 'ios26-memory-entry-copy-v85-overlay'
PREFIX = CACHE / 'nme85r2p'
OVERLAY = CACHE / 'ios26-memory-entry-copy-v85-r2-overlay'
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-native']


def save(path, value): path.write_text(json.dumps(value, indent=2) + '\n')


def archive(path, mappings):
    with tarfile.open(path, 'w') as tar:
        for source, target in mappings:
            member = tar.gettarinfo(str(source), arcname=target)
            member.mode = 0o755; member.uid = member.gid = 0; member.uname = member.gname = 'root'
            with source.open('rb') as f: tar.addfile(member, f)


def freeze(snapshot, final=False):
    if snapshot.exists() or not snapshot.resolve().is_relative_to(WORK):
        raise ValueError('fresh owned snapshot path required')
    verify_snapshot(builder.BASE); verify_snapshot(builder.PAIRED); verify_snapshot(PREVIOUS)
    receipt = json.loads((builder.PAIRED / 'installation-receipt.json').read_text())
    host = receipt['host_install_mapping']; overlay = receipt['overlay_install_mapping']
    snapshot.mkdir(parents=True)
    for name in host.keys() | overlay.keys():
        source = builder.PAIRED / name
        if name == 'darlingserver': source = WORK / 'server-r2/build/server/darlingserver'
        elif name in ('libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib'):
            source = WORK / 'adapters-r3' / name
        shutil.copyfile(source, snapshot / name)
    prior = snapshot / 'rollback'; prior.mkdir()
    shutil.copyfile(PREVIOUS / 'darlingserver', prior / 'darlingserver')
    for name in ('libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib'):
        shutil.copyfile(PREVIOUS / name, prior / name)
    host_delta = ['darlingserver', 'libxsim_kernel_base.dylib']
    archive(snapshot / 'install-host-provider.tar', [(snapshot / n, host[n].lstrip('/')) for n in host_delta])
    archive(snapshot / 'rollback/install-prior-host.tar', [(prior / n, host[n].lstrip('/')) for n in host_delta])
    archive(snapshot / 'install-overlay-provider.tar', [(snapshot / 'libxsim_kernel_base_sim.dylib', 'usr/lib/system/libxsim_kernel_base.dylib')])
    archive(snapshot / 'rollback/install-prior-overlay.tar', [(prior / 'libxsim_kernel_base_sim.dylib', 'usr/lib/system/libxsim_kernel_base.dylib')])
    receipt.update(predecessor_server_snapshot=str(builder.BASE), predecessor_server_snapshot_sha256=builder.PIN,
        predecessor_snapshot=str(PREVIOUS), predecessor_snapshot_sha256=sha(PREVIOUS/'snapshot.json'),
        changed_roles=['darlingserver','libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'],
        provider_sha256={n:sha(snapshot/n) for n in host.keys() | overlay.keys()},
        prior_provider_sha256={n:sha(PREVIOUS/n) for n in host.keys() | overlay.keys()},
        original_apple_image_sha256=DMG_SHA,
        receiving_requires='Verify manifest and receipt, install only in own prefix; original lsd/SpringBoard result unmeasured.')
    save(snapshot / 'installation-receipt.json', receipt)
    shutil.copyfile(WORK / 'server-r2/build/build-provenance.json', snapshot / 'build-provenance.json')
    shutil.copyfile(WORK / 'server-r2/protocol-equality.json', snapshot / 'protocol-equality.json')
    shutil.copytree(WORK / 'adapters-r3', snapshot / 'adapter-build')
    with tarfile.open(snapshot / 'server-source.tar.gz', 'w:gz') as tar:
        for name in ('source', 'wrapper'): tar.add(WORK / 'server-r2' / name, arcname=name)
    for name in ('native/anonymous_vm.c', 'native/memory_entry_share_probe.c', 'native/darlingserver/named-copy.h',
        'native/patches/darlingserver-memory-entry-copy-v85.patch', 'native/memory_entry_store_reply_probe.c',
        'tools/memory_entry_store_reply.py', 'tools/build_memory_entry_copy_v85.py',
        'tools/run_memory_entry_copy_v85.py', 'tests/test_memory_entry_store_reply.py', 'tests/named_copy_fixture.c'):
        target = snapshot / 'source' / name; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    if final:
        result = CACHE / 'native-memory-entry-store-reply-20261103-r4/attempt4/result.json'
        measured = json.loads(result.read_text())
        if not measured['copy_component_pass'] or not measured['original_xpc_roundtrip_pass'] or not measured['copy_mapping_modes_pass']:
            raise ValueError('no measured COPY and original libxpc roundtrip pass')
        shutil.copyfile(result, snapshot / 'component-result.json')
    save(snapshot / 'handoff.json', dict(owner='kernel', model='OpenAI gpt-6.1-sol',
        component_qualified=final, original_lsd_replay=False, scope='MAP_MEM_VM_COPY over one readable source VMA; large XPC DATA map; private file SHARE remains unsupported',
        evidence=str(EVIDENCE / 'report.md'), installed_into_other_owners=False))
    save(snapshot / 'snapshot.json', dict(runtime_apple_files_modified=False,
        kind='CSStore memory-entry COPY component' if final else 'unqualified COPY candidate',
        files={str(p.relative_to(snapshot)):sha(p) for p in sorted(snapshot.rglob('*')) if p.is_file()}))
    for p in sorted(snapshot.rglob('*'), reverse=True): p.chmod(0o555 if p.is_dir() else 0o444)
    snapshot.chmod(0o555); verify_snapshot(snapshot)
    return sha(snapshot / 'snapshot.json')


def install(snapshot):
    if PREFIX.exists() or OVERLAY.exists(): raise ValueError('candidate prefix or overlay already exists')
    verify_snapshot(snapshot)
    receipt = json.loads((snapshot / 'installation-receipt.json').read_text())
    receiving = EVIDENCE / 'receiving-r2'
    receiving.mkdir(parents=True, exist_ok=False)
    def run(name, command, timeout=180):
        r=record(receiving,name,command,timeout); r.check_returncode(); return r
    paths = {**receipt['host_install_mapping'],
        **{n:str(OLD_OVERLAY/p) for n,p in receipt['overlay_install_mapping'].items()}}
    result = run('prior-installed', [*DOCKER, 'sha256sum', *paths.values()])
    for (name, _), line in zip(paths.items(),result.stdout.decode().splitlines()):
        if line.split()[0] != receipt['prior_provider_sha256'][name]: raise ValueError('prior installed role differs: '+name)
    run('disk-floor-install',['python3',ROOT/'tools/disk_floor.py'])
    run('stop-prior',[*DOCKER,'env','DPREFIX='+str(OLD_PREFIX),'timeout','30','darling','shutdown'])
    shutil.copytree(OLD_OVERLAY,OVERLAY,symlinks=True)
    for n in receipt['changed_roles']:
        target=receipt['host_install_mapping'].get(n)
        if target is None: target=str(OVERLAY/receipt['overlay_install_mapping'][n])
        run('install-'+n,[*DOCKER,'install','-m','755',snapshot/n,target])
    run('disk-floor-start',['python3',ROOT/'tools/disk_floor.py'])
    run('start-candidate',[*DOCKER,'env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','90','darling','shell','/usr/bin/true'],100)
    return measure(CACHE/'native-memory-entry-store-reply-20261103-r4/attempt4',
        CACHE/'native-memory-entry-store-reply-20261103-r4/probe-build-r4/memory_entry_store_reply_probe_sim',
        PREFIX,OVERLAY,snapshot/'snapshot.json')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['candidate','install','freeze'])
    a=p.parse_args()
    if a.action=='install': print(json.dumps(install(WORK/'candidate-r2'),indent=2))
    else: print(freeze(WORK/('snapshot-r2' if a.action=='freeze' else 'candidate-r2'),a.action=='freeze'))
