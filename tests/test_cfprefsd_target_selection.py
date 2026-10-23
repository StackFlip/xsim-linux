"""Exercise delayed exec and delayed executable library mapping on real /proc."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from tools.cfprefsd_target_selection import poll_once


class CFPrefsdTargetSelectionTests(unittest.TestCase):
    def test_waits_for_exec_and_late_library_then_resolves(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', '/mnt/DATA/xsim-linux-cache')) as folder:
            root = Path(folder)
            binary = root / 'usr/sbin/cfprefsd'
            binary.parent.mkdir(parents=True)
            library = root / 'late.so'
            lib_source = root / 'late.c'
            lib_source.write_text('int late_site(void) { return 42; }\n')
            subprocess.run(['gcc', '-shared', '-fPIC', '-o', str(library), str(lib_source)], check=True, capture_output=True)
            source = root / 'fixture.c'
            source.write_text('#include <dlfcn.h>\n#include <unistd.h>\nint main(int n,char**v){usleep(350000);if(!dlopen(v[1],RTLD_NOW))return 2;sleep(3);}\n')
            subprocess.run(['gcc', '-o', str(binary), str(source), '-ldl'], check=True, capture_output=True)
            symbol = next(int(parts[0], 16) for line in subprocess.check_output(['nm', '-D', str(library)], text=True).splitlines()
                          if len(parts := line.split()) == 3 and parts[2] == 'late_site')
            spec = dict(suffix=str(library), sha256=hashlib.sha256(library.read_bytes()).hexdigest(), text_vm=0, fat_offset=0)
            config = dict(images=dict(cf=spec, kernel=spec), sites=dict(late=['cf', symbol]))
            launcher = root / 'xpcproxy_sim'
            launcher.symlink_to('/bin/sh')
            # The same PID starts with the pre-exec command and maps late.so only later.
            process = subprocess.Popen([str(launcher), '-c', 'sleep .2; exec "$1" "$2"', 'fixture', str(binary), str(library)])
            polls = []
            try:
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    result = poll_once(config, pids=[process.pid])
                    polls.append(result)
                    if result['target']:
                        break
                    time.sleep(.025)
                self.assertTrue(result['target'], polls)
                self.assertTrue(any(not p['target'] and not p['misses'] for p in polls))
                self.assertTrue(any('missing executable image' in m['error'] for p in polls for m in p['misses']))
                self.assertEqual(result['resolution']['sites']['late']['sha256'], spec['sha256'])
                self.assertEqual(result['target']['pid'], process.pid)
                self.assertFalse(poll_once(config, [(process.pid, result['target']['starttime'])], [process.pid])['target'])
            finally:
                process.terminate()
                process.wait(timeout=5)
