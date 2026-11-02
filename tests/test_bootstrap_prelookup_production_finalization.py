"""Regression controls for the corrected evidence-local production entry points."""
from pathlib import Path
import importlib.util,json,os,sys,tempfile,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
W=ROOT/'.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/owned-prelookup-finalization-corrections-20261027-r2'
BASE=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/r54-correction-tests'))
COMPLETE_CASES=('success', 'original-lookup-failure', 'original-mmap-failure', 'original-fileport-chain', 'original-fileport-failure', 'original-helper-exited', 'original-job-failure', 'original-terminated', 'original-extra-joined')
FAILURE_CASES=('state-pin-before', 'state-pin-during', 'startup-failure', 'activation-stop-failure', 'stop-failure', 'quiet-failure', 'install-failure', 'candidate-marker-failure', 'accepted-marker-failure', 'marker-rename-failure', 'file-restore-failure', 'accepted-startup-failure', 'original-no-observer', 'original-no-go', 'original-no-entry', 'original-no-tuple', 'original-wrong-tuple', 'original-wrong-join', 'original-wrong-thread', 'original-wrong-lifetime', 'original-observer-failure', 'original-partial', 'original-partial-stream', 'original-missing-mmap', 'original-missing-bridge', 'stale-startup', 'frozen-output', 'original-bounded-complete', 'original-event-bound', 'original-wrong-arm', 'original-no-arm', 'original-wrong-r15', 'original-wrong-time', 'original-controller-error', 'original-missing-fileport', 'original-partial-after-lookup')

def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
class CorrectionTests(unittest.TestCase):
 def setUp(self):
  BASE.mkdir(parents=True,exist_ok=True);self.d=Path(tempfile.mkdtemp(dir=BASE,prefix='correction-'))
  old_path=sys.path[:];sys.path.insert(0,str(W))
  m=json.loads((W/'execution-capsule/binding.json').read_text())
  bindings={n:dict(spec,path=spec['path'].replace('/workspace',str(ROOT))) for n,spec in m['source_bindings'].items()}
  previous={n:sys.modules.pop(n,None) for n in bindings}
  package_bindings={}
  for name in bindings:
   if '.' in name:
    package,leaf=name.rsplit('.',1)
    package_bindings[(package,leaf)]=getattr(sys.modules.get(package),leaf,None)
  def restore():
   sys.path[:]=old_path
   for name,old in previous.items():
    sys.modules.pop(name,None)
    if old is not None:sys.modules[name]=old
   for (package,leaf),old in package_bindings.items():
    if old is None:
     if hasattr(sys.modules[package],leaf):delattr(sys.modules[package],leaf)
    else:setattr(sys.modules[package],leaf,old)
  self.addCleanup(restore)
  entry=load('correction_entrypoint',W/'execution-capsule/entrypoint.py')
  modules=entry.bind_sources(bindings);self.c=modules['controller']
  self.assertIs(self.c.authenticate_helper,modules['helper_auth'].authenticate_helper)
  self.assertEqual(Path(self.c.helper_auth.__file__).resolve(),(W/'helper_auth.py').resolve())
 def test_F1_gate_uses_target_open_descriptor_when_darwin_root_view_absent(self):
  gate=self.c.new_gate(self.d,target_path='/Volumes/SystemRoot'+str(self.d/'prelookup'))
  p=dict(pid=os.getpid(),start=Path('/proc/self/stat').read_text().split(') ')[1].split()[19])
  request=dict(p=p,argv=['helper','synthetic'],gate=gate)
  self.c.publish(request,'ready',self.c.message(request,'before-launch_sim_spawn'))
  fd=os.open(gate['path'],os.O_RDONLY|os.O_DIRECTORY)
  try:
   self.assertTrue(self.c.validate_gate(request)['target_descriptor'])
   bad=dict(request,gate=dict(gate,target_path='/Volumes/SystemRoot/wrong'))
   with self.assertRaises(ValueError):self.c.validate_gate(bad)
  finally:os.close(fd)
 def test_F5_measurement_absence_is_incomplete(self):
  good=dict(error=None,events=[dict(kind='spawn_entry',label='a',executable='b',directory='c',flags=0,cpu=1)])
  for kwargs in [dict(),dict(observer_results=[good]),dict(observer_results=[good],go_issued=True),dict(observer_results=[dict(error='refusal')],go_issued=True,entry_tuple=True),dict(observer_results=[good],go_issued=True,entry_tuple=True,errors=['late'])]:
   self.assertFalse(self.c.measurement_disposition(**kwargs)['complete'])
  self.assertFalse(self.c.measurement_disposition(observer_results=[good],go_issued=True,entry_tuple=True)['complete'])
 def test_F5_actual_collection_rejects_entry_only(self):
  record,expected=measurement_fixture('partial')
  A=self.d/'attempt';A.mkdir();output=self.d/'observer';output.mkdir()
  (A/'trigger-observer-result.json').write_text(json.dumps(record));(output/'go-issued.json').write_text('{}')
  gate=self.c.new_gate(A);request=dict(output=str(output),gate=gate,p=dict(pid=os.getpid(),start=Path('/proc/self/stat').read_text().split(') ')[1].split()[19],status=Path('/proc/self/status').read_text()),argv=['helper','arg'])
  record.update(pid=request['p']['pid'],start_ticks=request['p']['start'],armed_receipt=dict(nonce=gate['nonce']));(A/'trigger-observer-result.json').write_text(json.dumps(record))
  self.c.publish(request,'go',self.c.message(request,'go'))
  (output/'invocation.json').write_text(json.dumps(dict(exit_code=0,go_issued=True)))
  result=self.c.collect_measurement(A,[request],expected_entry=expected)
  self.assertFalse(result['complete'],result)
 def test_F7_actual_c_publisher_interleaves_with_real_consumer(self):
  import subprocess,time,hashlib
  source=self.d/'publisher.c';binary=self.d/'publisher';gate=self.c.new_gate(self.d)
  source.write_text(r'''
#define _GNU_SOURCE
#include <unistd.h>
#include <stdlib.h>
#include <fcntl.h>
static int paused_linkat(int a,const char*b,int c,const char*d,int e) {
 int r=linkat(a,b,c,d,e); if(!r){int fd=open(getenv("PAUSE"),O_CREAT|O_WRONLY,0600);close(fd);while(access(getenv("CONTINUE"),F_OK))usleep(1000);}return r;
}
#define linkat paused_linkat
#include "bootstrap_runtime_launch_gate.h"
int main(int argc,char**argv){int fd=open(argv[1],O_DIRECTORY);return xsim_gate_publish(fd,"ready","exact\n");}
''')
  command=['cc','-O0','-I'+str(ROOT/'native'),str(source),'-o',str(binary)]
  r=subprocess.run(command,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
  pause=self.d/'paused';cont=self.d/'continue'
  p=subprocess.Popen([str(binary),gate['path']],env=dict(os.environ,PAUSE=str(pause),CONTINUE=str(cont)))
  try:
   end=time.monotonic()+3
   while not pause.exists() and time.monotonic()<end:time.sleep(.005)
   self.assertTrue(pause.exists());self.assertEqual(Path(gate['path'],'ready').stat().st_nlink,2)
   import threading
   timer=threading.Timer(.05,cont.touch);timer.start()
   try:self.assertEqual(self.c.exact_record(gate,'ready','exact\n'),'exact\n')
   finally:timer.join()
  finally:cont.touch();p.wait(timeout=3)
  (self.d/'publisher.json').write_text(json.dumps(dict(command=command,exit_code=p.returncode,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),header_sha256=hashlib.sha256((ROOT/'native/bootstrap_runtime_launch_gate.h').read_bytes()).hexdigest())))


