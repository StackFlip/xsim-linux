"""Run existing synthetic kernel probes with the frozen display client only."""
import argparse
from pathlib import Path
from tools import measure_listxattr_path as listing
from tools import measure_setattrlist_metadata as metadata

CACHE = Path('/mnt/DATA/xsim-linux-cache')
WORK = CACHE / 'kernel-display-client-deltas-20261107-r1'
EVIDENCE = Path(__file__).resolve().parents[1] / '.cache/evidence/kernel-display-client-deltas-20261107-r1'


def configure(kind):
    module = listing if kind == 'listxattr' else metadata
    module.WORK = WORK
    module.PREFIX = WORK / 'prefix'
    module.PROVIDER = WORK / 'provider'
    module.EVIDENCE = EVIDENCE / kind
    module.EVIDENCE.mkdir(parents=True, exist_ok=True)
    if kind == 'setattrlist':
        # Authored data only; no other owner's prefix is accessed.
        module.SOURCE = WORK / 'authored-store'
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=('listxattr', 'setattrlist'))
    parser.add_argument('--attempt', type=int, default=1)
    args = parser.parse_args()
    module = configure(args.kind)
    if args.kind == 'setattrlist':
        module.SOURCE.write_bytes(b'authored metadata fixture\n')
    module.main(args.attempt)


if __name__ == '__main__':
    main()
