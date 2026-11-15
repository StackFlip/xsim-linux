"""Launch an explicitly selected clean tree with host and container file observers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tools import lifetime_load
import threading


def run(output, tree, evidence, short=False, diagnostic=False):
    output,tree,evidence=map(Path,(output,tree,evidence)); evidence.mkdir(parents=True)
    controller = Path(__file__).resolve().parents[1] if diagnostic else output/'controller'
    env=dict(os.environ,PYTHONPATH=str(controller),PYTHONDONTWRITEBYTECODE='1',XSIM_BUILD_OUTPUT=str(output),XSIM_DISPLAY_CONTAINER='xsim-clean-boot',XSIM_RENDER_OUTPUT=str(tree),XSIM_RENDER_PREFIX=str(tree/'prefix'),XSIM_DISPLAY_HOST_PROVIDER=str(output/'display'),XSIM_FRAME_INTERVAL='10',XSIM_PREFERENCES_WATCH='1',XSIM_PREFERENCES_FOLLOW_HANDSHAKE='1',XSIM_CLEAN_GATE='0',XSIM_SETTINGS_INTERACT='1',XSIM_SETTINGS_SECOND_BOOT='1',XSIM_REGISTRATION_ONLY='1' if short else '0',XSIM_DISPLAY_KEEP_SERVING='1',XSIM_DISPLAY_SYSTEMSTATUS='1',XSIM_DISPLAY_FRAME_CAPTURE='1',XSIM_DISPLAY_DATA_SNAPSHOTS='1')
    subprocess.run([sys.executable,str(Path(__file__).resolve().parent/'disk_floor.py')],check=True)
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

if __name__=='__main__':run(*sys.argv[1:4],short='--short' in sys.argv,diagnostic='--diagnostic' in sys.argv)
