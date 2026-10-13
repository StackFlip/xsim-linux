#!/usr/bin/env python3
"""Freeze an accepted kernel provider set as an immutable, hashed snapshot.

The snapshot bundles exactly the bytes that passed the acceptance regression:
the kernel build artifacts, the isolated server build, and the loader and
simulator kernel bridge inherited from the prior accepted snapshot. Every
input hash is checked against the live installed provider recorded by the
acceptance summary before anything is copied. Files are written read-only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
KERNEL_ARTIFACTS=('libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib',
                  'libxsim_kernel.dylib','libxsim_kernel_sim.dylib')
INHERITED=('dyld','dyld-provenance.json','libsystem_sim_kernel.dylib')
INSTALLED_PREFIX='/usr/libexec/darling/usr/lib/system/'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(condition,message):
    if not condition:
        raise ValueError(message)


def freeze(kernel_build,server_build,prior_snapshot,probe_build,evidence,output,server_wrapper,server_patch,
           known_limitations=(),accepted_scope='',additional_evidence=None,additional_files=None):
    kernel_build,server_build,prior_snapshot=kernel_build.resolve(),server_build.resolve(),prior_snapshot.resolve()
    probe_build,evidence,output=probe_build.resolve(),evidence.resolve(),output.resolve()
    check(not output.exists() or not any(output.iterdir()),'Snapshot destination must be empty')
    manifest=json.loads((kernel_build/'manifest.json').read_text())
    provenance=json.loads((server_build/'build-provenance.json').read_text())
    prior=json.loads((prior_snapshot/'snapshot.json').read_text())
    summary=json.loads((evidence/'summary.json').read_text())
    probe_manifest=json.loads((probe_build/'manifest.json').read_text())
    check(summary.get('all_selected_passed') is True and summary.get('server_restarted') is False,
          'Acceptance summary must report every gate passed on one live server')
    failed=[name for name,gate in summary['gates'].items() if not gate.get('passed')]
    check(not failed,'Failed gates: '+', '.join(failed))
    server=server_build/'server/darlingserver'
    check(digest(server)==provenance['binary_sha256'],'Server build hash mismatch')
    for name in KERNEL_ARTIFACTS:
        check(digest(kernel_build/name)==manifest['artifacts'][name]['sha256'],'Kernel artifact hash mismatch: '+name)
    for name in INHERITED:
        check(digest(prior_snapshot/name)==prior['files'][name],'Prior snapshot hash mismatch: '+name)
    installed=summary['provider']['installed']
    check(installed['/usr/bin/darlingserver']==provenance['binary_sha256'],'Tested server differs from the server build')
    for name in KERNEL_ARTIFACTS[:4]:
        check(installed[INSTALLED_PREFIX+name]==manifest['artifacts'][name]['sha256'],'Tested provider differs from the kernel build: '+name)
    check(installed['/usr/libexec/darling/usr/lib/dyld']==prior['files']['dyld'],'Tested loader differs from the inherited loader')
    overlay=summary['provider']['overlay_files']
    check(overlay['libxsim_kernel.dylib']==manifest['artifacts']['libxsim_kernel_sim.dylib']['sha256'],'Tested overlay adapter differs from the kernel build')
    check(overlay['libsystem_sim_kernel.dylib']==prior['files']['libsystem_sim_kernel.dylib'],'Tested simulator kernel bridge differs from the inherited bridge')
    check(summary['provider']['kernel_manifest_sha256']==digest(kernel_build/'manifest.json'),'Tested kernel manifest differs')
    additional={}
    for name,path in (additional_evidence or {}).items():
        path=Path(path).resolve()
        check(json.loads(path.read_text()).get('passed') is True,'Additional evidence must record a pass: '+name)
        additional[name]=str(path)
    probe=probe_build/'mach_aux_probe_sim'
    check(digest(probe)==probe_manifest['program_sha256'],'Probe hash mismatch')
    check(summary['gates']['mach-aux-transport']['passed'] and
          json.loads((evidence/'mach-aux-transport.json').read_text())['program_sha256']==probe_manifest['program_sha256'],
          'Frozen probe must be the one that passed')
    sources={name:kernel_build/name for name in KERNEL_ARTIFACTS}
    sources['manifest.json']=kernel_build/'manifest.json'
    sources.update({name:prior_snapshot/name for name in INHERITED})
    sources.update({'darlingserver':server,'server-provenance.json':server_build/'build-provenance.json',
                    'mach_aux_probe_sim':probe,'mach-aux-probe-manifest.json':probe_build/'manifest.json',
                    'mach-aux.c':server_wrapper.resolve(),'darlingserver-mach-aux.patch':server_patch.resolve(),
                    'mach_aux_probe.c':ROOT/'native/mach_aux_probe.c'})
    for name,path in (additional_files or {}).items():
        check(name==Path(name).name and name not in sources and name!='snapshot.json','Invalid or duplicate additional filename: '+name)
        path=Path(path).resolve()
        if name in provenance['patches_sha256']:
            check(digest(path)==provenance['patches_sha256'][name],'Additional server patch changed since the build: '+name)
        sources[name]=path
    check(digest(sources['mach_aux_probe.c'])==probe_manifest['source_sha256'],'Probe source changed since the build')
    check(digest(sources['mach-aux.c'])==provenance['wrapper_sha256']['mach-aux.c'],'Server wrapper changed since the build')
    check(digest(sources['darlingserver-mach-aux.patch'])==provenance['patches_sha256']['darlingserver-mach-aux.patch'],'Server patch changed since the build')
    output.mkdir(parents=True,exist_ok=True)
    files={}
    for name,path in sources.items():
        expected=digest(path)
        shutil.copyfile(path,output/name)
        (output/name).chmod(0o444)
        check(digest(output/name)==expected,'Source changed while freezing: '+str(path))
        files[name]=expected
    record={'files':files,'source':str(kernel_build),'kernel_sources':manifest['sources'],'kernel_headers':manifest['headers'],
            'prior_snapshot':str(prior_snapshot/'snapshot.json'),'prior_snapshot_sha256':digest(prior_snapshot/'snapshot.json'),
            'candidate':False,'runtime_apple_files_modified':False,'original_apple_files_modified':False,
            'server_build':str(server_build/'build-provenance.json'),'server_patch':str(server_patch),
            'server_patches_sha256':provenance['patches_sha256'],
            'acceptance_summary':str(evidence/'summary.json'),'acceptance_summary_sha256':digest(evidence/'summary.json'),
            'verification_evidence':{**{name:str(evidence/(name+'.json')) for name in summary['gates']},**additional},
            'apple_image_sha256':summary['provider']['apple_image_sha256'],
            'tested_container':summary['provider']['container'],'tested_prefix':summary['provider']['prefix'],
            'tested_overlay':summary['provider']['overlay'],'tested_server_pid':summary['server_pid_before'],
            'auxiliary_transport_accepted':accepted_scope,'new_checks_pending':[],
            'known_limitations':list(known_limitations),'gui_boot_verified':False,'simulator_boot_verified':False}
    snapshot=output/'snapshot.json'
    snapshot.write_text(json.dumps(record,indent=2)+'\n')
    snapshot.chmod(0o444)
    output.chmod(0o555)
    return {'snapshot':str(snapshot),'snapshot_sha256':digest(snapshot),'server_sha256':files['darlingserver'],'files':len(files)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel-build',type=Path,default=ROOT/'.cache/native-kernel-aux')
    parser.add_argument('--server-build',type=Path,default=ROOT/'.cache/large/native-aux-server-build')
    parser.add_argument('--prior-snapshot',type=Path,default=ROOT/'.cache/large/native-memory-copy-provider-v4a')
    parser.add_argument('--probe-build',type=Path,default=ROOT/'.cache/native-mach-aux-v5')
    parser.add_argument('--evidence',type=Path,default=ROOT/'.cache/evidence/native-aux-acceptance')
    parser.add_argument('--output',type=Path,default=ROOT/'.cache/large/native-aux-provider-v5')
    parser.add_argument('--server-wrapper',type=Path,default=ROOT/'native/darlingserver/mach-aux.c')
    parser.add_argument('--server-patch',type=Path,default=ROOT/'native/patches/darlingserver-mach-aux.patch')
    parser.add_argument('--known-limitation',action='append',default=[])
    parser.add_argument('--accepted-scope',default='')
    parser.add_argument('--additional-evidence',action='append',default=[],metavar='NAME=PATH',
                        help='passing verification JSON recorded outside the acceptance summary')
    parser.add_argument('--additional-file',action='append',default=[],metavar='NAME=PATH',
                        help='include another read-only source or artifact in the frozen snapshot')
    args=parser.parse_args()
    additional=dict(item.split('=',1) for item in args.additional_evidence)
    files=dict(item.split('=',1) for item in args.additional_file)
    print(json.dumps(freeze(args.kernel_build,args.server_build,args.prior_snapshot,args.probe_build,args.evidence,args.output,
                            args.server_wrapper,args.server_patch,args.known_limitation,args.accepted_scope,additional,files),indent=2))
