#!/usr/bin/env python3
"""Build owned signed and unsigned identity fixtures. Never installs."""
import argparse
import json
from pathlib import Path
import subprocess
from tools.build_sandbox_audit_token_probe import ROOT, compile, undefined, tbd, sha

def build(output):
    output.mkdir(parents=True, exist_ok=False)
    source = ROOT / 'native/csops_identity_probe.c'
    obj = output / 'probe.o'
    commands = [compile(source, obj)]
    tbd(output / 'system.tbd', undefined(obj))
    for name, extra in [('csops_identity_probe_sim', ['-adhoc_codesign']), ('csops_identity_unsigned_sim', [])]:
        command = ['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5',
                   *extra, str(output / 'system.tbd'), str(obj), '-o', str(output / name)]
        subprocess.run(command, check=True)
        commands.append(command)
    result = dict(commands=commands, source_sha256=sha(source), files={p.name:sha(p) for p in output.iterdir() if p.is_file()})
    (output / 'manifest.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
