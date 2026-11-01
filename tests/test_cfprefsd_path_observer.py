"""Qualify only the cfprefsd observer on a standalone synthetic host process."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, observer_path, signal_status

ROOT=Path(__file__).resolve().parents[1]


class CFPrefsPathObserverTests(unittest.TestCase):
    def test_missing_file_operation_errno_signals_and_fault(self):
        self.qualify(False)

    def test_bounded_detach_preserves_following_fault(self):
        self.qualify(True)

    def qualify(self, detach_after_result):
        saved=Path(tempfile.mkdtemp(prefix='cfprefs-path-',dir=os.environ.get(
            'XSIM_OBSERVER_FIXTURE_EVIDENCE',ROOT/'.cache/large'))).resolve()
        source=ROOT/'tests/cfprefsd_path_fixture.c'
        observer=ROOT/'tools/cfprefsd_path_observer.py'
        binary=saved/'fixture'; ready=saved/'ready'; go=saved/'go'
        parent=saved/'preferences';parent.mkdir()
        build=['gcc','-static','-g','-O0','-fno-omit-frame-pointer','-no-pie','-o',str(binary),str(source)]
        compiled=subprocess.run(build,capture_output=True,text=True,timeout=20)
        (saved/'compile.json').write_text(json.dumps(dict(command=build,exit_code=compiled.returncode,
            stdout=compiled.stdout,stderr=compiled.stderr),indent=2)+'\n')
        self.assertEqual(compiled.returncode,0,compiled.stderr)
        symbols={p[2]:int(p[0],16) for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines()
                 if len(p:=l.split())==3}
        prefix=observer_prefix()
        run_command=prefix+[str(binary),str(ready),str(go),str(parent)]
        with (saved/'fixture.stdout').open('w') as out, (saved/'fixture.stderr').open('w') as err:
            process=subprocess.Popen(run_command,stdout=out,stderr=err)
        observed=None
        try:
            deadline=time.monotonic()+8
            while not ready.exists() and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue(ready.exists())
            pid=int(ready.read_text())
            inspect="from pathlib import Path; p=Path('/proc/%d');s=(p/'stat').read_text();print(s[s.rindex(')')+2:].split()[19])"%pid
            start=subprocess.check_output(prefix+['python3','-c',inspect],text=True,timeout=5).strip()
            names=('path_ready','directory_return','file_return','darwin_error','accept_result','fcntl_return')
            config=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                aliases=[str(binary)],text_vm=0x400000,fat_offset=0,starttime=start,
                path_suffix='/com.apple.migration.plist',sites={n:symbols[n] for n in names},
                detach_after_result=detach_after_result)
            command=observer_prefix(environment={'XSIM_CFPREFS_CONFIG': json.dumps(config)})+[
                'gdb','-q','-nx','-batch','-p',str(pid),'-ex','shell touch '+str(go),
                '-x',observer_path('tools/cfprefsd_path_observer.py')]
            tick=time.monotonic();observed=subprocess.run(command,capture_output=True,text=True,timeout=22)
            (saved/'gdb.stdout').write_text(observed.stdout);(saved/'gdb.stderr').write_text(observed.stderr)
            record=dict(command=command,exit_code=observed.returncode,elapsed_seconds=time.monotonic()-tick,
                observer_sha256=hashlib.sha256(observer.read_bytes()).hexdigest(),
                fixture_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                mapped_image_helper_sha256=hashlib.sha256((ROOT/'tools/observer_mapped_image.py').read_bytes()).hexdigest(),
                config=config)
            (saved/'command.json').write_text(json.dumps(record,indent=2)+'\n')
            self.assertEqual(observed.returncode,0,observed.stdout+observed.stderr)
            result=json.loads(next(l.removeprefix('XSIM_CFPREFS_RESULT ') for l in observed.stdout.splitlines()
                if l.startswith('XSIM_CFPREFS_RESULT ')))
            self.assertEqual(result['outcome'],'request-observed' if detach_after_result else 'fault-observed',result)
            self.assertEqual([r['signal'] for r in result['signals']],
                             ['SIGTRAP'] if detach_after_result else ['SIGTRAP','SIGSEGV'])
            events={r['name']:r for r in result['events']}
            self.assertEqual(events['path_ready']['path'],str(parent/'com.apple.migration.plist'))
            self.assertGreaterEqual(events['directory_return']['result'],0)
            self.assertEqual(events['file_return']['result'],-1)
            self.assertEqual(events['darwin_error']['errno'],2)
            self.assertEqual(events['accept_result']['actual_path_pointer'],0)
            self.assertTrue(events['accept_result']['same_source'])
            calls=[r for r in result['syscalls'] if r['entry'].get('path')=='com.apple.migration.plist']
            self.assertEqual(len(calls),1,result['syscalls'])
            self.assertEqual((calls[0]['result'],calls[0]['linux_errno']),(-2,2))
            self.assertEqual(calls[0]['entry']['dirfd_target'],str(parent))
            process.wait(timeout=5)
            self.assertEqual(process.returncode,signal_status(signal.SIGSEGV))
            self.assertIn('handled=2 actual=(nil)',(saved/'fixture.stdout').read_text())
            (saved/'qualification.json').write_text(json.dumps(dict(passed=True,**record,
                fixture_exit_code=process.returncode,signals_preserved=True),indent=2)+'\n')
            print('CFPREFS_QUALIFICATION '+str(saved),flush=True)
        finally:
            if process.poll() is None:
                # Fixture only; never select or signal any runtime process.
                if ready.exists():
                    subprocess.run(prefix+['kill','-KILL',ready.read_text().strip()],capture_output=True,timeout=5)
                process.wait(timeout=5)
            (saved/'fixture-exit.json').write_text(json.dumps(dict(command=run_command,exit_code=process.returncode))+'\n')


if __name__=='__main__':
    unittest.main()
