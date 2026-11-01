import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from run_display_ls_client import caller_environment, no_rendezvous_plan, Plan
class Scope(unittest.TestCase):
 def test_only_caller_flag_changes(self):
  source={'XSIM_RUNTIME_HOST_INIT':'1','HOME':'actual','DYLD_INSERT_LIBRARIES':'frozen'}
  result=caller_environment(source)
  self.assertEqual(source['XSIM_RUNTIME_HOST_INIT'],'1')
  self.assertEqual({k for k in source if source[k]!=result[k]}, {'XSIM_RUNTIME_HOST_INIT'})
  self.assertEqual([x for x in result.items() if x[0]=='XSIM_RUNTIME_HOST_INIT'], [('XSIM_RUNTIME_HOST_INIT','0')])
 def test_finite_contract(self):
  p=no_rendezvous_plan('/mnt/DATA/xsim-linux-cache/display-l10-prefix','/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/parent.plist')
  self.assertIsNone(p['register']);self.assertIsNone(p['unregister']);self.assertEqual(len(p['jobs']),6)

class ExecutedEnvironment(unittest.TestCase):
 def test_request_does_not_establish_executed_flag(self):
  from run_display_ls_client import compare_executed_environment
  request={'command':['helper','--','XSIM_RUNTIME_HOST_INIT=0','HOME=actual']}
  process=dict(pid=5,birth='123',unix=1,environment_hex='00',environment=['XSIM_RUNTIME_HOST_INIT=1','HOME=actual'])
  result=compare_executed_environment(request,process)
  self.assertFalse(result['requested_environment_reached_exec'])
  self.assertEqual(result['differences'],{'XSIM_RUNTIME_HOST_INIT':dict(requested='0',executed=['1'])})
  process['environment']=['XSIM_RUNTIME_HOST_INIT=0','HOME=actual']
  self.assertTrue(compare_executed_environment(request,process)['requested_environment_reached_exec'])
 def test_duplicate_or_missing_values_do_not_pass(self):
  from run_display_ls_client import compare_executed_environment
  for env in ([],['X=0','X=1']):
   self.assertFalse(compare_executed_environment({'command':['--','X=0']},dict(pid=1,birth='2',unix=1,environment_hex='',environment=env))['requested_environment_reached_exec'])

 def test_proc_receipt_preserves_exact_bytes(self):
  import os
  from run_display_ls_client import executed_environment
  result=executed_environment(os.getpid())
  self.assertEqual(bytes.fromhex(result['environment_hex']),Path('/proc/self/environ').read_bytes())

class FiniteStaging(unittest.TestCase):
 def test_two_file_delta_and_exact_restoration(self):
  import tempfile,plistlib,json,hashlib,os
  from run_display_ls_client import finite_child_candidate,JOBS
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache/large/display-child-selector-live-20261028-r1') as tmp:
   root=Path(tmp);c=root/'configuration';c.mkdir();(c/'jobs').mkdir();out=root/'out';out.mkdir()
   for name in JOBS:(c/'jobs'/(name+'.plist')).write_bytes(plistlib.dumps({'EnvironmentVariables':{'XSIM_RUNTIME_HOST_INIT':'1'}}))
   (c/'environment.json').write_text(json.dumps({'XSIM_RUNTIME_HOST_INIT':'1'}))
   (c/'launchd_bootstrap.plist').write_bytes(plistlib.dumps({'Bootstrap':{'Child':{'XSIM_RUNTIME_HOST_INIT':'1','KEEP':'yes'}}},sort_keys=False))
   hashes={str(p.relative_to(c)):hashlib.sha256(p.read_bytes()).hexdigest() for p in c.rglob('*') if p.is_file()}
   (c/'manifest.json').write_text(json.dumps({'generated_files':hashes}))
   before={str(p.relative_to(c)):(p.read_bytes(),p.stat().st_mode,p.stat().st_uid,p.stat().st_gid) for p in c.rglob('*') if p.is_file()}
   finite_child_candidate(c,out)
   self.assertNotIn('XSIM_RUNTIME_HOST_INIT',plistlib.loads((c/'launchd_bootstrap.plist').read_bytes())['Bootstrap']['Child'])
   self.assertEqual({n for n,v in before.items() if (c/n).read_bytes()!=v[0]}, {'launchd_bootstrap.plist','manifest.json'})
   finite_child_candidate(c,out,restore=True)
   self.assertEqual(before,{n:((c/n).read_bytes(),(c/n).stat().st_mode,(c/n).stat().st_uid,(c/n).stat().st_gid) for n in before})