def measurement_fixture(case):
 expected=dict(label='org.xsim.synthetic.launchd_sim',executable='/synthetic/bin/launchctl',argv=['/synthetic/bin/launchctl','start','com.apple.lsd'],envp=['HOME=/synthetic/data'],directory='/synthetic/data',stdin_fd=-1,stdout_fd=-1,stderr_fd=-1,cpu=0x1000007,flags=0)
 entry=dict(kind='spawn_entry',**expected,argv_address=8192,envp_address=12288,output_pid_address=16384,output_pid=-1,outer_return=20480,registers=dict(rsp=32776),thread=[101,101,0])
 lookup=dict(kind='bootstrap_lookup_return',result=0,endpoint=7,executable=entry['executable'],stdout_fd=-1,stderr_fd=-1,outer_return=20480,output_pid_address=16384,output_pid=-1,registers=dict(rbp=32768),thread=[101,101,0])
 mmap=dict(kind='mmap_return',raw_result=65536,failed=False,registers=dict(rbp=32768),thread=[101,101,0])
 bridge=dict(kind='bridge_spawn_return',raw_result=1,endpoint=7,stdin_port=0,stdout_port=0,stderr_port=0,output_pid=-1,output_pid_address=16384,registers=dict(rbp=32768,r15=16384),thread=[101,101,0])
 outer=dict(kind='outer_spawn_return',result=1,output_pid=-1,output_pid_address=16384,registers=dict(rsp=32784),thread=[101,101,0])
 events=[entry,lookup,mmap,bridge,outer];outcome='following-operation';error=None
 if case in ('fileport-chain','fileport-failure','missing-fileport'):
  expected.update(stdout_fd=5,stderr_fd=6);entry.update(stdout_fd=5,stderr_fd=6);lookup.update(stdout_fd=5,stderr_fd=6)
  stdout=dict(kind='fileport_stdout_return',result=0,fd=5,port=8,registers=dict(rbp=32768),thread=[101,101,0]);stderr=dict(kind='fileport_stderr_return',result=0,fd=6,port=9,registers=dict(rbp=32768),thread=[101,101,0])
  events=[entry,lookup,stdout,stderr,mmap,bridge,outer]
  if case=='fileport-failure':stdout['result']=5;events=[entry,lookup,stdout,outer];outer['result']=5
 if case in ('partial','partial-stream'):events=[entry];outcome='bounded'
 if case=='missing-mmap':events.remove(mmap)
 if case=='missing-bridge':events.remove(bridge)
 if case=='no-entry':events=[]
 if case=='no-tuple':del entry['envp']
 if case=='wrong-tuple':entry['cpu']=0
 if case=='wrong-join':outer['registers']['rsp']+=8
 if case=='wrong-thread':outer['thread']=[101,102,0]
 if case=='observer-failure':error='synthetic observer failure';outcome='observer-error'
 if case=='bounded-complete':outcome='bounded'
 if case=='lookup-failure':lookup['result']=1102;events=[entry,lookup,outer];outer['result']=1102
 if case=='missing-fileport':events.remove(stdout)
 if case=='event-bound':outcome='event-bound'
 if case=='partial-after-lookup':events=[entry,lookup];outcome='bounded'
 if case=='wrong-r15':bridge['registers']['r15']=123
 if case=='extra-joined':lookup['result']=1102
 if case=='terminated':events=[entry,lookup,dict(kind='fault_delivery',signal='SIGSEGV',thread=[101,101,0])];outcome='fault'
 if case=='mmap-failure':mmap.update(raw_result=2**64-1,failed=True);events=[entry,lookup,mmap,dict(kind='mmap_error_return',errno_value=12,errno_address=30000,registers=dict(rbp=32768),thread=[101,101,0]),outer];outer['result']=12
 for i,event in enumerate(events):event['monotonic_ns']=1000+i
 if case=='wrong-time':events[-1]['monotonic_ns']=1000
 return dict(error=error,outcome=outcome,events=events),expected


