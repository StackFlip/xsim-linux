#!/usr/bin/env python3
"""Reproduce the authenticated recipient server sources and append the FD RPC.

Never installs or starts an owner. Generated files stay under the task DATA
root. Historical wrapper bytes must match the frozen accepted provenance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
DATA=Path('/mnt/DATA/xsim-linux-cache/filesystem-identity-recipient-route-20261029-r1')
BASE=DATA.parent/'native-sandbox-provider-v54-accepted-r1'
BASE_PIN='2ef48088c042a169450ce9e0dd200f49d5054dd51bc5145f32762280666b3385'

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def verify_snapshot(path):
    if path.resolve()==BASE.resolve() and sha(path/'snapshot.json')!=BASE_PIN:raise ValueError('base snapshot pin changed')
    m=json.loads((path/'snapshot.json').read_text())
    actual={str(p.relative_to(path)) for p in path.rglob('*') if p.is_file()}
    if actual!=set(m['files'])|{'snapshot.json'}:raise ValueError('snapshot contains unlisted or missing files')
    for name,digest in m['files'].items():
        p=path/name
        if not p.resolve().is_relative_to(path.resolve()):raise ValueError('snapshot escapes root')
        if sha(p)!=digest or p.stat().st_mode&0o222:raise ValueError('snapshot mismatch: '+name)
    return m

def historical(path,digest):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()==digest:return data
    revisions=subprocess.check_output(['git','log','--format=%H','--',str(path.relative_to(ROOT))],cwd=ROOT,text=True).splitlines()
    for revision in revisions:
        result=subprocess.run(['git','show',revision+':'+str(path.relative_to(ROOT))],cwd=ROOT,capture_output=True)
        if result.returncode==0 and hashlib.sha256(result.stdout).hexdigest()==digest:return result.stdout
    raise ValueError('Missing authenticated wrapper: '+str(path))

def prepare_v54_diagnostic(output):
    output=output.resolve()
    if not output.is_relative_to(DATA) or output.exists():raise ValueError('fresh task output required')
    verify_snapshot(BASE)
    output.mkdir(parents=True)
    from tools import prepare_native_server as engine
    from tools.build_sandbox_v54_server import patches
    engine.PATCHES=patches()
    # Pinned repositories are reused read-only as copies, never fetched/edited.
    old=DATA.parent/'native-sandbox-v54-sources'
    engine.prepare(old,verify_only=True)
    source=output/'source'
    shutil.copytree(old,source,symlinks=True,ignore=shutil.ignore_patterns('.git'))
    manifest=json.loads((BASE/'server-build-provenance.json').read_text())
    # Verify all recorded patches before relying on this lineage. Reconstruct
    # from the pinned local git objects via the existing verifier separately.
    for name,digest in manifest['patches_sha256'].items():
        if sha(ROOT/'native/patches'/name)!=digest:raise ValueError('base patch changed: '+name)
    frozen=output/'wrapper/native/darlingserver';frozen.mkdir(parents=True)
    for name,digest in manifest['wrapper_sha256'].items():
        (frozen/name).write_bytes(historical(ROOT/'native/darlingserver'/name,digest))
    for name,digest in manifest['wrapper_headers_sha256'].items():
        (frozen.parent/name).write_bytes(historical(ROOT/'native'/name,digest))
    base_hashes={str(p.relative_to(source)):sha(p) for p in source.rglob('*') if p.is_file() and not p.is_symlink()}
    (output/'base-source-manifest.json').write_text(json.dumps(base_hashes,indent=2)+'\n')
    patch=ROOT/'native/patches/darlingserver-filesystem-identity.patch'
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(source/'darlingserver'),'-i',str(patch)],check=True)
    shutil.copyfile(ROOT/'native/darlingserver/filesystem-identity.hpp',source/'darlingserver/internal-include/filesystem-identity.hpp')
    manifest['patches_sha256'][patch.name]=sha(patch)
    manifest['filesystem_identity_header_sha256']=sha(ROOT/'native/darlingserver/filesystem-identity.hpp')
    manifest['base_snapshot_sha256']=sha(BASE/'snapshot.json')
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return source,manifest

RECIPIENT=DATA.parent/'bootstrap-volume-attributes-receiving-20261028-r1/prepared/provider'
RECIPIENT_PIN='94d5b800c54b1e0211f74940300cbc2e047310d6501f89185fb64557d055368b'
RECIPIENT_RECORD=ROOT/'.cache/evidence/native-lsd-user-container-20261026-r3'

def protocol_table(generator, output):
    """Generate, then inspect every numbered operation rather than guessing a slot."""
    import re
    output.mkdir()
    subprocess.run([sys.executable,str(generator),str(output/'rpc.h'),str(output/'rpc.internal.h'),str(output/'rpc.c'),'"rpc.h"'],check=True)
    table={}
    for name,expression in re.findall(r'dserver_callnum_(\w+)\s*=\s*([^,]+),',(output/'rpc.h').read_text()):
        terms=expression.replace('DSERVER_CALL_UNMANAGED_FLAG','0x80000000').split('|')
        table[name]=0
        for term in terms:table[name]|=int(term.strip().rstrip('U'),0)
    if not table or len(set(table.values()))!=len(table):raise ValueError('invalid complete RPC table')
    return table

def prepare(output):
    """Copy the exact receiving server inputs; never downgrade to v54."""
    output=output.resolve()
    if not output.is_relative_to(DATA) or output.exists():raise ValueError('fresh task output required')
    if sha(RECIPIENT/'snapshot.json')!=RECIPIENT_PIN:raise ValueError('recipient snapshot changed')
    verify_snapshot(RECIPIENT)
    manifest=json.loads((RECIPIENT_RECORD/'server-build.json').read_text())
    if sha(RECIPIENT/'darlingserver')!=manifest['binary_sha256']:raise ValueError('recipient server lineage mismatch')
    scope=json.loads((RECIPIENT_RECORD/'server-source-scope.json').read_text())
    original=RECIPIENT_RECORD/'server-source'
    actual={str(p.relative_to(original)) for p in original.rglob('*') if p.is_file() or p.is_symlink()}
    if actual!=set(scope):raise ValueError('unlisted or missing recipient source files')
    for name,record in scope.items():
        path=original/name
        if 'sha256' in record and sha(path)!=record['sha256']:raise ValueError('server source changed: '+name)
        if 'symlink' in record and (not path.is_symlink() or str(path.readlink())!=record['symlink']):raise ValueError('source symlink changed')
    output.mkdir(parents=True)
    source=output/'source'
    shutil.copytree(original,source,symlinks=True)
    wrapper=output/'wrapper/native/darlingserver';wrapper.mkdir(parents=True)
    for name,digest in manifest['wrapper_sha256'].items():
        (wrapper/name).write_bytes(historical(ROOT/'native/darlingserver'/name,digest))
    for name,digest in manifest['wrapper_headers_sha256'].items():
        (wrapper.parent/name).write_bytes(historical(ROOT/'native'/name,digest))
    # These externally included headers were part of the recipient's frozen
    # build scope, including runtime validator, power and termination backends.
    external=json.loads((RECIPIENT_RECORD/'source-final-scope.json').read_text())
    for name,record in external['files'].items():
        path=Path(name)
        if len(path.parts)==2 and path.parts[0]=='native' and path.suffix in ['.h','.hpp']:
            original_header=RECIPIENT_RECORD/'source-final'/path
            if sha(original_header)!=record:raise ValueError('external header changed: '+name)
            shutil.copyfile(original_header,wrapper.parent/path.name)
    manifest['external_headers_sha256']={p.name:sha(p) for p in wrapper.parent.iterdir() if p.is_file()}
    before=protocol_table(source/'darlingserver/scripts/generate-rpc-wrappers.py',output/'protocol-before')
    if before.get('main_image_commit')!=86 or before.get('csops_status')!=87:raise ValueError('unexpected recipient RPCs')
    patch=ROOT/'native/patches/darlingserver-filesystem-identity.patch'
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(source/'darlingserver'),'-i',str(patch)],check=True)
    shutil.copyfile(ROOT/'native/darlingserver/filesystem-identity.hpp',source/'darlingserver/internal-include/filesystem-identity.hpp')
    after=protocol_table(source/'darlingserver/scripts/generate-rpc-wrappers.py',output/'protocol-after')
    if any(after.get(k)!=v for k,v in before.items()) or set(after)!=set(before)|{'filesystem_identity'}:raise ValueError('existing protocol changed')
    if after['filesystem_identity']!=max(v&0x7fffffff for k,v in before.items() if k not in ['s2c','push_reply'])+1:raise ValueError('identity is not appended')
    manifest.update(base_snapshot_sha256=RECIPIENT_PIN,filesystem_identity_header_sha256=sha(ROOT/'native/darlingserver/filesystem-identity.hpp'))
    manifest['patches_sha256'][patch.name]=sha(patch)
    (output/'protocol-comparison.json').write_text(json.dumps(dict(before=before,after=after),indent=2)+'\n')
    (output/'base-source-manifest.json').write_text(json.dumps(scope,indent=2)+'\n')
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return source,manifest

def build_adapter(output,server_source,public=False,table_evidence=None):
    if public:
        if table_evidence is None:raise ValueError('public routing requires measured complete table')
        receipt=json.loads((table_evidence/'server-component/receipt.json').read_text())
        result=(table_evidence/'server-component/stdout').read_text()
        if receipt['exit_code'] or 'mapped_count=46 mapped_fill=46' not in result:raise ValueError('complete recipient table absent')
    from xsim.macho import MachO
    from tools.build_watchports import build_objects
    from tools.patch_darling_kernel import set_platform
    output.mkdir()
    image=MachO.open(RECIPIENT/'libsystem_kernel.dylib')
    sysroot=ROOT/'.cache/darling-root/usr/libexec/darling'
    objects=build_objects(output/'rpc',image,server_source)
    # Only the new RPC and its checked helper thunks are used. Raw spawn is
    # retained as a build receipt, not substituted for the frozen dependency.
    objects=[p for p in objects if Path(p).name!='posix_spawn.o']
    commands=[]
    flags=['--target=x86_64-apple-macos11.0','-std=c11','-ffreestanding','-fPIC','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector']
    pairs=[('XSIM_VCHROOT_POINTER_DELTA','_vchroot_expand'),('XSIM_ATFD_POINTER_DELTA','_atfd'),('XSIM_UNEXPAND_POINTER_DELTA','_vchroot_unexpand'),('XSIM_GETATTRLISTAT_POINTER_DELTA','_sys_getattrlistat'),('XSIM_ERRNO_POINTER_DELTA','_errno_linux_to_bsd')]
    definitions=[f'-D{k}={image.symbols[v]-image.symbols["___linux_syscall"]}LL' for k,v in pairs]
    def run(cmd):
        commands.append(cmd);subprocess.run(cmd,check=True)
    source=output/'source';source.mkdir()
    for name in ['filesystem.c','filesystem_identity.c','filesystem_identity.h','filesystem_private_dispatch.c','filesystem_private_dispatch.h','filesystem_api_interpose.c']:
        shutil.copyfile(ROOT/'native'/name,source/name)
    for name in ['filesystem','filesystem_identity','filesystem_private_dispatch']:
        obj=output/(name+'.o')
        run(['clang-19',*flags,*definitions,'-DXSIM_FILEPORT_BACKEND','-DXSIM_FILESYSTEM_IDENTITY','-c',str(source/(name+'.c')),'-o',str(obj)])
        objects.append(str(obj))
    for platform in ['host','sim']:
        base=output/('libxsim_kernel_base'+('_sim' if platform=='sim' else '')+'.dylib')
        shutil.copyfile(RECIPIENT/('libxsim_kernel'+('_sim' if platform=='sim' else '')+'.dylib'),base)
        run(['llvm-install-name-tool-19','-id','/usr/lib/system/libxsim_kernel_base.dylib',str(base)])
        if platform=='sim':set_platform(base,1)
        obj=output/('interpose-'+platform+'.o')
        run(['clang-19',*flags,*(['-DXSIM_SIMULATOR_PUBLIC'] if platform=='sim' else (['-DXSIM_ENUMERATION_PUBLIC_ONLY'] if public else ['-DXSIM_DISABLE_PUBLIC_INTERPOSE'])),'-c',str(source/'filesystem_api_interpose.c'),'-o',str(obj)])
        library=output/('libxsim_kernel'+('_sim' if platform=='sim' else '')+'.dylib')
        run(['ld64.lld','-dylib','-arch','x86_64','-platform_version','macos','11.0','11.0','-syslibroot',str(sysroot),'-L'+str(sysroot/'usr/lib/system'),'-L'+str(sysroot/'usr/lib'),'-lsystem_kernel','-lsystem_c','-lsystem_platform','-lsystem_malloc','-ldyld','-reexport_library',str(base),'-install_name','/usr/lib/system/libxsim_kernel.dylib','-o',str(library),*objects,str(obj)])
        if platform=='sim':
            set_platform(library,7)
            set_platform(base,7)
    manifest=dict(commands=commands,source_sha256={p.name:sha(p) for p in source.iterdir()},object_sha256={str(p.relative_to(output)):sha(p) for p in output.rglob('*.o')},base_snapshot_sha256=sha(RECIPIENT/'snapshot.json'),host_kernel_sha256=sha(RECIPIENT/'libsystem_kernel.dylib'),public_routing=public, table_evidence=str(table_evidence) if public else None,scope='descriptor-backed registry; whole-table refusal on unsupported/inaccessible/covered attachments; public routing opt-in requires measured complete table; private dispatch and original receiving incomplete',toolchain={name:dict(path=str(Path(shutil.which(name)).resolve()),sha256=sha(Path(shutil.which(name)).resolve()),version=subprocess.check_output([name,"--version"],text=True)) for name in ['clang-19','ld64.lld','llvm-install-name-tool-19']},link_inputs={str(p):sha(p) for p in [sysroot/'usr/lib/system'/('lib'+name+'.dylib') for name in ['system_kernel','system_c','system_platform','system_malloc'] ]})
    (output/'adapter-build.json').write_text(json.dumps(manifest,indent=2)+'\n')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--build',action='store_true')
    args=parser.parse_args()
    source,manifest=prepare(args.output)
    if args.build:
        from tools import prepare_native_server as engine
        engine.ROOT=args.output.resolve()/'wrapper'
        result=engine.build(source,args.output.resolve()/'build','xsim-native-builder:24.04',6,manifest,startup_loader_sha256=sha(RECIPIENT/'mldr'),main_verdict_header=True)
        print(json.dumps(result,indent=2))
        build_adapter(args.output.resolve()/'adapter',source/'darlingserver')
if __name__=='__main__':main()


def build_probe(adapter, public=False, enumeration_only=False):
    source=adapter/'filesystem_identity_fixture.c'
    shutil.copyfile(ROOT/'tests/filesystem_identity_fixture.c',source)
    obj=adapter/'identity-probe.o'
    commands=[['clang++-19','--target=x86_64-apple-macos11.0','-x','c++','-std=c++17','-DXSIM_CLIENT_MAIN',*(['-DXSIM_EXPECT_ENUMERATION'] if enumeration_only else ['-DXSIM_EXPECT_PUBLIC'] if public else ['-DXSIM_HOST_DIRECT_ONLY']),'-fno-stack-protector','-c',str(source),'-o',str(obj)]]
    sysroot=ROOT/'.cache/darling-root/usr/libexec/darling'
    commands.append(['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0','-syslibroot',str(sysroot),'-L'+str(adapter),'-L'+str(sysroot/'usr/lib/system'),'-L'+str(sysroot/'usr/lib'),'-lxsim_kernel','-lSystem','-o',str(adapter/'identity-probe'),str(obj)])
    for command in commands:subprocess.run(command,check=True)
    (adapter/'probe-build.json').write_text(json.dumps(dict(commands=commands,source_sha256=sha(source),object_sha256=sha(obj),binary_sha256=sha(adapter/'identity-probe')),indent=2)+'\n')


def freeze_diagnostic(destination):
    """Complete immutable payload, explicitly blocked from accepted receiving."""
    verify_snapshot(BASE)
    if destination.exists() or not destination.resolve().is_relative_to(DATA):raise ValueError('fresh task destination required')
    shutil.copytree(BASE,destination,copy_function=shutil.copyfile)
    for p in [destination,*destination.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
    adapter=DATA/'adapter-r6'
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib']:
        shutil.copyfile(adapter/name,destination/name)
    shutil.copyfile(DATA/'server-r3/build/server/darlingserver',destination/'darlingserver')
    shutil.copytree(adapter,destination/'identity-build',copy_function=shutil.copyfile)
    shutil.copyfile(DATA/'server-r3/build/build-provenance.json',destination/'identity-server-build.json')
    sources=destination/'identity-source';sources.mkdir()
    owned=[*ROOT.glob('native/filesystem*.[ch]'),ROOT/'native/darlingserver/filesystem-identity.hpp',ROOT/'native/patches/darlingserver-filesystem-identity.patch',*ROOT.glob('tools/*filesystem_identity*.py'),ROOT/'tools/build_watchports.py',*ROOT.glob('tests/test_filesystem_identity*.py'),ROOT/'tests/filesystem_identity_fixture.c',ROOT/'tests/getattrlist_common_fixture.c']
    for source in owned:
        target=sources/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
    subprocess.run(['tar','czf',str(destination/'identity-server-source.tar.gz'),'-C',str(DATA/'server-r3'),'source','wrapper'],check=True)
    limits=['Live SCM_RIGHTS identity and mapped fstat pass in run7; host public results independently demonstrate the excluded bypass.',
            'Only measured FUSE device/type equality is supported. Non-FUSE rows refuse the whole getfsstat query, including count queries.',
            'Host public interposition is disabled. Host ordinary stat APIs therefore retain old IDs outside the authored direct boundary.',
            'Simulator canonical public interposition is compiled but has no completed original consumer or alias qualification.',
            'Existing private and extended calls remain outside the authored boundary; complete coverage is blocked.',
            'No selected-URL FSID/parser/MountInfo/VolumeID/FSNode receiving join. No GUI acceptance.',
            'No new observer attached. Whole-owner shutdown remains mandatory; clients retain expected epoch, no restart persistence.',
            'First refused cleanup required byte restoration from the frozen base. Initial installation timestamps were not serialized in that attempt.']
    (destination/'RECEIVING.md').write_text('Diagnostic filesystem identity composition\n\nThis is not an accepted or receiving-qualified provider. Do not install it into another owner.\n\n'+'\n'.join('- '+v for v in limits)+'\n\nThe next implementation must resolve the host/private coverage and supported enumeration domain before bootstrap receives. Then use the exact dynamic gate in coordinator-fsid-next-step-review-20261029-r1/report.md, joining the selected URL, descriptor, registry epoch/pair, packed bytes, actual MountInfo selection, nonnull VolumeID and FSNode acceptance. Never infer selection from row equality.\n')
    manifest=dict(kind='complete diagnostic composition; receiving blocked',model='OpenAI gpt-6.1-sol',base_snapshot_sha256=BASE_PIN,qualified_for_receiving=False,limits=limits,files={str(p.relative_to(destination)):sha(p) for p in sorted(destination.rglob('*')) if p.is_file() and p!=destination/'snapshot.json'})
    (destination/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in [destination,*destination.rglob('*')]:p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(destination)
    print(json.dumps(dict(snapshot=str(destination/'snapshot.json'),sha256=sha(destination/'snapshot.json'),qualified_for_receiving=False)))


def freeze_recipient_preparation(destination, paired):
    """Immutable complete paired payload, never labeled receiving-qualified."""
    if destination.exists() or not destination.resolve().is_relative_to(DATA):raise ValueError('fresh task destination required')
    verify_snapshot(RECIPIENT)
    shutil.copytree(RECIPIENT,destination,copy_function=shutil.copyfile)
    for p in [destination,*destination.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib']:
        shutil.copyfile(paired/'adapter'/name,destination/name)
    shutil.copyfile(paired/'build/server/darlingserver',destination/'darlingserver')
    shutil.copytree(paired/'adapter',destination/'identity-build')
    shutil.copyfile(paired/'build/build-provenance.json',destination/'identity-server-build.json')
    shutil.copyfile(paired/'protocol-comparison.json',destination/'identity-protocol.json')
    subprocess.run(['tar','czf',str(destination/'identity-server-source.tar.gz'),'-C',str(paired),'source','wrapper'],check=True)
    limits=['Diagnostic preparation only; no installation or original Apple execution in this round.',
        'Host public interposition remains disabled pending complete actual server-namespace table qualification.',
        'Simulator canonical tuples compile; c063 public and alias bindings have no new execution qualification.',
        'Private/extended dispatch remains outside coverage; unsupported attributes remain unsupported.',
        'statmount keys are measured component work, not an original URL/CSI/VolumeID/FSNode result.',
        'Root fixture inherited FUSE access error 13 is credential-specific; actual receiving server credentials are unmeasured.',
        'Historical first-round timestamp gap remains unchanged. Legacy v54 installer is retired.']
    (destination/'RECEIVING.md').write_text('Recipient-derived filesystem identity diagnostic\n\n'+'\n'.join('- '+x for x in limits)+'\n')
    manifest=dict(kind='complete recipient-derived paired diagnostic preparation',base_snapshot_sha256=RECIPIENT_PIN,qualified_for_receiving=False,limits=limits,files={str(p.relative_to(destination)):sha(p) for p in sorted(destination.rglob('*')) if p.is_file() and p!=destination/'snapshot.json'})
    (destination/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in [destination,*destination.rglob('*')]:p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(destination)
    return dict(path=str(destination),snapshot_sha256=sha(destination/'snapshot.json'),qualified_for_receiving=False)


def freeze_public_variant(destination, adapter, measured):
    """Retain the paired server and replace only the newly built adapters."""
    predecessor=DATA.parent/'filesystem-identity-recipient-route-20261029-r1/diagnostic-provider-r2'
    if destination.exists():raise ValueError('fresh variant required')
    receipt=json.loads((measured/'server-component/receipt.json').read_text())
    text=(measured/'server-component/stdout').read_text()
    if receipt['exit_code'] or 'mapped_count=46 mapped_fill=46' not in text:raise ValueError('measured complete table prerequisite absent')
    verify_snapshot(predecessor)
    shutil.copytree(predecessor,destination,copy_function=shutil.copyfile)
    for p in [destination,*destination.rglob('*')]:
        if p.is_dir():p.chmod(0o755)
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib']:
        shutil.copyfile(adapter/name,destination/name)
    shutil.copytree(adapter,destination/'public-route-build')
    limits=['Actual preceding server namespace count/fill returned all 46 rows before public routing was enabled.',
            'Public/alias binding and original URL/CSI/VolumeID/FSNode receiving remain pending for this variant.',
            'Private and extended dispatch remain outside coverage. No GUI acceptance. Do not install in another owner.']
    (destination/'RECEIVING.md').write_text('\n'.join(limits)+'\n')
    manifest=dict(kind='recipient paired public-route candidate',qualified_for_receiving=False,predecessor_snapshot_sha256=sha(predecessor/'snapshot.json'),measured_prerequisite_sha256=sha(measured/'server-component/receipt.json'),limits=limits,files={str(p.relative_to(destination)):sha(p) for p in sorted(destination.rglob('*')) if p.is_file() and p!=destination/'snapshot.json'})
    (destination/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in [destination,*destination.rglob('*')]:p.chmod(0o555 if p.is_dir() else 0o444)
    return sha(destination/'snapshot.json')
