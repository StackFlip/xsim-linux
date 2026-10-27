"""Qualify the retained receiver observer on ordinary signals, trap and fault."""
from pathlib import Path
import hashlib,importlib.util,json,os,shutil,signal,subprocess,tempfile,time,unittest
E=Path('/mnt/DATA/xsim-linux-cache/bootstrap-spawn-receiver-20261027-r56')
W=E/'sources'

class SpawnReceiverObserverTests(unittest.TestCase):
    def test_receiver_phases_join_and_detach_through_real_signals_and_fault(self):
        spec=importlib.util.spec_from_file_location('r56_receiver',W/'receiver_observer.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        base=E/'fixtures';base.mkdir(exist_ok=True)
        for mode in range(3):
            with self.subTest(mode=mode):
                d=Path(tempfile.mkdtemp(prefix='receiver-',dir=base));binary=d/'fixture'
                built=subprocess.run(['cc','-static','-g','-O0','-o',str(binary),str(E/'receiver_fixture.c')],capture_output=True,text=True)
                (d/'build.stderr').write_text(built.stderr);self.assertEqual(built.returncode,0,built.stderr)
                symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(l.split())==3}
                config=module.configuration(binary,hashlib.sha256(binary.read_bytes()).hexdigest(),dict(mapping_vm=0x400000,mapping_offset=0,slice_offset=0))
                for name,stage in config['stages'].items():
                    if stage['vm']:stage['vm']=symbols[name]
                config['stages']['reply_ready']['finish']=False
                config['release_path']=str(d/'go');script=d/'observer.gdb';script.write_text(module.render(config,source_root='/home/sal/dev/xsim-linux'))
                child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(mode)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                try:
                    end=time.monotonic()+3
                    while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                    self.assertTrue((d/'ready').exists())
                    command=[shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(script)]
                    start=time.time();r=subprocess.run(command,capture_output=True,text=True,timeout=15)
                    (d/'gdb.stdout').write_text(r.stdout);(d/'gdb.stderr').write_text(r.stderr)
                    (d/'command.json').write_text(json.dumps(dict(command=command,exit_code=r.returncode,started_unix=start,finished_unix=time.time())))
                    self.assertEqual(r.returncode,0,r.stderr)
                    rows=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
                    self.assertEqual(len(rows),1,r.stdout+r.stderr);record=rows[0]
                    self.assertIsNone(record['error'],r.stdout+r.stderr);self.assertEqual(record['outcome'],'fault')
                    self.assertEqual(len(record['traps']),1);self.assertIn('detached',record['detach'].lower())
                    self.assertTrue(all(n<=4 for n in record['hardware_site_counts']))
                    events={e['kind']:e for e in record['events']};self.assertEqual(events['wire_entry']['request_id'],704)
                    self.assertEqual(events['callback_call']['audit_pid'],58);self.assertEqual(events['getuid_return']['receiver_getuid'],501)
                    self.assertEqual(events['capability_return']['result'],0);self.assertEqual(events['reply_ready']['retcode'],0xc001)
                    self.assertEqual(events['policy_return']['result'],1 if mode==0 else 0)
                    if mode:self.assertEqual(events['import_result']['out_error'],1)
                    if mode==2:self.assertEqual(events['dispatch_result']['result'],1)
                    self.assertEqual(events['reply_ready']['reply_pointer'],events['wire_entry']['reply_pointer'])
                    self.assertEqual(events['fault_delivery']['signal'],'SIGSEGV')
                    out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
                    (d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
                    (d/'terminal.json').write_text(json.dumps(dict(returncode=child.returncode)))
                finally:
                    if child.poll() is None:child.kill()
                    child.communicate()
