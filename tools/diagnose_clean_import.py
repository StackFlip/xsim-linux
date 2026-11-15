"""Bound a diagnostic lifetime at UI import and sample its waiting client."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tools import lifetime_load


def client_pid(rows):
    return next((r['pid'] for r in rows if r['argv'].startswith('/Volumes/SystemRoot') and '/bootstrap-runtime-launch ' in r['argv']), None)


def execute():
    from tools import run_display_minutetimer as clock
    root = Path(os.environ['XSIM_RENDER_OUTPUT'])
    original = clock.display.lifecycle.command
    def command(label, argv, timeout=120, check=True):
        if label != 'import-ui':
            return original(label, argv, timeout, check)
        proc = subprocess.Popen(argv, stdout=(root/'import-ui.stdout').open('w'), stderr=(root/'import-ui.stderr').open('w'))
        started = time.time()
        try:
            time.sleep(2)
            script = "import json,pathlib; r=[]\nfor p in pathlib.Path('/proc').glob('[0-9]*'):\n try:r.append(dict(pid=int(p.name),argv=(p/'cmdline').read_bytes().replace(b'\\0',b' ').decode()))\n except OSError:pass\nprint(json.dumps(r))"
            rows=json.loads(subprocess.check_output(['docker','exec','--user','root',os.environ['XSIM_DISPLAY_CONTAINER'],'python3','-c',script]))
            (root/'import-processes.json').write_text(json.dumps(rows,indent=2))
            pid=client_pid(rows)
            if pid:
                cmd=['docker','exec','--user','root',os.environ['XSIM_DISPLAY_CONTAINER'],'python3','-c',"from tools.sample_process_stacks import sample,identity;sample("+str(pid)+",identity("+str(pid)+"),"+repr(str(root/'client-stack'))+",1,0)"]
                subprocess.run(cmd,check=True)
            proc.wait(timeout=timeout)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
            (root/'import-ui.json').write_text(json.dumps(dict(command=argv,exit_code=proc.returncode,elapsed_seconds=time.time()-started),indent=2))
            (root/'finish').touch()
        return subprocess.CompletedProcess(argv,proc.returncode)
    clock.display.lifecycle.command=command
    clock.execute()


def launch():
    from tools import run_display_fixedroot as controller
    root=Path(os.environ['XSIM_RENDER_OUTPUT'])
    original=subprocess.Popen
    def popen(args,*a,**kw):
        if args==[sys.executable,'-m','tools.run_display_fixedroot','execute']:
            args=[sys.executable,'-m','tools.diagnose_clean_import','execute']
        return original(args,*a,**kw)
    subprocess.Popen=popen
    stop=root/'load-stop'; sampler=__import__('threading').Thread(target=lifetime_load.monitor,args=(root/'load.jsonl',stop));sampler.start()
    try:controller.launch(str(root))
    finally:stop.touch();sampler.join();subprocess.Popen=original

if __name__=='__main__':
    execute() if sys.argv[1]=='execute' else launch()