def main_fixture_worker(directory,case):
 """Real admitted controller; only OS/files/process replies are synthetic."""
 import contextlib,copy,hashlib,io,shutil,socket,subprocess,time,types,runpy,builtins
 d=Path(directory);d.mkdir();x=d/'execution-capsule';x.mkdir();e=d/'state';e.mkdir()
 # The unchanged startup CLI enforces these output/prefix names.
 owned=Path(tempfile.mkdtemp(dir='/mnt/DATA/xsim-linux-cache',prefix='evidence-bootstrap-finalize-'))
 oldprefix=Path(tempfile.mkdtemp(dir='/mnt/DATA/xsim-linux-cache',prefix='bootstrap-finalize-old-'))
 newprefix=Path(tempfile.mkdtemp(dir='/mnt/DATA/xsim-linux-cache',prefix='bootstrap-finalize-new-'))
 oldoverlay=Path(tempfile.mkdtemp(dir='/mnt/DATA/xsim-linux-cache',prefix='bootstrap-finalize-overlay-'))
 sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
 for p in (W/'execution-capsule').glob('*.py'):shutil.copyfile(p,x/p.name)
 for name in ('controller.py','helper_auth.py','launch_observer.py','mapped_image.py','trigger.py','rec.py','launch-trigger-config.json'):shutil.copyfile(W/name,d/name)
 m=json.loads((W/'execution-capsule/binding.json').read_text())
 m.update(evidence_root=str(e),output=str(owned/'output'),release=str(owned/'release.json'),budget=str(e/'window-budget.json'),attempt=str(e/'attempt-3'),qualification=str(owned/'qualification.json'),full_suite_receipt=str(owned/'full.json'),frozen_source_roots=[str(x)],host_cwd=str(ROOT),execution_root=str(x),manifest_path=str(x/'binding.json'),rollback=str(x/'restore.py'),owner_check=str(x/'final-owner-check.py'),marker_baseline=str(e/'markers.json'))
 real_popen=subprocess.Popen
 events=[];exclusive=[];original_seen=False;boundary_depth=0;in_restore=False;failures=set();current='accepted';bindings_receipts={}
 paths={'darlingserver':'/usr/bin/darlingserver','dyld':'/usr/libexec/darling/usr/lib/dyld','mldr':'/usr/libexec/darling/usr/libexec/darling/mldr','host-launchd':'/usr/libexec/darling/sbin/launchd',**{n:'/usr/libexec/darling/usr/lib/system/'+n for n in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']}}
 installed=d/'installed';installed.mkdir();mapping={v:installed/k for k,v in paths.items()}
 names=list(paths)+['libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib'];states={}
 for role,prefix in [('accepted',oldprefix),('candidate',newprefix)]:
  provider=d/(role+'-provider');provider.mkdir();files={}
  for n in names:
   p=provider/n;p.write_bytes((role+'-synthetic-'+n).encode());p.chmod(0o444);files[n]=sha(p)
  manifest=dict(runtime_apple_files_modified=False,files=files,receiving_environment=dict(XSIM_LSD_RUNTIME_ROOT='/synthetic-runtime',root_certificate='/synthetic-certificate'),dependencies=dict(exact_validator_toolchain=dict(directory='/synthetic-toolchain')))
  (provider/'snapshot.json').write_text(json.dumps(manifest));(provider/'snapshot.json').chmod(0o444)
  states[role]=dict(names=dict(prefix=str(prefix),overlay=str(oldoverlay)),source_snapshot=str(provider),source_snapshot_sha256=sha(provider/'snapshot.json'),iokit_power={},providers=files,bridge_hashes={})
 old,new=states['accepted'],states['candidate']
 for n,path in mapping.items():path.write_bytes((Path(old['source_snapshot'])/path.name).read_bytes())
 for n,srcname in [('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'),('libsystem_sim_kernel.dylib','libsystem_sim_kernel.dylib')]:
  p=oldoverlay/'usr/lib/system'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((Path(old['source_snapshot'])/srcname).read_bytes())
 # Candidate's unchanged overlay companions share accepted hashes. Eight installed files change.
 for n in ('libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib'):
  p=Path(new['source_snapshot'])/n;p.chmod(0o644);p.write_bytes((Path(old['source_snapshot'])/n).read_bytes());p.chmod(0o444);new['providers'][n]=sha(p)
 cp=Path(new['source_snapshot'])/'snapshot.json';cp.chmod(0o644);cm=json.loads(cp.read_text());cm['files']=new['providers'];cp.write_text(json.dumps(cm));cp.chmod(0o444);new['source_snapshot_sha256']=sha(cp)
 bridge_dir=Path(str(oldprefix)+'-bridge');bridge_dir.mkdir();(bridge_dir/'asset').write_text('synthetic bridge');old['bridge_hashes']={'asset':sha(bridge_dir/'asset')}
 bridge=socket.socket(socket.AF_UNIX);sock=owned/'p.sock';bridge.bind(str(sock));bridge.listen(1)
 for state in (old,new):state['iokit_power']['socket']=str(sock)
 for name,state in [('recovered-state.json',old),('candidate-owned-state.json',new)]:(e/name).write_text(json.dumps(state))
 proc=d/'proc';proc.mkdir();selfproc=proc/'self';selfproc.mkdir();(selfproc/'mountinfo').write_text(Path('/proc/self/mountinfo').read_text().rstrip()+'\n1 0 0:1 / /ios-mount-root ro,relatime - fuse ro ro\n')
 ns={n:os.readlink('/proc/self/ns/'+n) for n in ('pid','mnt')}
 log=owned/'initial.log';log.write_text('synthetic accepted startup\n')
 def set_process(role):
  nonlocal current
  current=role
  for p in proc.iterdir():
   if p.name.isdigit():shutil.rmtree(p)
  if role=='quiet':return
  pid=42001 if role=='accepted' else 42002 if role=='candidate' else 42003
  state=old if role!='candidate' else new;prefix=state['names']['prefix'];p=proc/str(pid);p.mkdir();(p/'ns').mkdir();(p/'task'/str(pid)).mkdir(parents=True);(p/'fd').mkdir()
  fields=['S','1']+['0']*17+[str(pid*10)]+['0']*25
  (p/'stat').write_text(str(pid)+' (darlingserver) '+' '.join(fields));(p/'comm').write_text('darlingserver\n');(p/'cmdline').write_bytes(('darlingserver\0'+prefix+'\0').encode());(p/'maps').write_text('')
  status=f'Uid: 0 0 0 0\nGid: 0 0 0 0\nTracerPid: 0\nNSpid: {pid}\n'
  (p/'status').write_text(status);(p/'task'/str(pid)/'status').write_text(status);(p/'exe').symlink_to(installed/'darlingserver');(p/'root').symlink_to('/')
  for n in ns:(p/'ns'/n).symlink_to(ns[n])
  (p/'mountinfo').write_text(Path('/proc/self/mountinfo').read_text().rstrip()+f'\n900 1 0:1 / {prefix} rw - overlay overlay lowerdir=/usr/libexec/darling,upperdir={prefix},workdir={prefix}.workdir\n')
  sink=log if role=='accepted' else owned/'output'/('candidate-server.log' if role=='candidate' else 'restored-server.log');sink.touch(exist_ok=True)
  for n in ('1','2'):(p/'fd'/n).symlink_to(sink)
  (Path(prefix)/'.init.pid').write_text(str(pid)+'\n')
 set_process('accepted')
 startup=e/'startup.json';startup.write_text(json.dumps(dict(passed=True,container='xsim-bootstrap',prefix=str(oldprefix),provider_snapshot_sha256=old['source_snapshot_sha256'],log=str(log),server=dict(pid=42001,starttime='420010',argv=['darlingserver',str(oldprefix)],fds={n:dict(regular_file=True,same_log_inode=True) for n in ('1','2')}))))
 rootstat=Path('/').stat();m['baseline_policy']=dict(prefix=str(oldprefix),candidate_prefix=str(newprefix),roles=[],root=dict(device=rootstat.st_dev,inode=rootstat.st_ino),server_sha256=old['providers']['darlingserver'],mldr_sha256=old['providers']['mldr'],server_pid_namespace=ns['pid'],startup_receipt=str(startup),startup_receipt_sha256=sha(startup),snapshot_sha256=old['source_snapshot_sha256'],initial_server=dict(pid=42001,starttime='420010'))
 pin=e/'pin';pin.write_text('stable');m['state_inputs']={str(pin):sha(pin)}
 if case=='state-pin-before':pin.write_text('changed')
 Path(m['budget']).write_text(json.dumps(dict(used=2,maximum=3,closed=True,installation_held=True,attempts=[])))
 Path(m['qualification']).write_text(json.dumps(dict(inputs=dict(observers={},dependencies={},tests={}))))
 Path(m['full_suite_receipt']).write_text(json.dumps(dict(exit_code=0)))
 for key in ('inventory_state','inventory_before','inventory_canonical'):m[key]=str(e/key)
 device=d/'device';device.mkdir()
 for i in range(21):(device/str(i)).write_text('synthetic retained '+str(i))
 Path(m['inventory_state']).write_text(json.dumps(dict(names=dict(device=str(device),overlay=str(oldoverlay)))))
 Path(m['inventory_canonical']).write_text('synthetic canonical')
 # Lowest filesystem boundary translation; business functions stay exact.
 RealPath=type(Path());real_open=os.open;real_import=builtins.__import__
 def mapped(value):
  p=RealPath(value)
  if str(p) in mapping:return mapping[str(p)]
  if str(p)=='/proc':return proc
  if str(p)=='/proc/self/mountinfo':return selfproc/'mountinfo'
  return p
 def MP(*args):return mapped(RealPath(*args))
 def os_open(path,flags,*args,**kw):
  destination=mapped(path) if not isinstance(path,int) else path
  if destination in mapping.values() and flags&os.O_RDWR:
   which='file-restore-failure' if in_restore else 'install-failure'
   if case==which and which not in failures:failures.add(which);raise OSError(5,'synthetic boundary '+which)
  return real_open(destination,flags,*args,**kw)
 sys.path[:0]=[str(x),str(W),str(ROOT),str(ROOT/'tools')]
 loader=load('capsule_imports',x/'capsule_imports.py');sys.modules['capsule_imports']=loader
  # Bind hashes before imports, then create marker and inventory metadata with actual functions.
 m['target_census_command']=['synthetic-target-census'];m['startup_tool']=str(ROOT/'tools/start_bootstrap_native.py')
 m['execution_sources']={p.name:sha(p) for p in x.glob('*.py')}
 for name,spec in m['source_bindings'].items():
  spec['path']=spec['path'].replace(str(W.resolve()/'execution-capsule')+'/',str(x)+'/').replace(str(W.resolve())+'/',str(d)+'/').replace('/workspace',str(ROOT));spec['sha256']=sha(spec['path'])
 (x/'binding.json').write_text(json.dumps(m))
 loader.__r54_source_sha256__=sha(x/'capsule_imports.py')
 bound=loader.bind_modules(x,['recovery','markers','inventory','baseline','runtime'])
 for module in bound.values():module.Path=MP
 marker=bound['markers'];candidate_proof=marker.capture(str(newprefix),None,dict(kind='synthetic absent candidate'),ns)
 Path(m['marker_baseline']).write_text(json.dumps(dict(candidate=candidate_proof)));m['marker_baseline_sha256']=sha(m['marker_baseline'])
 before=bound['inventory'].capture(m['inventory_state'],m['inventory_canonical']);Path(m['inventory_before']).write_text(json.dumps(before));m['inventory_before_sha256']=sha(m['inventory_before'])
 if case=='frozen-output':m['output']=str(x/'bad-output')
 # Seal this synthetic capsule to the current startup sources, as above for
 # source_bindings. Keep the explicit stale-source rejection case below.
 for spec in m['startup_bindings'].values():
  spec['path']=spec['path'].replace('/workspace',str(ROOT))
  spec['sha256']=sha(spec['path'])
 if case=='stale-startup':m['startup_bindings']['tools.prepare_native_overlay']['sha256']='0'*64
 # Synthetic qualification metadata is only an OS-boundary input to entry.load.
 # The real suite-v1 receipt is produced outside this fixture and never forged here.
 m.update(controller=str(d/'controller.py'),observer=str(d/'launch_observer.py'),config=str(d/'launch-trigger-config.json'),config_sha256=sha(d/'launch-trigger-config.json'),cwd=os.getcwd(),hostname=socket.gethostname(),environment={'XSIM_EXEC_OWNER':'xsim-bootstrap'},tests_run=1)
 m['startup_bindings']['rec']['path']=str(d/'rec.py')
 inputs={spec['path']:spec['sha256'] for spec in m['source_bindings'].values()};inputs[m['config']]=sha(m['config'])
 m['dependency_sources']=dict(inputs);m['core_sources']=dict(inputs);m['core_snapshot']=str(e/'core.json')
 Path(m['core_snapshot']).write_text(json.dumps(dict(source_pins=inputs)));m['core_snapshot_sha256']=sha(m['core_snapshot'])
 q=dict(contract='suite-v1',completed=True,successful=True,tests_run=1,exit_code=0,failures=0,errors=0,skips=0,unexpected_successes=0,inputs=dict(observers={},dependencies=inputs,tests={}),used_inputs=sorted(inputs),synthetic_fixture_metadata=True)
 for stream in ('stdout','stderr'):
  f=owned/('qualification.'+stream);f.write_text('Synthetic boundary qualification metadata only.\n');q[stream]=str(f);q[stream+'_sha256']=sha(f)
 Path(m['qualification']).write_text(json.dumps(q));m['qualification_input_paths']=sorted(inputs)
 (x/'binding.json').write_text(json.dumps(m));(x/'snapshot.json').write_text(json.dumps(dict(files={p.name:sha(p) for p in x.iterdir() if p.is_file()})));snap_sha=sha(x/'snapshot.json')
 review=owned/'review.json';review.write_text(json.dumps(dict(approved=True,execution_snapshot_sha256=snap_sha,scope='bounded helper preparation; separately explicit window3 release')))
 Path(m['release']).write_text(json.dumps(dict(accepted=True,window=3,released_windows=1,execution_snapshot_sha256=snap_sha,preparation_qualification_sha256=sha(m['qualification']),independent_review=str(review),independent_review_sha256=sha(review),full_suite_receipt_sha256=sha(m['full_suite_receipt']))));release_sha=sha(m['release'])
 def call(module,argv):
  out=io.StringIO();err=io.StringIO()
  with patch.object(sys,'argv',argv),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
   try:code=module.main()
   except SystemExit as error:code=error.code
   except Exception as error:
    import traceback;traceback.print_exc();code=2
  return code,out.getvalue(),err.getvalue()
 def run_source(path,argv):
  proxy=types.ModuleType('pathlib');proxy.Path=MP
  def imported(name,*args,**kw):return proxy if name=='pathlib' else real_import(name,*args,**kw)
  out=io.StringIO();err=io.StringIO()
  with patch.object(sys,'argv',argv),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
   try:exec(compile(Path(path).read_bytes(),str(path),'exec'),dict(__name__='__main__',__file__=str(path),__builtins__=dict(vars(builtins),__import__=imported)));code=0
   except SystemExit as error:code=error.code
   except Exception as error:
    import traceback;traceback.print_exc();code=2
  return code,out.getvalue(),err.getvalue()
 def response(command):
  nonlocal original_seen,in_restore
  words=list(map(str,command));joined=' '.join(words);text='';err='';code=0;label='unknown'
  if words==[sys.executable,str(x/'restore.py')]:
   label='rollback';in_restore=True
   try:code,text,err=call(loader.bind_modules(x,['restore'])['restore'],['restore'])
   finally:in_restore=False
  elif str(x/'runtime.py') in words:
   op=words[words.index(str(x/'runtime.py'))+1:];label='runtime-'+op[0]
   if case=='candidate-marker-failure' and op==['recover-marker','--role','candidate']:(newprefix/'.init.pid').write_text('99999\n')
   if case=='accepted-marker-failure' and op==['recover-marker','--role','accepted']:(oldprefix/'.init.pid').write_text('99999\n')
   if case=='marker-rename-failure' and op==['recover-marker','--role','accepted']:
    class RefusedRename:
     def __call__(self,*args):failures.add('marker-rename-failure');return -1
    fake=types.SimpleNamespace(CDLL=lambda *a,**kw:types.SimpleNamespace(renameat2=RefusedRename()),get_errno=lambda:5)
    with patch.object(marker,'ctypes',fake):code,text,err=call(bound['runtime'],['runtime',*op])
   elif case=='quiet-failure' and op==['wait-quiet'] and in_restore:
    clock=types.SimpleNamespace(monotonic=iter([0,31]).__next__,sleep=lambda n:None)
    with patch.object(bound['runtime'],'time',clock):code,text,err=call(bound['runtime'],['runtime',*op])
   else:code,text,err=call(bound['runtime'],['runtime',*op])
  elif m['owner_check'] in words:label='owner';code,text,err=run_source(x/'final-owner-check.py',['owner',str(e)])
  elif '--output' in words:
   label='inventory';args=words[words.index('--state'):];exclusive.append(words[words.index('--output')+1]);code,text,err=run_source(x/'retained-inventory.py',['inventory',*args])
  elif '-c' in words and 'modules[\'start_bootstrap_native\'].main()' in joined:
   label='accepted-cli';assert '--iokit-power-bridge' in words
   # Execute the exact bootstrap from runtime.commands. No substituted CLI argv.
   i=words.index('-c');program=words[i+1];argv=['-c',*words[i+2:]]
   out=io.StringIO();se=io.StringIO()
   with patch.object(sys,'argv',argv),contextlib.redirect_stdout(out),contextlib.redirect_stderr(se):
    try:exec(compile(program,'<bound-accepted-startup>','exec'),{'__name__':'__main__'})
    except SystemExit as error:code=error.code
   text=out.getvalue();err=se.getvalue()
  elif 'sha256sum' in words:
   label='installed';targets=words[words.index('sha256sum')+1:];text='\n'.join(sha(mapped(p))+'  '+p for p in targets)
  elif 'darling' in words and 'shutdown' in words:
   label='stop';which='stop-failure' if in_restore else 'activation-stop-failure'
   if case==which:code=1;failures.add(which)
   elif case=='quiet-failure' and in_restore:pass
   else:set_process('quiet')
  elif 'sh' in words and 'darling shell' in joined:
   if 'restored-server.log' in joined:
    label='accepted-start';code=1 if case=='accepted-startup-failure' else 0
    if not code:set_process('restored')
   else:
    label='candidate-start';code=1 if case=='startup-failure' else 0
    if not code:set_process('candidate')
  elif '-c' in words and 'rows=[]' in joined:
   label='candidate-identity';text=json.dumps(dict(pid=42002,start_ticks='420020',argv=['darlingserver',str(newprefix)],sha256=new['providers']['darlingserver'],fds={n:dict(regular=True,path=str(Path(m['output'])/'candidate-server.log')) for n in ('1','2')}))
  elif '--representation' in words:label='verifier';text=json.dumps(dict(result='ACCEPT'))
  elif '-c' in words and 'run_original' in joined:
   label='original-collection';original_seen=True
   ep=load('collection_entry',x/'entrypoint.py');sm=json.loads((x/'binding.json').read_text())
   args=types.SimpleNamespace(manifest=str(x/'binding.json'),manifest_sha256=sha(x/'binding.json'),**{k:sm[k] for k in ('owner','controller','qualification','observer','config','rollback')})
   with patch.dict(os.environ,sm['environment']):_,entry_proof=ep.load(args)
   c=sys.modules['controller'];bindings_receipts['entry_load']=entry_proof;bindings_receipts['collection']=entry_proof['modules']
   # Full run_original lifecycle stays forbidden. The actual extracted collector it calls runs here.
   assert 'collect_measurement' in c.run_original.__code__.co_names
   bindings_receipts['collection_call_site']=dict(file=c.run_original.__code__.co_filename,source_sha256=sha(c.run_original.__code__.co_filename),co_names=list(c.run_original.__code__.co_names),collector_file=c.collect_measurement.__code__.co_filename)
   A=Path(m['attempt']);A.mkdir();out=A/'trigger-observer';out.mkdir();record,expected=measurement_fixture(case.removeprefix('original-') if case.startswith('original-') else 'success')
   gate=c.new_gate(A);p=dict(pid=os.getpid(),start=Path('/proc/self/stat').read_text().split(') ')[1].split()[19],status=Path('/proc/self/status').read_text());helper=None
   if case=='original-helper-exited':
    helper=real_popen(['/bin/sleep','.5']);hp=Path('/proc')/str(helper.pid);p=dict(pid=helper.pid,start=(hp/'stat').read_text().split(') ')[1].split()[19],status=(hp/'status').read_text())
   request=dict(output=str(out),gate=gate,p=p,argv=['synthetic-helper','arg'])
   if case!='original-no-go':c.publish(request,'go',c.message(request,'go'));(out/'go-issued.json').write_text('{}')
   if helper is not None:
    assert helper.wait(timeout=3)==0 and not hp.exists();events.append(dict(label='authored-helper-terminal-wait',command=['/bin/sleep','.5'],exit_code=0,pid=helper.pid,current=current))
   record.update(pid=p['pid'],start_ticks=p['start'],armed_receipt=dict(nonce=gate['nonce']))
   if case=='original-wrong-arm':record['armed_receipt']['nonce']='0'*64
   if case=='original-no-arm':del record['armed_receipt']
   if case=='original-lookup-failure':record['hardware_sites_before_final_detach']=3;record['hardware_site_counts']=[1,4,3]
   if case=='original-terminated':record['synthetic_augmentation']='Selected fault thread supplied as synthetic input; generic observer does not emit that field.'
   if case=='original-wrong-lifetime':record['start_ticks']='stale-'+p['start']
   (out/'invocation.json').write_text(json.dumps(dict(exit_code=1 if case=='original-observer-failure' else 0,go_issued=case!='original-no-go',incomplete=False)))
   if case not in ('original-no-observer','original-partial-stream'):(A/'trigger-observer-result.json').write_text(json.dumps(record))
   if case=='original-partial-stream':(out/'gdb.stdout').write_text(''.join('XSIM_REGISTRATION_EVENT '+json.dumps(event)+'\n' for event in record['events']))
   if case=='original-observer-failure':(A/'trigger-observer-result.json').unlink();(out/'parsed-results.json').write_text(json.dumps([record]))
   errors=[]
   if case=='original-job-failure':
    errors=[dict(role='genuine-lsd-job-start',error='Observed synthetic spawn1/PID-1/helper78; no helper wait')];(A/'job-start-result.json').write_text(json.dumps(dict(exit_code=78,spawn_result=1,actual_child_pid=-1,helper_wait=None)))
   if case=='original-controller-error':errors=[dict(role='controller',error='synthetic capture boundary failure')]
   result=c.collect_measurement(A,[request],errors=errors,expected_entry=expected);(A/'disposition.json').write_text(json.dumps(result));code=0 if result['complete'] else 1
   # Evidence collection is one-shot; the admitted wrapper must never retry it.
  elif 'tools/launch_qualified_observer.py' in words:label='qualification'
  elif 'ps' in words:label='startup-ps';text='PID STAT COMMAND\n'
  elif '-c' in words and 'startup_allowed' in joined:
   label='startup-marker-guard';i=words.index('-c');code,text,err=run_source_text(words[i+1],['-c',*words[i+2:]])
  elif 'mountinfo' in words or ('cat' in words and '/proc/self/mountinfo' in words):label='startup-mount';text=(selfproc/'mountinfo').read_text()
  elif '-c' in words and 'same_log_inode' in joined:
   label='accepted-identity';sink=Path(m['output'])/'restored-server.log';text=json.dumps([dict(pid=42003,starttime='420030',argv=['darlingserver',str(oldprefix)],fds={n:dict(path=str(sink),regular_file=True,same_log_inode=True) for n in ('1','2')})])
  elif words==m['target_census_command']:label='target-final';text=json.dumps(bound['runtime'].census())
  elif 'original-ready' in joined or ('timeout' in words and 'while ! test -r' in joined):label='synthetic-runtime-ready'
  else:raise AssertionError('undeclared OS boundary: '+repr(words))
  if case=='state-pin-during' and label=='inventory' and not in_restore:pin.write_text('changed')
  events.append(dict(label=label,command=words,exit_code=code,stderr=err,current=current));return code,text,err
 def run_source_text(program,argv):
  proxy=types.ModuleType('pathlib');proxy.Path=MP
  def imported(name,*args,**kw):return proxy if name=='pathlib' else real_import(name,*args,**kw)
  out=io.StringIO();err=io.StringIO()
  with patch.object(sys,'argv',argv),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
   try:exec(compile(program,'<synthetic-OS-python>','exec'),dict(__builtins__=dict(vars(builtins),__import__=imported)));code=0
   except Exception as error:
    import traceback;traceback.print_exc();code=2
  return code,out.getvalue(),err.getvalue()
 class Process:
  def __init__(self,command,**kw):
   self.returncode,text,err=response(command)
   if text:kw['stdout'].write(text);kw['stdout'].flush()
   if err:kw['stderr'].write(err);kw['stderr'].flush()
  def poll(self):return self.returncode
  def wait(self,timeout=None):return self.returncode
 def run(command,**kw):
  code,text,err=response(command)
  if kw.get('check') and code:raise subprocess.CalledProcessError(code,command)
  if kw.get('stdout') is not None:kw['stdout'].write(text)
  if kw.get('stderr') is not None:kw['stderr'].write(err)
  return subprocess.CompletedProcess(command,code,text,err)
 real_chmod=os.chmod;real_chown=os.chown;real_utime=os.utime
 executed={};old_profile=sys.getprofile()
 def profile(frame,event,arg):
  if event!='call':return
  code=frame.f_code;file=code.co_filename
  if (file.startswith(str(x)) or file.startswith(str(d)+'/') or file in {v['path'] for v in m['startup_bindings'].values()}) and code.co_name in ('main','load','start_candidate','perform_activation','collect_measurement','measurement_disposition','recover_owner','finish_recovery','prepare','install_one','restore_files','archive_stale','startup_command','bind_startup','bind_modules'):
   key=file+':'+code.co_qualname
   if key not in executed:executed[key]=dict(file=file,callable=code.co_qualname,line=code.co_firstlineno,source_sha256=sha(file),calls=0)
   executed[key]['calls']+=1
 sys.setprofile(profile)
 try:
  with patch.object(os,'chmod',lambda p,*a,**kw:real_chmod(mapped(p),*a,**kw)),patch.object(os,'chown',lambda p,*a,**kw:real_chown(mapped(p),*a,**kw)),patch.object(os,'utime',lambda p,*a,**kw:real_utime(mapped(p),*a,**kw)),patch.object(os,'open',os_open),patch.object(subprocess,'run',run),patch.object(subprocess,'Popen',Process),patch.object(sys,'argv',['run_window3','--mode','live','--snapshot-sha256',snap_sha,'--release',m['release'],'--release-sha256',release_sha]):
   runpy.run_path(str(x/'run_window3.py'),run_name='__main__')
 except SystemExit as error:status=error.code
 except Exception as error:status=1;(d/'error.txt').write_text(repr(error))
 else:status=0
 finally:sys.setprofile(old_profile);bridge.close()
 final=Path(m['output'])/'closed-result.json'
 bindings_receipts['capsule']={n:dict(path=v.__file__,sha256=sha(v.__file__),callables={k:f.__code__.co_filename for k,f in vars(v).items() if getattr(f,'__module__',None)==n and hasattr(f,'__code__')}) for n,v in bound.items()}
 bindings_receipts['startup']={n:dict(path=sys.modules[n].__file__,sha256=sha(sys.modules[n].__file__),callables={k:f.__code__.co_filename for k,f in vars(sys.modules[n]).items() if getattr(f,'__module__',None)==n and hasattr(f,'__code__')}) for n in m['startup_bindings'] if n in sys.modules}
 proof=dict(executed_callables=executed,source_copy_hashes={p.name:sha(p) for p in x.glob('*.py')},case=case,status=status,original_seen=original_seen,exclusive=exclusive,synthetic_only=True,original_images_executed=[],owned=str(owned),source=str(x),injected_failures=sorted(failures),installed_hashes={n:sha(p) for n,p in mapping.items()},accepted_hashes=old['providers'],calls=bindings_receipts)
 (d/'events.json').write_text(json.dumps(events,indent=2));(d/'result.json').write_text(json.dumps(proof,indent=2))
 if case in COMPLETE_CASES:
  assert status==0,(d/'error.txt').read_text() if (d/'error.txt').exists() else status
  assert original_seen and len([v for v in events if v['label']=='original-collection'])==1
  assert len(exclusive)==3 and len(set(exclusive))==3,exclusive
  j=json.loads((Path(m['output'])/'activation-journal.json').read_text());assert len(j['entries'])==8
  rollback=json.loads((Path(m['output'])/'rollback-disposition.json').read_text());assert rollback['mode']=='accepted-files-restored-and-started'
  assert all(v['restored'] for v in rollback['files']['files'])
  assert proof['installed_hashes']=={paths[n]:old['providers'][n] for n in paths}
  assert any(v['label']=='accepted-cli' and '--iokit-power-bridge' in v['command'] for v in events)
 else:
  assert status!=0,case+' unexpectedly passed'
  if case.startswith('original-'):
   assert original_seen and len([v for v in events if v['label']=='original-collection'])==1
   collected=json.loads((Path(m['attempt'])/'measurement-collection.json').read_text());assert not collected['measurement']['complete'],collected
   assert json.loads(final.read_text())['measurement_complete'] is False
  if case in ('stop-failure','activation-stop-failure','install-failure','file-restore-failure'):assert case in failures
  if case in ('accepted-marker-failure','marker-rename-failure','file-restore-failure','accepted-startup-failure','stop-failure','quiet-failure'):
   rollback=json.loads((Path(m['output'])/'rollback-status.json').read_text());assert rollback['rollback'].get('exit_code')!=0,rollback
   assert json.loads(final.read_text())['recovery_complete'] is False
  if case=='accepted-startup-failure':assert any(v['label']=='accepted-start' and v['exit_code']==1 for v in events)
  if case=='quiet-failure':assert any(v['label']=='runtime-wait-quiet' and v['exit_code']!=0 for v in events)
  if case in ('candidate-marker-failure','accepted-marker-failure','marker-rename-failure'):assert any(v['label']=='runtime-recover-marker' and v['exit_code']!=0 for v in events)
  if case in ('stale-startup','frozen-output','state-pin-before'):assert not Path(m['output']).exists() and json.loads(Path(m['budget']).read_text())['installation_held'] is True
  else:assert final.exists()
 return status


class ActualMainTests(unittest.TestCase):
 def test_actual_admitted_main_startup_and_independent_finals(self):
  for case in COMPLETE_CASES:
   with self.subTest(case=case):self.run_case(case)
 def test_startup_original_recovery_and_final_failures_are_honest(self):
  for case in FAILURE_CASES:
   with self.subTest(case=case):self.run_case(case)
 def run_case(self,case):
  import subprocess,time
  BASE.mkdir(parents=True,exist_ok=True);d=Path(tempfile.mkdtemp(dir=BASE,prefix='actual-main-'));output=d/'control'
  command=[sys.executable,'-B','-c','from test_bootstrap_prelookup_production_finalization import main_fixture_worker;import sys;main_fixture_worker(sys.argv[1],sys.argv[2])',str(output),case]
  bindings=json.loads((W/'execution-capsule/binding.json').read_text())['startup_bindings']
  command += [spec['path'] for spec in bindings.values()]
  command += json.loads((W/'execution-capsule/binding.json').read_text())['qualification_input_paths']
  command += [str(p) for p in W.glob('*.py')]+[str(p) for p in (W/'execution-capsule').glob('*.py')]+[str(W/'execution-capsule/binding.json')]
  start=time.time();r=subprocess.run(command,env=dict(os.environ,PYTHONPATH=str(ROOT)+':'+str(ROOT/'tests')),capture_output=True,text=True,timeout=120)
  (d/'stdout').write_text(r.stdout);(d/'stderr').write_text(r.stderr);(d/'receipt.json').write_text(json.dumps(dict(command=command,exit_code=r.returncode,elapsed_seconds=time.time()-start,stdout_sha256=__import__('hashlib').sha256(r.stdout.encode()).hexdigest(),stderr_sha256=__import__('hashlib').sha256(r.stderr.encode()).hexdigest())))
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
