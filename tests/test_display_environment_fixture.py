"""Exact generation: repeated hardware stops and genuine signals on four threads."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_client_exit import observe

ROOT=Path('/mnt/DATA/xsim-linux-cache/display-client-environment-20261028-r2')
SOURCE=Path(__file__).resolve().parents[1]/'tools/display_environment_fixture.c'

class EnvironmentFixture(unittest.TestCase):
    def test_qualification_records_exact_counts_and_retains_guard(self):
        ROOT.mkdir(parents=True,exist_ok=True)
        frozen=ROOT/'environment-fixture'
        pin=ROOT/'environment-fixture.json'
        if shutil.which('cc'):
            subprocess.run(['cc','-O0','-g','-no-pie','-pthread',str(SOURCE),'-o',str(frozen)],check=True,capture_output=True)
            symbols=subprocess.check_output(['nm',str(frozen)],text=True)
            sites=[(int(next(x.split()[0] for x in symbols.splitlines() if x.endswith(' '+name)),16),'rdi',name=='blob') for name in ('key','blob')]
            pin.write_text(json.dumps(dict(source=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),binary=hashlib.sha256(frozen.read_bytes()).hexdigest(),sites=sites)))
        metadata=json.loads(pin.read_text())
        self.assertEqual(metadata['source'],hashlib.sha256(SOURCE.read_bytes()).hexdigest())
        self.assertEqual(metadata['binary'],hashlib.sha256(frozen.read_bytes()).hexdigest())
        results=[]
        for fault in (False,True):
            with contextlib.nullcontext(tempfile.mkdtemp(dir=ROOT)) as tmp:
                out=Path(tmp)
                for attached in (False,True):
                    with (out/(str(attached)+'.stdout')).open('w') as stream:
                        child=subprocess.Popen([str(frozen)]+(['fault'] if fault else []),stdout=stream,stderr=subprocess.STDOUT)
                        try:
                            if attached:
                                self.assertEqual(observe(child.pid,out/'observer',45,sites_override=metadata['sites'],environment=True),0)
                            code=child.wait(timeout=15)
                            self.assertEqual(code,-signal.SIGSEGV if fault else 78)
                        finally:
                            if child.poll() is None:child.kill();child.wait()
                    actual=(out/(str(attached)+'.stdout')).read_text()
                    if not attached:self.assertIn('COUNTS rt=32 raised=32 instruction=32',actual)
                    results.append(dict(fault=fault,attached=attached,exit_code=code,counts=actual,exact='COUNTS rt=32 raised=32 instruction=32' in actual))
                text=(out/'observer/stdout').read_text()
                results[-1].update(hits=text.count('XSIM_ENV_HIT '),target_hits=text.count('XSIM_EXIT_OBSERVATION environment_site_'),detached='XSIM_DETACHED' in text,fatal_trap='Program terminated with signal SIGTRAP' in text)
                waits=json.loads((out/'observer/debugger-helper-waits.json').read_text())
                # Preserve complete raw streams and generated script outside temporary cleanup.
                destination=ROOT/(('container-' if os.path.exists('/workspace') else 'host-')+('fault' if fault else 'normal'))
                shutil.copytree(out,destination,dirs_exist_ok=True)
                for pid,status in waits:
                    self.assertFalse(Path('/proc',str(pid)).exists())
        passed=all(r['exact'] and (not r['attached'] or (r['hits']==65 and r['target_hits']==33 and r['detached'] and not r['fatal_trap'])) for r in results)
        receipt=dict(qualified=passed,scope='Linux host process; not Darling execution',results=results,observer_sha256=hashlib.sha256((SOURCE.parent/'observe_display_client_exit.py').read_bytes()).hexdigest(),source_sha256=metadata['source'],binary_sha256=metadata['binary'])
        (ROOT/('container-qualification.json' if os.path.exists('/workspace') else 'host-qualification.json')).write_text(json.dumps(receipt,indent=2))
        from observe_display_client_exit import require_environment_capture
        with self.assertRaisesRegex(RuntimeError,'three attempts exhausted'):
            require_environment_capture()
        if os.environ.get('XSIM_REQUIRE_ENVIRONMENT_QUALIFICATION'):
            self.assertTrue(passed,json.dumps(receipt))
