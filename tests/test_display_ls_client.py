import shutil,subprocess,tempfile,unittest
from pathlib import Path
class Client(unittest.TestCase):
 def test_control_and_api_clients_compile_for_simulator(self):
  root=Path(__file__).resolve().parents[1]
  with tempfile.TemporaryDirectory(dir=root/'.cache/large/display-child-selector-live-20261028-r1') as d:
   for mode in ([],['-DWITNESS_CONTROL=1']):
    command=['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-DWITNESS_PATH="/Volumes/SystemRoot/witness.log"',*mode,'-c',str(root/'tools/display_ls_client.c'),'-o',str(Path(d)/'client.o')]
    result=subprocess.run(command,capture_output=True)
    self.assertEqual(result.returncode,0,result.stderr.decode())
    self.assertTrue((Path(d)/'client.o').stat().st_size)

class NotifydStaging(unittest.TestCase):
 def test_only_notifyd_selector_changes_and_roundtrips(self):
  import sys,json,plistlib,hashlib
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
  from run_display_ls_client import notifyd_selector_transaction
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-notifyd-checkin-20261028-r1') as tmp:
   d=Path(tmp);c=d/'configuration';(c/'jobs').mkdir(parents=True);out=d/'out';out.mkdir()
   for n in ['notifyd','other']:
    (c/'jobs'/('com.apple.'+n+'.plist')).write_bytes(plistlib.dumps(dict(Label=n,EnvironmentVariables=dict(XSIM_RUNTIME_HOST_INIT='1')),sort_keys=False))
   hashes={str(p.relative_to(c)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (c/'jobs').iterdir()}
   hashes['jobs/com.apple.notifyd.plist']='0'*64
   (c/'manifest.json').write_text(json.dumps(dict(generated_files=hashes)))
   before={str(p.relative_to(c)):p.read_bytes() for p in c.rglob('*') if p.is_file()}
   notifyd_selector_transaction(c,out)
   self.assertEqual(plistlib.loads((c/'jobs/com.apple.notifyd.plist').read_bytes())['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT'],'0')
   self.assertEqual((c/'jobs/com.apple.other.plist').read_bytes(),before['jobs/com.apple.other.plist'])
   notifyd_selector_transaction(c,out,restore=True)
   self.assertEqual({str(p.relative_to(c)):p.read_bytes() for p in c.rglob('*') if p.is_file()},before)

class LsdStaging(unittest.TestCase):
 def test_lsd_only_after_notifyd_and_dependency_order_rollback(self):
  import sys,json,plistlib,hashlib
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
  from run_display_ls_client import notifyd_selector_transaction
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-notifyd-checkin-20261028-r1') as tmp:
   d=Path(tmp);c=d/'configuration';(c/'jobs').mkdir(parents=True);out=d/'out';out.mkdir()
   for n in ['notifyd','lsd','cfprefsd','containermanagerd','containermanagerd_system','other']:
    (c/'jobs'/('com.apple.'+n+'.plist')).write_bytes(plistlib.dumps(dict(Label=n,EnvironmentVariables=dict(XSIM_RUNTIME_HOST_INIT='1')),sort_keys=False))
   hashes={str(p.relative_to(c)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (c/'jobs').iterdir()}
   hashes['jobs/com.apple.notifyd.plist']='0'*64
   (c/'manifest.json').write_text(json.dumps(dict(generated_files=hashes)))
   before={str(p.relative_to(c)):p.read_bytes() for p in c.rglob('*') if p.is_file()}
   notifyd_selector_transaction(c,out)
   notifyd_bytes=(c/'jobs/com.apple.notifyd.plist').read_bytes()
   notifyd_manifest=(c/'manifest.json').read_bytes()
   notifyd_selector_transaction(c,out,service='lsd')
   self.assertEqual((c/'jobs/com.apple.notifyd.plist').read_bytes(),notifyd_bytes)
   self.assertEqual(plistlib.loads((c/'jobs/com.apple.lsd.plist').read_bytes())['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT'],'0')
   notifyd_selector_transaction(c,out,restore=True,service='lsd')
   self.assertEqual((c/'manifest.json').read_bytes(),notifyd_manifest)
   self.assertEqual(plistlib.loads((c/'jobs/com.apple.notifyd.plist').read_bytes())['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT'],'0')
   self.assertEqual((c/'jobs/com.apple.other.plist').read_bytes(),before['jobs/com.apple.other.plist'])
   notifyd_selector_transaction(c,out,restore=True)
   self.assertEqual({str(p.relative_to(c)):p.read_bytes() for p in c.rglob('*') if p.is_file()},before)

class ManagerStaging(unittest.TestCase):
 def test_exact_manager_nested_rollback_bytes_and_metadata(self):
  import sys,json,plistlib,hashlib,os
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
  from run_display_ls_client import notifyd_selector_transaction
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
   c=Path(tmp)/'configuration';(c/'jobs').mkdir(parents=True);out=Path(tmp)/'out';out.mkdir()
   for n in ['notifyd','lsd','cfprefsd.xpc.daemon','cfprefsd.xpc.daemon.system','containermanagerd','containermanagerd.system']:
    job=dict(Label='com.apple.'+n,EnvironmentVariables=dict(XSIM_RUNTIME_HOST_INIT='1'))
    if n=='containermanagerd.system':job.update(ProgramArguments=['/overlay/usr/libexec/containermanagerd_system'],MachServices={'com.apple.containermanagerd.system':True})
    (c/'jobs'/('com.apple.'+n+'.plist')).write_bytes(plistlib.dumps(job,sort_keys=False))
   (c/'environment.json').write_text(json.dumps(dict(XSIM_RUNTIME_HOST_INIT='1')))
   hashes={str(p.relative_to(c)):hashlib.sha256(p.read_bytes()).hexdigest() for p in c.rglob('*') if p.is_file()}
   (c/'manifest.json').write_text(json.dumps(dict(generated_files=hashes)))
   before={str(p.relative_to(c)):p.read_bytes() for p in c.rglob('*') if p.is_file()}
   for n in ('notifyd','lsd'):notifyd_selector_transaction(c,out,service=n)
   nested=(c/'manifest.json').read_bytes()
   def metadata(p):
    st=p.stat();return st.st_uid,st.st_gid,st.st_mode,st.st_atime_ns,st.st_mtime_ns
   meta={n:metadata(c/n) for n in before}
   notifyd_selector_transaction(c,out,service='containermanagerd.system')
   self.assertEqual(plistlib.loads((c/'jobs/com.apple.containermanagerd.system.plist').read_bytes())['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT'],'0')
   for n in ('cfprefsd.xpc.daemon','cfprefsd.xpc.daemon.system','containermanagerd'):
    self.assertEqual((c/('jobs/com.apple.'+n+'.plist')).read_bytes(),before['jobs/com.apple.'+n+'.plist'])
   self.assertEqual((c/'environment.json').read_bytes(),before['environment.json'])
   notifyd_selector_transaction(c,out,restore=True,service='containermanagerd.system')
   self.assertEqual({n:metadata(c/n) for n in before},meta)
   self.assertEqual((c/'manifest.json').read_bytes(),nested)
   for n in ('lsd','notifyd'):notifyd_selector_transaction(c,out,restore=True,service=n)
   self.assertEqual({str(p.relative_to(c)):p.read_bytes() for p in c.rglob('*') if p.is_file()},before)

class MemoryGeneratedData(unittest.TestCase):
 def test_generated_data_preserved_and_partial_cleanup_retries(self):
  import sys,json
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
  from run_display_ls_client import memory_warning_transaction
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);data=root/'data';data.mkdir();out=root/'out';out.mkdir()
   memory_warning_transaction(data,out)
   (data/'var/db/lsd').mkdir(parents=True)
   (data/'var/db/lsd/result').write_bytes(b'original-generated')
   (data/'var/run/memory_warning_simulation').unlink();(data/'var/run').rmdir()
   memory_warning_transaction(data,out,restore=True)
   self.assertFalse((data/'var').exists())
   self.assertEqual((out/'memory-generated-var/db/lsd/result').read_bytes(),b'original-generated')
   row=json.loads((out/'memory-restored.json').read_text());self.assertEqual(len(row['already_absent']),2)

class InstallationAdapterTests(unittest.TestCase):
    def configuration(self, out):
        import json, plistlib, hashlib
        config=out/'config';(config/'jobs').mkdir(parents=True)
        template=plistlib.dumps(dict(Label='com.apple.lsd',EnvironmentVariables=dict(
            XSIM_RUNTIME_HOST_INIT='1',XSIM_AUTHORED_FIXTURE='installation-adapter')),sort_keys=False)
        (config/'jobs/com.apple.lsd.plist').write_bytes(template)
        (config/'manifest.json').write_text(json.dumps(dict(
            darwin_runtime_root='/Volumes/SystemRoot/authored-test-runtime',source_files=[],
            generated_files={'jobs/com.apple.lsd.plist':hashlib.sha256(template).hexdigest()})))
        self.assertFalse((config/'jobs/com.apple.mobile.installd.plist').exists())
        return config

    def test_adapter_preserves_job_semantics_and_restores_configuration(self):
        import shutil, plistlib
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from tools.run_display_ls_client import installation_job_transaction
        rt=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
        if not (rt/'usr/libexec/installd').exists(): self.skipTest('read-only original runtime unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp); config=self.configuration(out)
            before=(config/'manifest.json').read_bytes()
            files_before={str(p.relative_to(config)):p.read_bytes() for p in config.rglob('*') if p.is_file()}
            installation_job_transaction(config,out,rt)
            original=plistlib.loads((rt/'System/Library/LaunchDaemons/com.apple.mobile.installd.plist').read_bytes())
            job=plistlib.loads((config/'jobs/com.apple.mobile.installd.plist').read_bytes())
            for key in ('Label','MachServices','UserName','GroupName','LaunchEvents','EnableTransactions','EnablePressuredExit'):
                self.assertEqual(job[key],original[key])
            expected=dict(original)
            expected.update(ProgramArguments=['/Volumes/SystemRoot/authored-test-runtime/usr/libexec/installd'],
                RootedSimulatorPath=True,EnvironmentVariables=dict(XSIM_RUNTIME_HOST_INIT='0',XSIM_AUTHORED_FIXTURE='installation-adapter'))
            self.assertEqual(job,expected)
            installation_job_transaction(config,out,rt,restore=True)
            self.assertEqual((config/'manifest.json').read_bytes(),before)
            self.assertFalse((config/'jobs/com.apple.mobile.installd.plist').exists())

            self.assertEqual({str(p.relative_to(config)):p.read_bytes() for p in config.rglob('*') if p.is_file()},files_before)

    def test_existing_job_or_receipt_refuses_without_mutation(self):
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from tools.run_display_ls_client import installation_job_transaction
        for existing in ('job','receipt'):
            with self.subTest(existing=existing),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);config=self.configuration(out)
                target=config/'jobs/com.apple.mobile.installd.plist' if existing=='job' else out/'installation-staging-baseline.json'
                target.write_bytes(b'authored existing input must survive')
                before={str(p.relative_to(out)):p.read_bytes() for p in out.rglob('*') if p.is_file()}
                with self.assertRaises(AssertionError):
                    installation_job_transaction(config,out,out/'runtime-must-not-be-read')
                self.assertEqual({str(p.relative_to(out)):p.read_bytes() for p in out.rglob('*') if p.is_file()},before)
