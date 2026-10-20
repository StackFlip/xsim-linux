#!/usr/bin/env python3
"""Prepare STATUS ABI, then build the named runtime policy server. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import tools.prepare_native_server as server
from tools.build_main_image_join_v58 import patches as v58_patches
from tools.build_startup_binding_v57 import hashes
from tools.compile_main_verdict import compile_record


def patches():
    return [*v58_patches(),ROOT/'native/patches/darlingserver-csops-status-v59.patch']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--protocol-dir',type=Path,required=True)
    parser.add_argument('--verifier-snapshot',type=Path,required=True)
    parser.add_argument('--build-dir',type=Path)
    parser.add_argument('--loader',type=Path)
    parser.add_argument('--builder-image',default='xsim-native-builder:24.04')
    parser.add_argument('--jobs',type=int,default=6)
    args=parser.parse_args()
    for path in [args.source_root,args.protocol_dir,args.verifier_snapshot,args.build_dir,args.loader]:
        if path and not path.resolve().is_relative_to((ROOT/'.cache/large').resolve()):raise ValueError('Keep artifacts under DATA')
    server.PATCHES=patches();manifest=server.prepare(args.source_root.resolve())
    approved=compile_record(args.verifier_snapshot,args.source_root/'main-verdict.hpp')
    protocol=args.protocol_dir
    if not (protocol/'protocol.json').exists():
        if protocol.exists():raise ValueError('Use a new protocol output')
        command=[sys.executable,str(args.source_root/'darlingserver/scripts/generate-rpc-wrappers.py'),str(protocol/'server/include/darlingserver/rpc.h'),str(protocol/'server/internal-include/darlingserver/rpc.internal.h'),str(protocol/'server/src/rpc.c'),'"../include/darlingserver/rpc.h"']
        subprocess.run(command,check=True);(protocol/'include').mkdir()
        shutil.copyfile(ROOT/'.cache/large/native-exec-witness-v55-server-build-r2/include/darling-config.h',protocol/'include/darling-config.h')
        (protocol/'protocol.json').write_text(json.dumps(dict(command=command,sha256=hashes(protocol)),indent=2)+'\n')
    abi=json.loads((protocol/'protocol.json').read_text())['sha256']
    if hashes(protocol)!=abi:raise ValueError('Changed loader protocol inputs')
    if bool(args.build_dir)!=bool(args.loader):raise ValueError('Build needs final loader and build output')
    if args.loader:
        names=['exec_witness.hpp','startup_binding.hpp','loader_sha256.hpp','main_image_join.hpp','production_apple_policy.hpp']
        before={name:hashlib.sha256((ROOT/'native'/name).read_bytes()).hexdigest()for name in names}
        pin=hashlib.sha256(args.loader.read_bytes()).hexdigest()
        manifest=server.build(args.source_root.resolve(),args.build_dir.resolve(),args.builder_image,args.jobs,manifest,startup_loader_sha256=pin,main_verdict_header=True)
        if hashes(args.build_dir)!=abi:raise RuntimeError('Final server ABI differs from pinned loader')
        if any(hashlib.sha256((ROOT/'native'/name).read_bytes()).hexdigest()!=h for name,h in before.items()):raise RuntimeError('Headers changed during compile')
        if hashlib.sha256((args.source_root/'main-verdict.hpp').read_bytes()).hexdigest()!=approved['header_sha256']:raise RuntimeError('Approved policy header changed during compile')
        manifest.update(startup_loader_sha256=pin,main_verdict=approved,status_headers_sha256=before,startup_protocol_sha256=abi,runtime_policy='darling-apple-production-platform-v1',runtime_mask='0x24000000',runtime_flags_omitted=['VALID','enforcement','entitlement validation'])
        (args.build_dir/'build-provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items()if k!='builder_packages'},indent=2))


if __name__=='__main__':main()