class ExecutedAuthentication(unittest.TestCase):
 def test_same_lifetime_exec_requires_new_authentication(self):
  from run_display_ls_client import authentication_needed
  prior={'10-20':{'argv_hex':'proxy'}}
  self.assertFalse(authentication_needed(prior,'10-20','proxy'))
  self.assertTrue(authentication_needed(prior,'10-20','notifyd'))
  self.assertTrue(authentication_needed(prior,'10-21','proxy'))


class StartupTiming(unittest.TestCase):
 def test_boundary_is_authenticated_exec_and_does_not_slide(self):
  from run_display_ls_client import StartupFollowup
  f=StartupFollowup(120)
  self.assertFalse(f.expired([],500))
  row=dict(pid=42,birth='fresh',observed_monotonic=510,observed_unix=1000)
  self.assertFalse(f.expired([row],510))
  self.assertFalse(f.expired([row],629.999))
  self.assertTrue(f.expired([dict(row,observed_monotonic=620)],630))
  self.assertEqual(f.boundary['observed_monotonic'],510)
  self.assertFalse(f.boundary['result_measured'])

class ManagerObservationBound(unittest.TestCase):
 def test_finite_ceiling_preserves_helper_deadlines(self):
  from run_display_owned_server import Command
  load=Command('load',('true',),20);unload=Command('unload',('true',),25)
  p=Plan((),load,unload,bound_seconds=1800)
  self.assertEqual((p.load.timeout,p.unload.timeout),(20,25))
  for bound in (0,1801):
   with self.assertRaises(ValueError):Plan((),load,unload,bound_seconds=bound)

