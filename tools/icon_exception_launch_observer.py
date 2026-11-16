"""Select the earliest mapped icon agent and run the qualified throw observer."""
import json
import os
from pathlib import Path
import subprocess
import time
from tools.bootstrap_signal_target import targets
from tools import icon_exception_observer


def breakpoint_address(maps, vm=0x28d5c, fat=0x4000):
    for line in maps.splitlines():
        fields=line.split(maxsplit=5)
        if len(fields)!=6 or not fields[5].endswith('/libobjc.A.dylib'): continue
        lo,hi=(int(n,16) for n in fields[0].split('-')); offset=int(fields[2],16)
        if offset <= vm+fat < offset+hi-lo: return lo+vm+fat-offset
    return None


def run(root, seconds=900):
    root=Path(root); end=time.monotonic()+seconds
    while time.monotonic()<end:
        rows=targets('/System/Library/CoreServices/iconservicesagent')
        if rows:
            row=rows[0]
            maps=Path('/proc/%s/maps'%row['pid']).read_text()
            address=breakpoint_address(maps)
            if address is not None:
                assert row['tracer_pid']==0
                (root/'icon-target.json').write_text(json.dumps(row,indent=2))
                cfg=dict(starttime=row['starttime'],breakpoint=address,output=str(root/'exception.json'))
                argv=['gdb','-q','-nx','-batch','-p',str(row['pid']),'-x','/workspace/tools/icon_exception_observer.py']
                env=dict(os.environ,XSIM_EXCEPTION_CONFIG=json.dumps(cfg),PYTHONPATH='/workspace')
                start=time.time()
                (root/'observer-command.json').write_text(json.dumps(dict(command=argv,config=cfg,unix=start),indent=2))
                with (root/'gdb.stdout').open('w') as out,(root/'gdb.stderr').open('w') as err:
                    proc=subprocess.Popen(argv,env=env,stdout=out,stderr=err)
                    try: status=proc.wait(timeout=600)
                    except subprocess.TimeoutExpired:
                        proc.send_signal(2); status=proc.wait(timeout=30)
                (root/'observer-exit.json').write_text(json.dumps(dict(exit_code=status,elapsed=time.time()-start)))
                return status
        time.sleep(.05)
    raise RuntimeError('icon agent/libobjc mapping not found')


if __name__=='__main__':
    import sys
    raise SystemExit(run(sys.argv[1]))
