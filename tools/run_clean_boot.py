"""Launch an explicitly selected clean tree with host and container file observers."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools import lifetime_load
from tools.metal_host_config import (
    DEFAULT_METAL_SNAPSHOT,
    DEFAULT_METAL_TARGET_PROG,
    select_vk_icd,
    verify_metal_snapshot,
)


def resolve_clean_boot_metal_snapshot(
    output,
    *,
    enable_metal=True,
    metal_snapshot=None,
    require_metal=False,
):
    """Resolve the frozen Metal snapshot: explicit -> env -> default snapshot -> <build>/metal-host."""
    if not enable_metal:
        return None
    if metal_snapshot is not None:
        return Path(metal_snapshot)
    env_snap = os.environ.get('XSIM_METAL_HOST_SNAPSHOT')
    if env_snap:
        return Path(env_snap)
    if DEFAULT_METAL_SNAPSHOT.exists() or DEFAULT_METAL_SNAPSHOT.is_symlink():
        return DEFAULT_METAL_SNAPSHOT
    build_snap = Path(output) / 'metal-host'
    if build_snap.exists() or build_snap.is_symlink():
        return build_snap
    if require_metal:
        raise FileNotFoundError(
            f'Metal requested (--metal) but no frozen Metal snapshot found at {DEFAULT_METAL_SNAPSHOT} or {build_snap}'
        )
    return None


def build_clean_boot_env(
    output,
    tree,
    *,
    short=False,
    diagnostic=False,
    enable_metal=True,
    metal_snapshot=None,
    vk_icd=None,
    lp_threads=None,
    metal_target_prog=None,
    require_metal=False,
):
    output, tree = Path(output), Path(tree)
    controller = Path(__file__).resolve().parents[1] if diagnostic else output/'controller'
    resolved_snap = resolve_clean_boot_metal_snapshot(
        output,
        enable_metal=enable_metal,
        metal_snapshot=metal_snapshot,
        require_metal=require_metal,
    )
    if resolved_snap is not None:
        verify_metal_snapshot(resolved_snap)
        resolved_snap = resolved_snap.resolve()
        resolved_icd = select_vk_icd(vk_icd)
        resolved_target = (
            metal_target_prog
            if metal_target_prog is not None
            else (os.environ.get('XSIM_METAL_HOST_TARGET_PROG') or DEFAULT_METAL_TARGET_PROG)
        )
        display_provider = str(resolved_snap / 'display-provider')
    else:
        resolved_icd = None
        resolved_target = None
        display_provider = str(output / 'display')

    env=dict(os.environ,PYTHONPATH=str(controller),PYTHONDONTWRITEBYTECODE='1',XSIM_BUILD_OUTPUT=str(output),XSIM_DISPLAY_CONTAINER='xsim-clean-boot',XSIM_RENDER_OUTPUT=str(tree),XSIM_RENDER_PREFIX=str(tree/'prefix'),XSIM_DISPLAY_HOST_PROVIDER=display_provider,XSIM_FRAME_INTERVAL='10',XSIM_PREFERENCES_WATCH='1',XSIM_PREFERENCES_FOLLOW_HANDSHAKE='1',XSIM_CLEAN_GATE='0',XSIM_SETTINGS_INTERACT='1',XSIM_SETTINGS_SECOND_BOOT='1',XSIM_REGISTRATION_ONLY='1' if short else '0',XSIM_DISPLAY_KEEP_SERVING='1',XSIM_DISPLAY_SYSTEMSTATUS='1',XSIM_DISPLAY_FRAME_CAPTURE='1',XSIM_DISPLAY_DATA_SNAPSHOTS='1')
    if resolved_snap is not None:
        env['XSIM_METAL_ENABLE'] = '1'
        env['XSIM_METAL_HOST_SNAPSHOT'] = str(resolved_snap)
        env['XSIM_METAL_HOST_TARGET_PROG'] = resolved_target
        env['XSIM_VK_ICD'] = resolved_icd
        if lp_threads is not None:
            env['XSIM_LP_THREADS'] = str(lp_threads)
        elif env.get('XSIM_LP_THREADS'):
            pass
        elif 'lvp_icd' in resolved_icd:
            env['XSIM_LP_THREADS'] = '1'
        else:
            env.pop('XSIM_LP_THREADS', None)
    else:
        env['XSIM_METAL_ENABLE'] = '0'
        for key in ('XSIM_METAL_HOST_SNAPSHOT', 'XSIM_METAL_HOST_TARGET_PROG', 'XSIM_VK_ICD', 'XSIM_LP_THREADS'):
            env.pop(key, None)
    return controller, env


def run(
    output,
    tree,
    evidence,
    short=False,
    diagnostic=False,
    *,
    enable_metal=True,
    metal_snapshot=None,
    vk_icd=None,
    lp_threads=None,
    metal_target_prog=None,
    require_metal=False,
    prepare=False,
):
    output,tree,evidence=map(Path,(output,tree,evidence)); evidence.mkdir(parents=True)
    controller, env = build_clean_boot_env(
        output,
        tree,
        short=short,
        diagnostic=diagnostic,
        enable_metal=enable_metal,
        metal_snapshot=metal_snapshot,
        vk_icd=vk_icd,
        lp_threads=lp_threads,
        metal_target_prog=metal_target_prog,
        require_metal=require_metal,
    )
    subprocess.run([sys.executable,str(Path(__file__).resolve().parent/'disk_floor.py')],check=True)
    if prepare:
        prep_cmd = [
            'docker', 'exec', '--user', 'root',
            '-e', 'XSIM_DISPLAY_CONTAINER=xsim-clean-boot',
            '-e', f'XSIM_METAL_ENABLE={env["XSIM_METAL_ENABLE"]}',
        ]
        if 'XSIM_METAL_HOST_SNAPSHOT' in env:
            prep_cmd.extend(['-e', f'XSIM_METAL_HOST_SNAPSHOT={env["XSIM_METAL_HOST_SNAPSHOT"]}'])
        if 'XSIM_METAL_HOST_TARGET_PROG' in env:
            prep_cmd.extend(['-e', f'XSIM_METAL_HOST_TARGET_PROG={env["XSIM_METAL_HOST_TARGET_PROG"]}'])
        prep_cmd.extend([
            '--workdir', str(controller),
            'xsim-clean-boot', 'python3', '-B', '-m', 'tools.prepare_clean_boot',
            str(output), str(tree),
        ])
        if env['XSIM_METAL_ENABLE'] == '1':
            prep_cmd.extend([
                '--metal',
                '--metal-snapshot', env['XSIM_METAL_HOST_SNAPSHOT'],
                '--metal-target-prog', env['XSIM_METAL_HOST_TARGET_PROG'],
            ])
        else:
            prep_cmd.append('--no-metal')
        subprocess.run(prep_cmd, check=True)
    stop=evidence/'load-stop';sampler=threading.Thread(target=lifetime_load.monitor,args=(evidence/'load.jsonl',stop));sampler.start()
    observers=[];start=time.time();result={}
    try:
        for name,argv in [('container',['docker','exec','--user','root','--workdir',str(output/'controller'),'--env','XSIM_FILE_IDENTITIES=1','xsim-clean-boot','python3','-B','-m','tools.darling_file_observer','observe',str(tree/'file-use-container'),str(tree/'prefix'),'0.5',str(tree/'file-use-container-stop'),'/',str(output.parent),'/ios-mount-root']),('host',['docker','run','--rm','--name','xsim-clean-file-observer','--network','none','--privileged','--pid','host','xsim-native-builder:24.04','nsenter','-t','1','-m','--','/usr/bin/python3','-c',"import os;os.environ['XSIM_FILE_IDENTITIES']='1';os.chdir("+repr(str(output/'controller'))+");from tools.darling_file_observer import observe;observe("+repr(str(tree/'file-use-host'))+",'', ['/', '/mnt/DATA','/home'], .5,"+repr(str(tree/'file-use-host-stop'))+",comm='')"])]:
            f=(evidence/(name+'.log')).open('w');p=subprocess.Popen(argv,stdout=f,stderr=subprocess.STDOUT);observers.append((name,p,f))
        deadline=time.monotonic()+60
        while not all((tree/('file-use-'+n)/'observer-ready').exists() for n,_,_ in observers):
            if time.monotonic()>deadline:raise RuntimeError('file observers not ready')
            time.sleep(.2)
        argv=[sys.executable,'-B','-m','tools.run_provider_registration' if os.environ.get('XSIM_REGISTRATION_STACK') == '1' else 'tools.run_display_fixedroot','launch']
        with (evidence/'stdout').open('w') as out,(evidence/'stderr').open('w') as err:
            p=subprocess.run(argv,env=env,cwd=controller,stdout=out,stderr=err)
        result=dict(command=argv,environment={k:v for k,v in env.items() if k.startswith('XSIM_')},exit_code=p.returncode,elapsed_seconds=time.time()-start)
    finally:
        for n,_,_ in observers:
            subprocess.run(['docker','exec','--user','root','xsim-clean-boot','touch',str(tree/('file-use-'+n+'-stop'))],check=False)
        for n,p,f in observers:
            try:p.wait(timeout=60)
            except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=30)
            f.close();result[n+'_observer_exit']=p.returncode
        stop.touch();sampler.join();result['load']=json.loads((evidence/'load.jsonl.summary.json').read_text())
        (evidence/'result.json').write_text(json.dumps(result,indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('tree', type=Path)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--short', action='store_true')
    parser.add_argument('--diagnostic', action='store_true')
    parser.add_argument('--prepare', action='store_true')
    metal_group = parser.add_mutually_exclusive_group()
    metal_group.add_argument('--metal', action='store_true')
    metal_group.add_argument('--no-metal', action='store_true')
    parser.add_argument('--metal-snapshot', type=Path, default=None)
    parser.add_argument('--vk-icd', default=None)
    parser.add_argument('--lp-threads', type=int, default=None)
    parser.add_argument('--metal-target-prog', default=None)
    args = parser.parse_args(argv)
    if args.no_metal:
        enable_metal = False
        require_metal = False
    elif args.metal:
        enable_metal = True
        require_metal = True
    else:
        enable_metal = os.environ.get('XSIM_METAL_ENABLE') != '0'
        require_metal = False
    run(
        args.output,
        args.tree,
        args.evidence,
        short=args.short,
        diagnostic=args.diagnostic,
        enable_metal=enable_metal,
        metal_snapshot=args.metal_snapshot,
        vk_icd=args.vk_icd,
        lp_threads=args.lp_threads,
        metal_target_prog=args.metal_target_prog,
        require_metal=require_metal,
        prepare=args.prepare,
    )


if __name__=='__main__':
    main()
