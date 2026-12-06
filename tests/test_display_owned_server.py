import sys,tempfile,unittest,signal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from run_display_owned_server import OwnedTree,Command
class Ownership(unittest.TestCase):
 def test_natural_fault_and_cleanup_are_distinct(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache/large/display-child-selector-live-20261028-r1') as d:
   tree=OwnedTree(Path(d)/'owner')
   r=tree.run(Command('fault',(sys.executable,'-c','import os,signal; signal.signal(signal.SIGRTMIN+1,lambda *a:None); signal.signal(signal.SIGTRAP,lambda *a:None); os.kill(os.getpid(),signal.SIGRTMIN+1); os.kill(os.getpid(),signal.SIGTRAP); os.kill(os.getpid(),signal.SIGSEGV)'),3))
   self.assertEqual(r['primary_exit'],-signal.SIGSEGV);self.assertTrue(r['echild']);self.assertEqual(r['raw_waits'][0]['cleanup_signals'],[])

 def test_timeout_cleanup_is_recorded(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache/large/display-child-selector-live-20261028-r1') as d:
   tree=OwnedTree(Path(d)/'owner')
   r=tree.run(Command('timeout',(sys.executable,'-c','import time;time.sleep(30)'),.1))
   self.assertFalse(r['successful']);self.assertEqual(r['reason'],'timeout');self.assertTrue(r['echild'])
   self.assertTrue(r['raw_waits'][0]['cleanup_signals'])
 def test_failed_exec_is_consumed(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache/large/display-child-selector-live-20261028-r1') as d:
   tree=OwnedTree(Path(d)/'owner')
   r=tree.run(Command('missing',('/definitely-absent-xsim-display-command',),2))
   self.assertEqual(r['primary_exit'],127);self.assertTrue(r['echild']);self.assertEqual(r['raw_waits'][0]['cleanup_signals'],[])

 def test_failed_environment_capture_refuses_before_controller(self):
  from unittest.mock import patch
  import run_display_owned_server as module
  with patch.object(module.subprocess,'Popen') as launch:
   with self.assertRaisesRegex(RuntimeError,'three attempts exhausted'):
    module.host_measure(observe=True,environment=True)
   launch.assert_not_called()

 def test_sequential_helpers_keep_one_owner_and_natural_waits(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache/large/display-child-selector-live-20261028-r1') as d:
   tree=OwnedTree(Path(d)/'owner');owner=tree.owner
   first=tree.run(Command('witness',(sys.executable,'-c','raise SystemExit(0)'),2))
   second=tree.run(Command('client',(sys.executable,'-c','raise SystemExit(78)'),2))
   self.assertEqual(tree.owner,owner);self.assertEqual(first['primary_exit'],0);self.assertEqual(second['primary_exit'],78)
   self.assertTrue(tree.finish()['echild']);self.assertTrue(all(not w['cleanup_signals'] for w in tree.waits))

 def test_failed_passive_watcher_refuses_before_load(self):
  from unittest.mock import Mock
  from run_display_owned_server import wait_passive_ready
  process=Mock();process.poll.return_value=1
  with self.assertRaisesRegex(RuntimeError,'exited before load'):
   wait_passive_ready(process,Path('/does-not-exist'))

 def test_validation_directory_created_with_namespace_receipt(self):
  import json
  from run_display_owned_server import prepare_validation_directory
  with tempfile.TemporaryDirectory() as d:
   row=prepare_validation_directory(d)
   self.assertTrue((Path(d)/'validation').is_dir())
   self.assertEqual(row['mode'],0o700)
   self.assertEqual(json.loads((Path(d)/'validation-directory.json').read_text()),row)
   with self.assertRaises(FileExistsError):prepare_validation_directory(d)

 def test_backend_readiness_failure_still_stops_and_waits_observer(self):
  import json
  from unittest.mock import Mock,patch
  import run_display_owned_server as module
  with tempfile.TemporaryDirectory() as d:
   out=Path(d);(out/'candidate-identity.json').write_text(json.dumps(dict(pid=123,starttime='456')))
   process=Mock();process.wait.return_value=0
   with patch.object(module,'OUTPUT',out),patch.dict(module.os.environ,{'XSIM_DISPLAY_IDENTITY_BACKEND':'1','XSIM_DISPLAY_DIRECTORY_ERROR':'1','XSIM_DISPLAY_GETATTRLIST_BACKEND':'1'}),patch.object(module.subprocess,'Popen',return_value=process) as launch,patch.object(module.subprocess,'run'),patch.object(module,'record') as record,patch.object(module,'wait_passive_ready',side_effect=RuntimeError('readiness failed')):
    with self.assertRaisesRegex(RuntimeError,'readiness failed'):module.host_measure()
    self.assertIn('XSIM_DISPLAY_DIRECTORY_ERROR=1',launch.call_args.args[0])
    self.assertIn('XSIM_DISPLAY_GETATTRLIST_BACKEND=1',launch.call_args.args[0])
    process.wait.assert_called_once_with(timeout=120)
    record.assert_not_called()
    self.assertEqual(json.loads((out/'observer-cleanup.json').read_text())['errors'],[])

 def test_backend_log_capture_is_bounded_and_failure_preserving(self):
  import json
  from run_display_owned_server import capture_backend_log
  with tempfile.TemporaryDirectory() as d:
   d=Path(d);log=d/'dserver.log';log.write_bytes(b'x'*100)
   retained,truncated=capture_backend_log(log,d,10,cap_bytes=30,block=8)
   self.assertEqual((retained,truncated),(30,True))
   self.assertEqual((d/'backend-raw.log').read_bytes(),b'x'*30)
   index=json.loads((d/'backend-index.json').read_text())
   self.assertEqual((index['offset'],index['end'],index['retained_bytes'],index['truncated'],index['cap_bytes']),(10,100,30,True,30))
   retained,truncated=capture_backend_log(log,d/'full',0,cap_bytes=256,block=8)
   self.assertEqual((retained,truncated),(100,False))
   self.assertEqual(json.loads((d/'full'/'backend-index.json').read_text())['truncated'],False)

 def test_one_failed_rollback_does_not_skip_child_or_server_restoration(self):
  from unittest.mock import patch
  import run_display_owned_server as module
  calls=[]
  def record(name,*args):
   calls.append(name)
   if name=='unstage-memory':raise RuntimeError('rollback failed')
  with patch.object(module,'environment_prepare'),patch.object(module,'host_measure'),patch.object(module,'record',side_effect=record),patch.object(module,'host_restore') as restore:
   with self.assertRaisesRegex(RuntimeError,'rollback failed'):module.host_container_round()
  self.assertEqual(calls[-5:],['unstage-containermanagerd.system','unstage-lsd','unstage-notifyd','unstage-memory','unstage-child'])
  restore.assert_called_once()

 def test_original_launch_preflight_failure_prevents_spawn(self):
  from unittest.mock import patch
  from run_display_owned_server import OwnedTree, Command
  with tempfile.TemporaryDirectory() as d:
   tree=OwnedTree(Path(d)/'owned')
   with patch('run_display_owned_server.subprocess.run',side_effect=RuntimeError('floor refused')), patch('run_display_owned_server.subprocess.Popen') as launch:
    with self.assertRaisesRegex(RuntimeError,'floor refused'):tree.spawn(Command('original',('darling','shell','/original')))
    launch.assert_not_called()
   self.assertTrue(tree.finish()['echild'])

 def test_failed_start_recovery_rejects_spawned_children(self):
  import json
  from unittest.mock import patch
  import run_display_owned_server as module
  with tempfile.TemporaryDirectory() as d:
   out=Path(d);(out/'candidate/ownership').mkdir(parents=True)
   (out/'candidate/ownership/ownership.json').write_text(json.dumps(dict(known=[123],waits=[])))
   with patch.object(module,'OUTPUT',out), patch.object(module,'host_restore') as restore:
    with self.assertRaises(AssertionError):module.recover_failed_start()
    restore.assert_not_called()

 def test_save_skips_rewrite_when_unchanged(self):
  import os
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as d:
   tree=OwnedTree(Path(d)/'owned')
   ownership_path=tree.output/'ownership.json'
   first_stat=os.stat(ownership_path)
   with patch.object(Path,'replace',side_effect=AssertionError('unexpected rewrite')) as replace_mock:
    tree.save()
    replace_mock.assert_not_called()
   self.assertEqual(os.stat(ownership_path).st_ino,first_stat.st_ino)
   tree.echild=True
   tree.save()
   self.assertNotEqual(os.stat(ownership_path).st_ino,first_stat.st_ino)
   self.assertTrue(tree.finish()['echild'])

 def test_drain_idle_scan_interval_detects_new_descendant(self):
  import time
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as d:
   tree=OwnedTree(Path(d)/'owned',idle_scan_interval=10.0)
   now=100.0
   with patch('run_display_owned_server.time.monotonic',side_effect=lambda: now):
    with patch.object(tree,'descendants',wraps=tree.descendants) as desc_mock:
     self.assertTrue(tree.drain())
     self.assertEqual(desc_mock.call_count,1)
     self.assertTrue(tree.drain())
     self.assertEqual(desc_mock.call_count,1)
     now=110.5
     self.assertTrue(tree.drain())
     self.assertEqual(desc_mock.call_count,2)

 def test_drain_idle_scan_interval_scans_before_waitpid(self):
  import time
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as d:
   tree=OwnedTree(Path(d)/'owned',idle_scan_interval=60.0)
   pid=tree.spawn(Command('short',(sys.executable,'-c','raise SystemExit(0)'),2))
   for _ in range(200):
    try:
     ev=sys.modules['os'].waitid(sys.modules['os'].P_ALL,0,sys.modules['os'].WEXITED|sys.modules['os'].WNOHANG|sys.modules['os'].WNOWAIT)
    except ChildProcessError:
     ev=None
    if ev is not None and ev.si_pid==pid:
     break
    time.sleep(.01)
   tree._last_scan=time.monotonic()
   with patch.object(tree,'descendants',wraps=tree.descendants) as desc_mock:
    tree.drain()
    self.assertGreaterEqual(desc_mock.call_count,1)
   self.assertTrue(any(w['pid']==pid for w in tree.waits))
   self.assertTrue(tree.finish()['echild'])

 def test_save_skips_json_dumps_when_clean_and_handles_external_mutation(self):
  from unittest.mock import patch
  import run_display_owned_server as module
  with tempfile.TemporaryDirectory() as d:
   tree=OwnedTree(Path(d)/'owned')
   first_report=tree.save()
   with patch.object(module.json,'dumps',side_effect=AssertionError('unexpected json.dumps')) as dumps_mock:
    self.assertEqual(tree.save(),first_report)
    with patch.object(module.os,'waitid',return_value=None):
     self.assertFalse(tree.drain())
     self.assertFalse(tree.drain())
   dumps_mock.assert_not_called()
   tree.echild=True
   saved=tree.save()
   self.assertTrue(saved['echild'])
   self.assertTrue(tree.finish()['echild'])

 def test_raise_nofile_soft_limit_clamps_to_hard_and_preserves_higher_soft(self):
  import resource
  from unittest.mock import patch
  import run_display_owned_server as module
  with patch.object(resource,'getrlimit',return_value=(1024,524288)),patch.object(resource,'setrlimit') as setrlimit_mock:
   self.assertEqual(module._raise_nofile_soft_limit(),(16384,524288))
   setrlimit_mock.assert_called_once_with(resource.RLIMIT_NOFILE,(16384,524288))
  with patch.object(resource,'getrlimit',return_value=(1024,4096)),patch.object(resource,'setrlimit') as setrlimit_mock:
   self.assertEqual(module._raise_nofile_soft_limit(),(4096,4096))
   setrlimit_mock.assert_called_once_with(resource.RLIMIT_NOFILE,(4096,4096))
  with patch.object(resource,'getrlimit',return_value=(32768,524288)),patch.object(resource,'setrlimit') as setrlimit_mock:
   self.assertEqual(module._raise_nofile_soft_limit(),(32768,524288))
   setrlimit_mock.assert_not_called()
  with patch.object(resource,'getrlimit',return_value=(1024,resource.RLIM_INFINITY)),patch.object(resource,'setrlimit') as setrlimit_mock:
   self.assertEqual(module._raise_nofile_soft_limit(),(16384,resource.RLIM_INFINITY))
   setrlimit_mock.assert_called_once_with(resource.RLIMIT_NOFILE,(16384,resource.RLIM_INFINITY))

