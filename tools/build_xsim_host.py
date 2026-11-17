"""Rebuild the measured host launchd against this invocation's new libraries."""
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import build_clean_clients as b


def build(root):
    root=Path(root)
    output=root/'host';output.mkdir()
    evidence=root/'logs/host';evidence.mkdir()
    b.VIBEDARLING=Path(__import__('json').loads((root/'darling/receipt.json').read_text())['checkout'])
    recorder=b.Recorder(evidence)
    original=recorder.run
    def run(command,*args,**kwargs):
        command=list(command)
        if str(command[0]).startswith('clang'):
            command.insert(1,'-DPLATFORM_MacOSX=1')
            if os.environ.get('XSIM_OPTIMIZE') == '1' and '-c' in command:
                command = [arg for arg in command if arg != '-O0']
                command.append('-O2')
        if str(command[0])=='ld64.lld':
            command[command.index('-syslibroot')+1]=root/'darling/stage/core/usr/libexec/darling'
            command.insert(1,'-L'+str(root/'adapters'))
        return original(command,*args,**kwargs)
    recorder.run=run
    b.build_host_launchd(output,dict(system=root/'adapters/inputs/stock/usr/libexec/darling'),recorder,
                        root/'darling/build/src/external/bootstrap_cmds/migcom')


if __name__=='__main__':build(sys.argv[1])
