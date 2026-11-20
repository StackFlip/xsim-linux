"""Round-three comparison bundles (2026-11-20): A Claude, B Neon, C combined.

A and B are byte copies of the frozen round-two bundles, accepted only when
their snapshot.json SHA-256 and every listed file hash verify. C is built with
the same server builder as A (tools/build_token_server.py, variant candidate2:
17 server objects with token publication plus duct-tape memory.c linked ahead
of the archive) from the combined server worktree, then takes Neon's two
kernel-base adapter binaries byte for byte from B. A controller overlay adds
the home dwell (tools/fixedroot_dwell.py); bundles are not changed by it.
"""
import json
import os
from pathlib import Path
import shutil
import sys

from tools import build_token_server as server, run_image_cache_lifetime as common
from tools.build_server_hash_perf import sha

ROOT = Path('/mnt/DATA/xsim-linux-cache/v1b-compare-claude')
EVIDENCE = Path('/home/sal/dev/xsim-linux/.cache/evidence/robustness/20261120-token-service-race/compare-claude')
COMBINED = Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx-combined-claude')
SOURCES = {
    'A': (Path('/mnt/DATA/xsim-linux-cache/v1b-claude/b-candidate2'),
          'b6226d55a5802a4cbfcce5888535ab97935d67dbe0b963ea376c3ee24efa48b8'),
    'B': (Path('/mnt/DATA/xsim-linux-cache/v1b-neon/b-shmem'),
          'd007e56cc7de4a506cc17b712d45a8737c38b45fff09da2d6b9b8f577d01d9cf'),
}
ADAPTERS = ('libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib')
STOCK_CONTROLLER = Path('/mnt/DATA/xsim-linux-cache/v1/b1/controller')
LOG = 'run-log.md'


def note(text):
    import time
    with (EVIDENCE / LOG).open('a') as stream:
        stream.write(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()) + ': ' + text + '\n')


def route():
    """Send shared helpers' receipts and notes to this round's evidence."""
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    common.EVIDENCE = EVIDENCE
    common.note = note


def verify(bundle, expected=None):
    provider = Path(bundle) / 'provider'
    digest = sha(provider / 'snapshot.json')
    if expected and digest != expected:
        raise ValueError(f'{bundle}: snapshot {digest} != {expected}')
    files = json.loads((provider / 'snapshot.json').read_text())['files']
    bad = [n for n, h in files.items() if sha(provider / n) != h]
    if bad:
        raise ValueError(f'{bundle}: hash mismatch {bad}')
    return digest


def freeze(path):
    for p in [*Path(path).rglob('*'), Path(path)]:
        if not p.is_symlink():
            p.chmod(p.stat().st_mode & ~0o222)


def copy(label):
    source, expected = SOURCES[label]
    verify(source, expected)
    dest = ROOT / ('b-' + label)
    if dest.exists():
        raise ValueError('exists: ' + str(dest))
    # Relative symlinks (../../v1/b1/...) resolve identically one level below the cache root.
    shutil.copytree(source, dest, symlinks=True)
    digest = verify(dest, expected)
    note(f'b-{label} copied from {source}, snapshot {digest} verified')
    return digest


def combined():
    dest = ROOT / 'b-C'
    if dest.exists():
        raise ValueError('exists: ' + str(dest))
    server.ROOT, server.SOURCE, server.EVIDENCE = ROOT, COMBINED, EVIDENCE
    server.NAME = 'xsim-token-build-compare-claude'
    server.build('candidate2', 'C-server')
    built = ROOT / 'b-C-server'
    verify(built)
    a, b = ROOT / 'b-A', ROOT / 'b-B'
    verify(a, SOURCES['A'][1]); verify(b, SOURCES['B'][1])
    shutil.copytree(a, dest, symlinks=True, ignore=lambda d, names: ['provider'] if Path(d) == a else [])
    provider = dest / 'provider'
    provider.mkdir()
    manifest = json.loads((a / 'provider/snapshot.json').read_text())
    origin = {}
    for name in manifest['files']:
        src = built / 'provider' / name if name == 'darlingserver' else (b if name in ADAPTERS else a) / 'provider' / name
        (provider / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, provider / name)
        origin[name] = str(src)
    files = {n: sha(provider / n) for n in manifest['files']}
    a_files = json.loads((a / 'provider/snapshot.json').read_text())['files']
    b_files = json.loads((b / 'provider/snapshot.json').read_text())['files']
    changed = sorted(n for n in files if files[n] != a_files[n])
    assert set(changed) == {'darlingserver', *ADAPTERS}, changed
    assert all(files[n] == b_files[n] for n in ADAPTERS)
    (provider / 'snapshot.json').write_text(json.dumps({
        **manifest, 'files': files,
        'parent_snapshot_sha256': sha(a / 'provider/snapshot.json'),
        'composition': dict(server_source=str(COMBINED), server_bundle=str(built),
                            adapters_from=str(b), origin=origin)}, indent=2) + '\n')
    freeze(provider)
    digest = sha(provider / 'snapshot.json')
    note(f'b-C frozen {digest}; changed vs A {changed}')
    return digest


def controller(wrapper=Path(__file__).resolve().parent / 'fixedroot_dwell.py', stock=STOCK_CONTROLLER, dest=None):
    """Overlay: stock controller entries as symlinks, the dwell wrapper as
    tools/run_display_fixedroot.py and the stock file beside it."""
    dest = Path(dest or ROOT / 'controller-dwell')
    if dest.exists():
        raise ValueError('exists: ' + str(dest))
    (dest / 'tools').mkdir(parents=True)
    for p in stock.iterdir():
        if p.name != 'tools':
            (dest / p.name).symlink_to(p)
    links = {}
    for p in sorted((stock / 'tools').iterdir()):
        if p.name in ('__pycache__', 'run_display_fixedroot.py'):
            continue
        (dest / 'tools' / p.name).symlink_to(p)
        links[p.name] = str(p)
    (dest / 'tools/run_display_fixedroot_stock.py').symlink_to(stock / 'tools/run_display_fixedroot.py')
    shutil.copy2(wrapper, dest / 'tools/run_display_fixedroot.py')
    receipt = dict(wrapper_sha256=sha(dest / 'tools/run_display_fixedroot.py'),
                   stock_sha256=sha(stock / 'tools/run_display_fixedroot.py'),
                   stock=str(stock), symlinks=len(links))
    (dest / 'snapshot.json').write_text(json.dumps(receipt, indent=2) + '\n')
    freeze(dest)
    return receipt


if __name__ == '__main__':
    route()
    ROOT.mkdir(exist_ok=True)
    step = sys.argv[1]
    if step in SOURCES:
        print(copy(step))
    elif step == 'C':
        print(combined())
    elif step == 'controller':
        receipt = controller()
        note('controller-dwell frozen ' + sha(ROOT / 'controller-dwell/snapshot.json') + ' ' + json.dumps(receipt))
        print(receipt)
    else:
        raise SystemExit('A|B|C|controller')
