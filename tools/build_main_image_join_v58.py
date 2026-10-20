#!/usr/bin/env python3
"""Build the server's preguest full-image/verifier evidence join. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.prepare_native_server as server
from tools.build_startup_binding_v57 import patches as v57_patches, hashes
from tools.compile_main_verdict import compile_record


def patches():
    return [*v57_patches(), ROOT/'native/patches/darlingserver-main-image-join-v58.patch']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--build-dir',type=Path,required=True)
    parser.add_argument('--loader-provider',type=Path,required=True)
    parser.add_argument('--verifier-snapshot',type=Path,required=True)
    parser.add_argument('--builder-image',default='xsim-native-builder:24.04')
    parser.add_argument('--jobs',type=int,default=6)
    args=parser.parse_args()
    for path in [args.source_root,args.build_dir,args.loader_provider,args.verifier_snapshot]:
        if not path.resolve().is_relative_to((ROOT/'.cache/large').resolve()):
            raise ValueError('Sources and artifacts must stay under DATA')
    from tools.run_simulator_bootstrap import verify_snapshot
    verify_snapshot(args.loader_provider)
    server.PATCHES=patches()
    manifest=server.prepare(args.source_root.resolve())
    compiled=compile_record(args.verifier_snapshot,args.source_root/'main-verdict.hpp')
    headers=['exec_witness.hpp','startup_binding.hpp','loader_sha256.hpp','main_image_join.hpp']
    before={name:hashlib.sha256((ROOT/'native'/name).read_bytes()).hexdigest() for name in headers}
    loader=args.loader_provider/'mldr'
    pin=hashlib.sha256(loader.read_bytes()).hexdigest()
    manifest=server.build(args.source_root.resolve(),args.build_dir.resolve(),args.builder_image,args.jobs,manifest,
                          startup_loader_sha256=pin,main_verdict_header=True)
    approved=json.loads((args.loader_provider/'protocol.json').read_text())['sha256']
    if hashes(args.build_dir)!=approved:
        raise RuntimeError('Server ABI differs from the frozen loader inputs')
    after={name:hashlib.sha256((ROOT/'native'/name).read_bytes()).hexdigest() for name in headers}
    if before!=after:
        raise RuntimeError('Source changed during build')
    manifest.update(startup_loader_sha256=pin,main_verdict=compiled,join_headers_sha256=before,
                    startup_protocol_sha256=approved)
    (args.build_dir/'build-provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items()if k!='builder_packages'},indent=2))


if __name__=='__main__':main()
