"""Rebuild only the catalog filesystem object over the frozen v85 composition."""
import json
import argparse
from pathlib import Path
import shutil

from tools.build_filesystem_identity import ROOT, sha, verify_snapshot
from tools.patch_darling_kernel import set_platform
from tools.observe_native_getcwd import record
from xsim.macho import MachO

CACHE = Path('/mnt/DATA/xsim-linux-cache')
BASE = CACHE / 'native-memory-entry-file-v85/snapshot-r2'
PIN = '784fbf91daa273d9ce76c1f6116ce57243d95c30bc4ebaf345d5d916c2433aba'
RECIPE = CACHE / 'kernel-mixed-fullpath-repair-20261030-r54/snapshot/mixed-fullpath-build'
WORK = CACHE / 'native-catalog-bulk-v86'


def without_uuid(path):
    data = bytearray(path.read_bytes())
    for cmd, offset, size in MachO(data).commands:
        if cmd == 0x1b: data[offset+8:offset+size] = bytes(size-8)
    return data


def build():
    if sha(BASE/'snapshot.json') != PIN: raise ValueError('v85 input changed')
    verify_snapshot(BASE)
    output = WORK/'adapter-build'
    shutil.copytree(RECIPE, output)
    for p in [output, *output.rglob('*')]: p.chmod(0o755 if p.is_dir() else 0o644)
    prior = json.loads((RECIPE/'mixed-build.json').read_text())
    old = str(Path(prior['commands'][0][-1]).parent)
    commands = [[arg.replace(old,str(output)) for arg in command] for command in prior['commands']]
    for name in ('libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'):
        shutil.copyfile(BASE/name,output/name)
    expected = {str(p.relative_to(output)):sha(p) for p in output.rglob('*.o') if p.name!='filesystem.o'}
    source = output/'source/filesystem.c'
    if sha(source) != prior['candidate_source_sha256']: raise ValueError('recipe source mismatch')
    shutil.copyfile(source,output/'baseline-filesystem.c')
    def link(label):
        set_platform(output/'libxsim_kernel_base_sim.dylib',1)
        for i, command in enumerate(commands[1:]):
            record(output,label+'-link-'+str(i),command).check_returncode()
        set_platform(output/'libxsim_kernel_sim.dylib',7)
        set_platform(output/'libxsim_kernel_base_sim.dylib',7)
    record(output,'baseline-compile',commands[0]).check_returncode()
    if sha(output/'filesystem.o') != prior['candidate_object_sha256']:
        raise ValueError('baseline filesystem object differs')
    link('baseline')
    for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
        if without_uuid(output/name) != without_uuid(BASE/name): raise ValueError('baseline link differs: '+name)
        shutil.copyfile(output/name,output/('baseline-'+name))
    shutil.copyfile(ROOT/'native/filesystem.c',source)
    record(output,'candidate-compile',commands[0]).check_returncode();link('candidate')
    actual = {str(p.relative_to(output)):sha(p) for p in output.rglob('*.o') if p.name!='filesystem.o'}
    if actual != expected: raise ValueError('unrelated object changed')
    receipt = dict(predecessor_snapshot=str(BASE),predecessor_snapshot_sha256=PIN,
        baseline_object_reproduced=True,baseline_link_equal_except_uuid=True,
        commands=commands,unchanged_objects=expected,source_sha256=sha(source),
        filesystem_object_sha256=sha(output/'filesystem.o'),
        changed_roles=['libxsim_kernel.dylib','libxsim_kernel_sim.dylib'])
    (output/'catalog-build.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def verify_final_source():
    """Seal comment-only source corrections against the measured object."""
    output=WORK/'adapter-build'
    receipt=json.loads((output/'catalog-build.json').read_text())
    shutil.copyfile(ROOT/'native/filesystem.c',output/'source/filesystem.c')
    record(output,'final-source-compile',receipt['commands'][0]).check_returncode()
    if sha(output/'filesystem.o')!=receipt['filesystem_object_sha256']:
        raise ValueError('final source changes the measured object')
    receipt.update(source_sha256=sha(output/'source/filesystem.c'),final_source_object_equal=True)
    (output/'catalog-build.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify-final-source',action='store_true')
    a=p.parse_args();print(json.dumps(verify_final_source() if a.verify_final_source else build(),indent=2))
