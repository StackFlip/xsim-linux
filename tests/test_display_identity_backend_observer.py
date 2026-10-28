"""Qualify the backend renderer and attach controller with two live threads."""
import contextlib,hashlib,json,subprocess,tempfile,time,unittest,sys
from pathlib import Path
from tools import observe_display_identity_backend as observer
from tests.test_lsd_registration_observer import SOURCE
from tools.run_display_owned_server import identity

class BackendTests(unittest.TestCase):
    def test_installed_sites_and_no_calls(self):
        c=observer.config();self.assertEqual(len(c['initial']),4)
        text=observer.render(c);self.assertIn('BP_HARDWARE_BREAKPOINT',text)
        self.assertNotIn('gdb.execute("call ',text)
        self.assertEqual(c['stages']['identity_reject']['vm'],0xcdeea)
        self.assertEqual(c['stages']['validator_spawn']['static_add'],['validator_spawn_return'])
        self.assertEqual(c['stages']['validator_spawn_return']['static_add'],['validator_wait_done'])

    def test_multithread_signals_trap_fault_wait_and_detach(self):
        with contextlib.nullcontext(tempfile.mkdtemp(prefix='display-identity-backend-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures')) as tmp:
            print('qualification fixture: '+tmp,file=sys.stderr)
            d=Path(tmp)
            source=SOURCE.replace('#include <signal.h>','#include <signal.h>\n#include <pthread.h>\nstatic void* worker(void*x){while(1)usleep(1000);return 0;}')
            source=source.replace('alarm(20);','pthread_t t;pthread_create(&t,0,worker,0);alarm(20);')
            (d/'fixture.c').write_text(source)
            subprocess.run(['cc','-static','-pthread','-g','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
            c=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['path'],stages=dict(path=dict(vm=symbols['fixture_path'],once=False,capture=dict(path='string(rdx)'))),release_path=str(d/'go'))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertGreaterEqual(len(list(Path('/proc',str(child.pid),'task').iterdir())),2)
                code='import json,sys;sys.path.insert(0,sys.argv[5]);from tools.observe_display_container_error import attach;attach(int(sys.argv[1]),sys.argv[2],10,sys.argv[3],config_override=json.loads(sys.argv[4]))'
                run=subprocess.run([sys.executable,'-c',code,str(child.pid),str(d),identity(child.pid)['birth'],json.dumps(c),str(Path(observer.__file__).parent)],capture_output=True,text=True,timeout=25)
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                stdout,stderr=child.communicate(timeout=5)
                (d/'fixture.stdout').write_bytes(stdout);(d/'fixture.stderr').write_bytes(stderr)
                self.assertEqual(child.returncode,-11);self.assertIn(b'handled=2',stdout)
                row=json.loads((d/'command.json').read_text());self.assertTrue(row['echild'])
                result=[json.loads(l.split(' ',1)[1]) for l in (d/'gdb.stdout').read_text().splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')][0]
                self.assertIsNone(result['error']);self.assertEqual(len(result['traps']),1)
                self.assertIn('detach',result);self.assertEqual(result['outcome'],'fault')
                self.assertTrue((d/'ready.json').exists())
            finally:
                if child.poll() is None:child.kill()
                child.communicate()
