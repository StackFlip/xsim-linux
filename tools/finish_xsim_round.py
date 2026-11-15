"""Sequential build/compare/final-discovery driver; never overlaps a lifetime."""
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'.cache/evidence/clean-build/20261115-one-command-r1'
BASE=Path('/mnt/DATA/xsim-linux-cache/clean-one-command-20261115-r1')


def command(name,argv):
    started=time.time()
    with (E/(name+'.stdout')).open('w') as out,(E/(name+'.stderr')).open('w') as err:
        result=subprocess.run(argv,stdout=out,stderr=err,cwd=ROOT)
    receipt=dict(command=argv,exit_code=result.returncode,started_unix=started,elapsed_seconds=time.time()-started)
    (E/(name+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
    return result.returncode


def main():
    # This driver is invoked only after the inventory lifecycle has settled.
    active=subprocess.check_output(['docker','top','xsim-display','-eo','args'],text=True)
    if any(word in active for word in ('darlingserver','run_display_owned_server','darling_file_observer')):
        raise RuntimeError('refusing build/discovery while a display lifetime or observer runs')
    for n in (1,2):
        if command('build-'+str(n),['bash','tools/build_xsim.sh','/home/sal/dev/stackflip/darling',str(BASE/('build-'+str(n)))]):
            break
    else:
        for name,left,right in (
            ('builds',BASE/'build-1/provider',BASE/'build-2/provider'),
            ('m1d',BASE/'build-1/provider',Path('/mnt/DATA/xsim-linux-cache/clean-source-conversion-20261112-r1/provider-m1d'))):
            command('compare-'+name,[sys.executable,'-m','tools.compare_xsim_builds',str(left),str(right),str(E/('compare-'+name+'.json'))])
    command('unit-discovery',[sys.executable,'-m','unittest','discover','-s','tests'])


if __name__=='__main__':main()
