"""Bounded round-five server-only build and lifetime entry point."""
from pathlib import Path
import argparse
import shutil
from tools import run_server_hash_perf as driver
from tools import build_server_hash_perf as builder

BASE=Path('/mnt/DATA/xsim-linux-cache')
ROOT=BASE/'pf5'
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/performance/20261117-server-thread-r5'


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['build','run']);p.add_argument('name',nargs='?',default='r1');a=p.parse_args()
    ROOT.mkdir(exist_ok=True)
    driver.EVIDENCE=EVIDENCE;driver.common.EVIDENCE=EVIDENCE
    if a.action=='build':
        builder.ROOT=ROOT;builder.EVIDENCE=EVIDENCE
        builder.build('ab')
        bundle=ROOT/'bundle-ab'
        shutil.copytree(BASE/'pf3/bundle-ab',bundle,symlinks=False,ignore=shutil.ignore_patterns('provider'))
        shutil.copytree(ROOT/'provider-ab',bundle/'provider')
        return
    driver.ROOT=ROOT
    driver.common.BUILD=BASE/'pf4/controlbuild'
    if driver.controller_starts()>=4:raise ValueError('four controller starts exhausted')
    driver.run(a.name,'ab')


if __name__=='__main__':main()
