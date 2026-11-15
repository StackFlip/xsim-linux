"""Install one successful source build's stages into a clean Ubuntu image."""
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from tools import lifetime_load
from tools.build_xsim import ROOT, sha


def build(output, tag):
    output = Path(output).resolve()
    receipt = json.loads((output/'receipt.json').read_text())
    if receipt['status'] != 'ok':
        raise ValueError('source build did not succeed')
    for name, row in receipt['outputs'].items():
        if name.startswith(('darling/stage/', 'apfs-source/')) and 'sha256' in row:
            if sha(output/name) != row['sha256']:
                raise ValueError('stage changed: '+name)
    subprocess.run([sys.executable, ROOT/'tools/disk_floor.py'], check=True)
    logs = output/'image-logs'
    logs.mkdir()
    stop = logs/'load-stop'
    sampler = threading.Thread(target=lifetime_load.monitor, args=(logs/'load.jsonl', stop))
    sampler.start()
    (output/'.dockerignore').write_text('darling/build\nlogs\nadapters\nviewer\ndisplay\ndisplay-sysroot\nhost\ncontroller\nhost-kit\nhelpers\n')
    argv = ['docker','build','--network=default','-f',str(ROOT/'runtime/CleanBoot.Dockerfile'),'-t',tag,str(output)]
    start = time.monotonic()
    result = dict(command=argv, source_receipt_sha256=sha(output/'receipt.json'), dockerfile_sha256=sha(ROOT/'runtime/CleanBoot.Dockerfile'))
    try:
        with (logs/'stdout').open('w') as out, (logs/'stderr').open('w') as err:
            proc = subprocess.run(argv, stdout=out, stderr=err)
        result.update(exit_code=proc.returncode, elapsed_seconds=time.monotonic()-start)
        proc.check_returncode()
        result['image'] = json.loads(subprocess.check_output(['docker','image','inspect',tag]))[0]
        result['base_image'] = json.loads(subprocess.check_output(['docker','image','inspect','ubuntu:24.04']))[0]
        result['packages'] = subprocess.check_output(['docker','run','--rm','--name','xsim-clean-package-inventory',tag,'dpkg-query','-W','-f=${Package}\t${Version}\n'],text=True)
    finally:
        stop.touch(); sampler.join()
        result['load'] = json.loads((logs/'load.jsonl.summary.json').read_text())
        (output/'image-receipt.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    build(*sys.argv[1:])