class UIAfterSeeding(unittest.TestCase):
 def test_existing_ui_stager_preserves_original_job_policy_and_seeded_data(self):
  import tempfile,json,plistlib,hashlib
  from run_display_ls_client import prepare_ui_after_seeding
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
   d=Path(tmp);rt=d/'runtime';c=d/'configuration';o=d/'output';seed=d/'seed'
   for p in (rt/'sbin',rt/'System/Library/LaunchDaemons',c,o,seed):p.mkdir(parents=True,exist_ok=True)
   (seed/'sentinel').write_text('seeded')
   for n in ['launchd_sim','launchd_sim_trampoline']:(rt/'sbin'/n).write_bytes(b'original fixture')
   original={}
   for label in ('com.apple.runningboardd','com.apple.backboardd','com.apple.SpringBoard'):
    job=dict(Label=label,ProgramArguments=['/original/'+label],MachServices={label:True},UserName='mobile',POSIXSpawnType='Interactive',KeepAlive=True)
    p=rt/'System/Library/LaunchDaemons'/(label+'.plist');p.write_bytes(plistlib.dumps(job));original[label]=(job,hashlib.sha256(p.read_bytes()).hexdigest())
   profile=d/'profile.plist';profile.write_bytes(plistlib.dumps(dict(mainScreenWidth=100,mainScreenHeight=200,mainScreenScale=2,modelIdentifier='fixture')))
   (c/'manifest.json').write_text(json.dumps(dict(data_root=str(seed),darwin_runtime_root='/fixture-runtime',prefix='/mnt/DATA/xsim-linux-cache/display-fixture-prefix',device_udid='43b7326b-fa62-45de-8bdf-7836e1d245ca')))
   (c/'environment.json').write_text(json.dumps(dict(SIMULATOR_CAPABILITIES=str(d/'capabilities.plist'),SIMULATOR_HOST_HOME='/home/fixture',SIMULATOR_FRAMEBUFFER_FRAMEWORK='/fixture/SFB',SIMULATOR_HID_SYSTEM_MANAGER='/fixture/HID',XSIM_RUNTIME_HOST_INIT='1')))
   result=prepare_ui_after_seeding(c,o,rt)
   for label,(before,sha) in original.items():
    job=plistlib.loads((result/'jobs'/(label+'.plist')).read_bytes())
    for k in ('MachServices','UserName','POSIXSpawnType','KeepAlive'):self.assertEqual(job[k],before[k])
    self.assertTrue(job['RootedSimulatorPath']);self.assertEqual(job['ProgramArguments'][0],'/fixture-runtime'+before['ProgramArguments'][0])
    self.assertEqual(hashlib.sha256((rt/'System/Library/LaunchDaemons'/(label+'.plist')).read_bytes()).hexdigest(),sha)
   self.assertEqual((o/'ui-device/data').resolve(),seed);self.assertEqual((seed/'sentinel').read_text(),'seeded')
   with self.assertRaises(FileExistsError):prepare_ui_after_seeding(c,o,rt)

 def test_completion_requires_successful_original_consumer_and_live_identity(self):
  import tempfile,json
  from unittest.mock import patch
  from run_display_ls_client import completed_seeding
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
   d=Path(tmp);p=d/'lsd-observer/one';p.mkdir(parents=True)
   self.assertIsNone(completed_seeding(d))
   rows=[dict(kind='seeding_write_selector',selector='setSeedingComplete:',complete=1,receiver=42),dict(kind='enumerate_consumer',boolean=1,builder=42),dict(kind='seeding_worker_return')]
   (p/'gdb.stdout').write_text(''.join('XSIM_REGISTRATION_EVENT '+json.dumps(r)+'\n' for r in rows))
   (p/'authentication.json').write_text(json.dumps(dict(pid=7,birth='8',main_sha256='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1')))
   with patch('run_display_ls_client.identity',return_value=dict(birth='8')):self.assertIsNotNone(completed_seeding(d))
   with patch('run_display_ls_client.identity',return_value=dict(birth='9')):
    with self.assertRaisesRegex(ValueError,'identity'):completed_seeding(d)
   rows[0]['complete']=0;(p/'gdb.stdout').write_text(''.join('XSIM_REGISTRATION_EVENT '+json.dumps(r)+'\n' for r in rows))
   with self.assertRaisesRegex(ValueError,'completion'):completed_seeding(d)

 def test_import_keeps_real_helper_and_original_launchctl(self):
  import tempfile,json
  from run_display_ls_client import ui_import_request
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
   d=Path(tmp);(d/'environment.json').write_text(json.dumps(dict(SIMULATOR_ROOT='/runtime',HOME='/seeded')))
   original=('env','DPREFIX=/owned','darling','shell','/frozen-helper','/client','old','--','A=B')
   result=ui_import_request(original,'/client',d)
   self.assertEqual(result[:5],original[:5]);self.assertEqual(result[5:8],('/runtime/bin/launchctl','bootstrap','system'))
   self.assertIn('HOME=/seeded',result);self.assertNotIn('old',result)

