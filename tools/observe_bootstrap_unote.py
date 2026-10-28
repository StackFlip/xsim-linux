#!/usr/bin/env python3
"""Fresh passive identity sample after original exec; no ptrace or breakpoints."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.run_bootstrap_unote_lifetime import OUT, sample


def destination(path):
    path=path.resolve()
    root=OUT.resolve()
    if not path.is_relative_to(root) or path==root:
        raise ValueError('sample destination must be new and inside this evidence root')
    path.mkdir(exist_ok=False)
    return path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(sample(destination(args.output),{}),indent=2))


if __name__=='__main__':main()
