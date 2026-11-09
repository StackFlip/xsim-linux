"""Observe one Settings xpcproxy lifetime in the display container, read-only."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.observe_systemstatus_spawn import render, stages
from tools.build_filesystem_identity import sha

PROXY_SHA = '196575f63b6e79d56228f93f795c1b2e351d59de29625faefa044ec351fb8d36'


def selected(argv):
    parts = argv.split(b'\0')
    return (len(parts) > 1 and parts[0] == b'xpcproxy_sim' and
            parts[1].startswith(b'UIKitApplication:com.apple.Preferences[') and
            parts[1].endswith(b'][rb-legacy]'))


def invoke_stages(address):
    result = stages(address)
    result['request']['capture'] = dict(
        path='string(rdx)', argv0='string(word(r8))',
        label='string(word(r8+8))', description='opaque(rcx,48)',
        attributes='opaque(word(rcx+8),word(rcx))',
        files='opaque(word(rcx+24),word(rcx+16))',
        ports='opaque(word(rcx+40),word(rcx+32))')
    return result


def configuration(pid, start, maps, address):
    images = {}
    for line in maps.splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) != 6 or 'r-x' not in parts[1]:
            continue
        path = parts[5]
        if not path.startswith('/') or not Path(path).is_file():
            continue
        if path in images:
            continue
        data = Path(path).read_bytes()[:4]
        images[path] = dict(image=path, sha256=sha(Path(path)),
                            text_vm=0, fat_offset=16384 if data == b'\xca\xfe\xba\xbe' else 0)
    base = next(v for p,v in images.items() if p.endswith('/libxsim_kernel_base.dylib'))
    proxy = next(v for p,v in images.items() if p.endswith('/xpcproxy_sim'))
    if proxy['sha256'] != PROXY_SHA:
        raise ValueError('original xpcproxy hash mismatch')
    cfg = dict(base, images=images, pid=pid, start_ticks=start,
               main_image=dict(suffix=proxy['image'],sha256=PROXY_SHA),
               initial=['request'], stages=invoke_stages(address), max_events=2)
    # End at the paired return so a quiet process cannot leave the observer attached.
    cfg['stages']['result'].pop('static_add')
    cfg['stages']['result']['finish'] = True
    return cfg


def capture(root, address):
    root = Path(root)
    started = time.time()
    (root/'spawn-monitor-ready.json').write_text(json.dumps(dict(unix=started,pid=os.getpid())))
    while time.time()-started < 12600 and not (root/'finish').exists():
        for proc in Path('/proc').glob('[0-9]*'):
            try:
                argv = (proc/'cmdline').read_bytes()
                if not selected(argv):
                    continue
                maps = (proc/'maps').read_text()
                if '/xpcproxy_sim' not in maps or '/libxsim_kernel_base.dylib' not in maps:
                    continue
                start = (proc/'stat').read_text().rsplit(')',1)[1].split()[19]
                cfg = configuration(int(proc.name),start,maps,address)
            except (OSError, StopIteration):
                continue
            (root/'spawn-target.json').write_text(json.dumps(dict(pid=int(proc.name),start_ticks=start,argv_hex=argv.hex(),maps=maps,unix=time.time()),indent=2))
            (root/'spawn-config.json').write_text(json.dumps(cfg,indent=2))
            # Generated capture code stays in tools; evidence contains configuration/output only.
            script = Path('/workspace/tools')/('display_spawn_capture_'+proc.name+'.gdb')
            script.write_text(render(cfg))
            command = ['gdb','-q','-nx','-batch','-p',proc.name,'-x',str(script)]
            before = time.time()
            try:
                with (root/'spawn.stdout').open('w') as out, (root/'spawn.stderr').open('w') as err:
                    child = subprocess.Popen(command,stdout=out,stderr=err,start_new_session=True)
                    try: child.wait(timeout=180)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid,signal.SIGINT)
                        child.wait(timeout=30)
                (root/'spawn-result.json').write_text(json.dumps(dict(command=command,exit_code=child.returncode,unix=before,elapsed=time.time()-before,script_sha256=sha(script)),indent=2))
                return child.returncode
            finally:
                script.unlink()
        time.sleep(.1)
    (root/'spawn-not-found.json').write_text(json.dumps(dict(unix=time.time(),elapsed=time.time()-started)))
    return 2


if __name__ == '__main__':
    raise SystemExit(capture(sys.argv[1],int(sys.argv[2],0)))