class PersistedUIPrerequisite(unittest.TestCase):
 def test_prior_seed_and_current_positive_load_are_distinct_and_refuse_changes(self):
  import tempfile,json
  from unittest.mock import patch
  from run_display_ls_client import persisted_seeding_prerequisite
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
   root=Path(tmp);prior=root/'prior';out=root/'out';prior.mkdir();out.mkdir();d=out/'lsd-observer/one';d.mkdir(parents=True)
   proof=dict(consumer=dict(boolean=1,builder=42),write=dict(complete=1,selector='setSeedingComplete:',receiver=42))
   (prior/'ui-seeding-prerequisite.json').write_text(json.dumps(proof))
   for p in [prior,out]:
    (p/'ui-staging.json').write_text(json.dumps(dict(seeded_data=str(root/'same-data'))))
    (p/'candidate-live.stdout').write_text(json.dumps(dict(report_sha256='202ba9754324eb33ec12ad76b59a994734e4a03e500c5e856c48ff92f5cd9806')))
   event=dict(kind='persistent_result',value=99,error=0)
   (d/'gdb.stdout').write_text('XSIM_REGISTRATION_EVENT '+json.dumps(event)+'\n')
   (d/'authentication.json').write_text(json.dumps(dict(pid=7,birth='8',main_sha256='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1')))
   with patch('run_display_ls_client.identity',return_value=dict(birth='8')):
    result=persisted_seeding_prerequisite(out,prior);self.assertFalse(result['fresh_seeding_event']);self.assertFalse(result['persisted_flag_measured']);self.assertEqual(result['current_load']['value'],99)
    (out/'ui-import-request.json').touch()
    with self.assertRaisesRegex(ValueError,'already requested'):persisted_seeding_prerequisite(out,prior)
    (out/'ui-import-request.json').unlink();event['value']=0;(d/'gdb.stdout').write_text('XSIM_REGISTRATION_EVENT '+json.dumps(event)+'\n')
    with self.assertRaisesRegex(ValueError,'unsuccessful'):persisted_seeding_prerequisite(out,prior)
 def test_import_uses_supervised_existing_helper_and_finishes_tree(self):
  import tempfile,json
  from unittest.mock import patch,Mock
  from run_display_ls_client import import_persisted_ui
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
   out=Path(tmp);(out/'mainlog-request.json').write_text(json.dumps(dict(command=['old'])))
   tree=Mock();tree.run.return_value=dict(successful=True,primary_exit=0)
   with patch('run_display_ls_client.persisted_seeding_prerequisite',return_value=dict(fresh_seeding_event=False)),patch('run_display_ls_client.ui_import_request',return_value=('env','DPREFIX=/owned','darling','shell','/original-launchctl')),patch('run_display_ls_client.enable_subreaper'),patch('run_display_ls_client.OwnedTree',return_value=tree):
    self.assertTrue(import_persisted_ui(out)['successful']);tree.finish.assert_called_once();self.assertEqual(tree.run.call_args.args[0].timeout,140)

class AutomaticUIPrerequisite(unittest.TestCase):
 def test_fresh_persisted_and_unobserved_routes(self):
  import tempfile,json
  from unittest.mock import patch
  from run_display_ls_client import startup_ui_prerequisite
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
   out=Path(tmp);d=out/'lsd-observer/one';d.mkdir(parents=True)
   with patch('run_display_ls_client.completed_seeding',return_value=dict(fresh=True)),patch('run_display_ls_client.persisted_seeding_prerequisite') as persisted:
    self.assertEqual(startup_ui_prerequisite(out),('ui-seeding-prerequisite.json',dict(fresh=True)));persisted.assert_not_called()
   with patch('run_display_ls_client.completed_seeding',return_value=None),patch('run_display_ls_client.persisted_seeding_prerequisite',return_value=dict(fresh_seeding_event=False)) as persisted:
    self.assertIsNone(startup_ui_prerequisite(out));persisted.assert_not_called()
    (d/'gdb.stdout').write_text('XSIM_REGISTRATION_EVENT '+json.dumps(dict(kind='persistent_result',value=0,error=0))+'\n')
    self.assertIsNone(startup_ui_prerequisite(out));persisted.assert_not_called()
    (d/'gdb.stdout').write_text('XSIM_REGISTRATION_EVENT '+json.dumps(dict(kind='persistent_result',value=42,error=0))+'\n')
    self.assertEqual(startup_ui_prerequisite(out),('ui-persisted-prerequisite.json',dict(fresh_seeding_event=False)));persisted.assert_called_once()

class PowerConnectionQualification(unittest.TestCase):
 def test_fresh_hello_inhibitor_and_disconnect(self):
  from run_display_ls_client import power_connection_events
  rows=[dict(time=10,event='inhibitor-take',result=0),dict(time=11,event='server-connected',hello_status=0)]
  self.assertEqual(power_connection_events(rows,9)['connected'],rows[1])
  for rejected in ([],rows[:1],[dict(rows[1],hello_status=5)],rows+[dict(time=12,event='server-disconnected')]):
   with self.assertRaises(RuntimeError):power_connection_events(rejected,9)
  with self.assertRaises(RuntimeError):power_connection_events(rows,12)
