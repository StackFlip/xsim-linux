"""Run the retained authored LS API caller in bootstrap's existing lifecycle."""
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import run_bootstrap_lsd_user_container as c


def request(spec, output, binary):
    command = spec['exact_command'][:]
    command[15]='/Volumes/SystemRoot'+str(output/'mapdb-client.stdout')
    command[16]='/Volumes/SystemRoot'+str(output/'mapdb-client.stderr')
    command[17:20]=['/Volumes/SystemRoot'+str(binary), '/Volumes/SystemRoot'+str(c.RT/'Applications/Preferences.app'), 'com.apple.Preferences']
    return command


def main():
    output=Path(sys.argv[1]);c.OUT=output
    binary=c.LARGE/'display-ls-client-init-scope-20261028-r1/ls-client-logged-sim'
    state=json.loads((c.LARGE/'bootstrap-mixed-fullpath-repair-receiving-20261030-r12/prepared/candidate-state.json').read_text())
    c.save(output/'client-image.json',dict(path=str(binary),sha256=c.sha(binary)))
    witness=binary.parent
    private=output/'client-view';private.mkdir()
    shutil.copy2(binary,private/binary.name)
    assert c.sha(private/binary.name)==c.sha(binary)
    c.run('private-client-log',['mount','--bind',str(private),str(witness)])
    try:
        c.run('client-disk-floor',['python3','/workspace/tools/disk_floor.py'])
        c.run('mapdb-client',request(json.loads(Path(state['run_spec']).read_text()),output,binary),150,False)
    finally:c.run('private-client-log-unmount',['umount',str(witness)],check=False)

if __name__=='__main__':main()
