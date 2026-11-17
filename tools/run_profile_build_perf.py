"""Round-four bounded measurement entry point using the existing qualified driver."""
import argparse
from pathlib import Path
import shutil
import sys
if "--private-preparation" not in sys.argv:
    from tools import run_server_hash_perf as driver

BASE = Path('/mnt/DATA/xsim-linux-cache')
EVIDENCE = Path(__file__).resolve().parents[1]/'.cache/evidence/performance/20261117-profile-and-build-r4'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--profile', action='store_true')
    parser.add_argument('--optimized', action='store_true')
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--private-preparation', action='store_true')
    args = parser.parse_args()
    if args.private_preparation:
        from tools import run_display_minutetimer as controller
        real = controller.display.lifecycle.command
        class Prepared(Exception):
            pass
        def command(label, argv, *a, **kw):
            if label == 'load-parent':
                raise Prepared()
            return real(label, argv, *a, **kw)
        controller.display.lifecycle.command = command
        try:
            controller.execute()
        except Prepared:
            print('Private mounts and services prepared; stopped before load-parent')
        return
    driver.ROOT = BASE/'pf4'
    driver.common.BUILD = driver.ROOT/('b2' if args.optimized else 'controlbuild')
    if args.optimized:
        original_environment = driver.common.environment
        def environment(root):
            return {**original_environment(root),
                    'XSIM_BUILD_OUTPUT': str(driver.common.BUILD),
                    'XSIM_DISPLAY_HOST_PROVIDER': str(driver.common.BUILD/'display'),
                    'PYTHONPATH': str(driver.common.BUILD/'controller')}
        driver.common.environment = environment
    driver.EVIDENCE = EVIDENCE
    driver.ROOT.mkdir(exist_ok=True)
    variant = 'opt' if args.optimized else 'ab'
    bundle = driver.ROOT/('bundle-'+variant)
    if not bundle.exists() and not args.optimized:
        shutil.copytree(BASE/'pf3/bundle-ab', bundle, symlinks=False)
    if not (EVIDENCE/'synthetic-qualified.json').exists():
        shutil.copyfile(EVIDENCE.parent/'20261117-server-hash-r3/synthetic-qualified.json', EVIDENCE/'synthetic-qualified.json')
    if driver.controller_starts() >= 6:
        raise ValueError('six controller starts exhausted')
    if args.prepare_only:
        driver.common.EVIDENCE = EVIDENCE
        driver.common.lane(args.name+' preparation')
        driver.pressure_ready()
        original = driver.common.BUILD
        driver.common.BUILD = bundle
        try:
            driver.common.prepare(args.name, 'patched', driver.ROOT/args.name)
        finally:
            driver.common.BUILD = original
        env = driver.common.environment(driver.ROOT/args.name)
        env['XSIM_PREPARATION_ONLY'] = '1'
        try:
            driver.common.command(args.name+'-prepare-private', ['python3', str(Path(__file__).resolve()), args.name, '--private-preparation'], env=env, cwd=original/'controller')
        finally:
            driver.common.command(args.name+'-stop', ['docker', 'stop', '-t', '30', 'xsim-clean-boot'])
    else:
        if args.optimized:
            provider = driver.ROOT/'provider-opt'
            if not provider.exists():
                shutil.copytree(driver.common.BUILD/'provider', provider)
        driver.run(args.name, variant, profile=args.profile)


if __name__ == '__main__':
    main()
