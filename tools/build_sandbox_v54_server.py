#!/usr/bin/env python3
"""Build actual no-profile Sandbox queries and delegated fork state. Never installs."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import tools.prepare_native_server as server
from tools.build_sync_ipc_v53_server import patches as v53_patches


def patches():
    return [*v53_patches(),ROOT/'native/patches/darlingserver-sandbox-none-v54.patch']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--build-dir',type=Path,required=True)
    parser.add_argument('--builder-image',default='xsim-native-builder:24.04')
    parser.add_argument('--jobs',type=int,default=6)
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args();server.PATCHES=patches()
    manifest=server.prepare(args.source_root.resolve(),args.verify_only)
    if not args.verify_only:
        manifest=server.build(args.source_root.resolve(),args.build_dir.resolve(),args.builder_image,args.jobs,manifest)
    print(json.dumps({k:v for k,v in manifest.items() if k!='builder_packages'},indent=2))


if __name__=='__main__':
    main()
