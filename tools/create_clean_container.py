"""Create the clean workstream container with the display owner's bind options."""
import json
from pathlib import Path
import subprocess
import sys
import time


def create(image, evidence):
    evidence=Path(evidence);evidence.mkdir(parents=True,exist_ok=True)
    spec=json.loads(subprocess.check_output(['docker','inspect','xsim-display']))[0]
    argv=['docker','create','--name','xsim-clean-boot','--cap-add','SYS_ADMIN','--cap-add','SYS_PTRACE','--device','/dev/fuse','--security-opt','seccomp=unconfined','--security-opt','apparmor=unconfined']
    for mount in spec['Mounts']:
        arg='type=bind,source='+mount['Source']+',target='+mount['Destination']
        if not mount['RW']:arg+=',readonly'
        argv+=['--mount',arg]
    argv+=['--workdir','/workspace',image]
    start=time.monotonic()
    p=subprocess.run(argv,capture_output=True,text=True)
    (evidence/'container-create.json').write_text(json.dumps(dict(command=argv,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr,elapsed_seconds=time.monotonic()-start,reference=spec),indent=2))
    p.check_returncode()

if __name__=='__main__':create(*sys.argv[1:])
