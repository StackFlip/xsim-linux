"""Build the owned platform-7 read-query control; never install."""
import argparse
import json
from pathlib import Path
from tools.build_sandbox_audit_token_probe import compile, sha, tbd, undefined
from tools.observe_native_getcwd import record

ROOT=Path(__file__).resolve().parents[1]


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    source=ROOT/'native/sandbox_posix_shm_probe.c'
    obj=output/'probe.o'
    compile_command=compile(source,obj)
    tbd(output/'system.tbd',undefined(obj))
    program=output/'sandbox_posix_shm_probe_sim'
    link=['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',
          str(output/'system.tbd'),str(obj),'-o',str(program)]
    record(output,'link',link).check_returncode()
    (output/'manifest.json').write_text(json.dumps(dict(source_sha256=sha(source),
        executable_sha256=sha(program),compile_command=compile_command,link_command=link),indent=2)+'\n')
    return program


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    build(p.parse_args().output.resolve())
