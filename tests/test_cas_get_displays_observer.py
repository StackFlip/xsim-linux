"""Rule 10 qualification for the exact display-list capture path."""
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

from observer_fixture import observer_prefix
from test_startup_trap_observer import stop_fixture
from test_cadisplay_service_observer import SOURCE as BASE_SOURCE
from tools.cas_get_displays_observer import render, SITES

ROOT = Path(__file__).resolve().parents[1]
SOURCE = BASE_SOURCE.replace(
    'int exchange(void *p) { fill_reply(p); return wire_error; }',
    '''void server_chain(void *,void *);
int exchange(void *p) {
  uint32_t *v=p;v[1]=36;v[2]=7003;v[3]=9003;
  server_chain(p,reply);
  for(int i=0;i<14;i++)v[i]=reply[i];
  v[2]=0;v[3]=7003;return wire_error;
}''').replace('v[5]=0x9db6;', '''v[5]=40331;
  static const unsigned char data[6]={1,2,3,4,5,6};
  *(uint64_t *)((char *)p+28)=(uintptr_t)data;
  ((unsigned char *)p)[39]=1;v[10]=6;v[13]=6;''').replace(
    'v[9]=0x110000;', '/* OOL flags already set */').replace('0x9d52;', '40231;')


class CASGetDisplaysObserverTests(unittest.TestCase):
    def test_request_handler_ool_reply_signals_and_fault(self):
        prefix = observer_prefix()
        parent = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT/'.cache/large'))
        parent.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(dir=parent, prefix='cas-get-displays-'))
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large', prefix='cas-query-fixture-') as tmp:
            d=Path(tmp).resolve();source=d/'signals.c';binary=d/'signals'
            source.write_text(SOURCE)
            built=subprocess.run(['gcc','-static','-g','-O0','-fno-omit-frame-pointer',
                '-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            symbols={l.split()[2]:int(l.split()[0],16) for l in
                subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(l.split())==3}
            script=d/'observe.gdb'
            digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            render(script,binary,str(binary),digest,{n:symbols[n] for n in SITES},0x400000,0)
            ready,go=d/'ready',d/'go'
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go),'client'],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                command=prefix+['gdb','-q','-nx','-batch','-p',ready.read_text(),
                    '-ex','shell touch '+str(go),'-x',str(script)]
                start=time.monotonic()
                observed=subprocess.run(command,capture_output=True,text=True,timeout=20)
                for p in (source,script):shutil.copyfile(p,saved/p.name)
                (saved/'gdb.stdout').write_text(observed.stdout)
                (saved/'gdb.stderr').write_text(observed.stderr)
                (saved/'command.json').write_text(json.dumps(dict(command=command,
                    exit_code=observed.returncode,elapsed_seconds=time.monotonic()-start,
                    fixture_sha256=digest),indent=2)+'\n')
                self.assertEqual(observed.returncode,0,observed.stdout+observed.stderr)
                result=json.loads(next(l.removeprefix('XSIM_LOGGER_RESULT ') for l in
                    observed.stdout.splitlines() if l.startswith('XSIM_LOGGER_RESULT ')))
                self.assertEqual(result['armed_breakpoint_count'],4)
                self.assertEqual(len(result['trap_observations']),1)
                self.assertEqual([v['name'] for v in result['sites']],list(SITES))
                rows=[v['cadisplay_service'] for v in result['sites']]
                self.assertEqual(rows[0]['request']['header']['size'],0)
                self.assertEqual(rows[0]['request']['observed_send_size'],36)
                self.assertEqual(rows[1]['request']['header']['id'],40231)
                self.assertEqual(rows[1]['request']['header']['local'],9003)
                for row in rows[2:]:
                    self.assertEqual(row['reply']['header']['id'],40331)
                    self.assertEqual(row['reply']['ool_bytes'],'010203040506')
                    self.assertEqual(row['reply']['ool_descriptor']['output_length'],6)
                self.assertEqual(rows[3]['mach_result'],0)
                self.assertEqual(result['signal_delivery_on_detach'],'SIGSEGV')
                out,err=process.communicate(timeout=5)
                (saved/'fixture.stdout').write_text(out);(saved/'fixture.stderr').write_text(err)
                (saved/'fixture-exit.json').write_text(json.dumps(dict(exit_code=process.returncode)))
                self.assertIn('handled=2',out)
                self.assertEqual(process.returncode,128+signal.SIGSEGV if prefix else -signal.SIGSEGV)
            finally:
                stop_fixture(process,ready,binary,prefix);process.communicate()
