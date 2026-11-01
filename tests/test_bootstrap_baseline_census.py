"""Qualify the evidence-local bootstrap membership delta without owner activation."""
from pathlib import Path
import copy,hashlib,importlib.util,json,os,plistlib,shutil,subprocess,sys,tempfile,time,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
W=(ROOT/'.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/attempt-2-baseline-correction').resolve()
X=W/'execution-capsule'
spec=importlib.util.spec_from_file_location('r54_baseline_contract',X/'baseline.py')
baseline=importlib.util.module_from_spec(spec);spec.loader.exec_module(baseline)

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

class MembershipTests(unittest.TestCase):
    def setUp(self):
        self.m=json.loads((X/'binding.json').read_text());self.policy=copy.deepcopy(self.m['baseline_policy'])
        # This is a retained read-only measured proof, not a synthetic claim
        # about the current owner. Every test mutates a private copy.
        proof=json.loads((W/'draft-admission-2.stdout').read_text())
        self.rows=copy.deepcopy([proof['server'],*proof['host_daemons']]);self.expected=copy.deepcopy(self.policy['initial_server'])
    def test_documented_cold_and_warm_identity_membership(self):
        self.assertEqual(baseline.authenticate(self.rows,self.policy,self.expected)['membership'],'warm')
        self.assertEqual(baseline.authenticate(self.rows[:1],self.policy,self.expected)['membership'],'cold')
    def test_unknown_duplicate_or_incomplete_membership_refuses(self):
        for rows in (self.rows+[copy.deepcopy(self.rows[-1])],self.rows[:2],self.rows[1:]):
            with self.subTest(rows=len(rows)),self.assertRaises(baseline.BaselineRefused):baseline.authenticate(rows,self.policy,self.expected)
    def test_foreign_namespace_root_parent_credentials_and_pid_reuse_refuse(self):
        for kind in ('mount','pid','root','parent','birth','uid','tracer','translation','init'):
            rows=copy.deepcopy(self.rows);r=rows[-1]
            if kind=='mount':r['namespaces']['mnt']='mnt:[foreign]'
            elif kind=='pid':r['namespaces']['pid']='pid:[foreign]'
            elif kind=='root':r['root']['inode']+=1
            elif kind=='parent':r['ppid']=1
            elif kind=='birth':r['start']='1'
            elif kind=='uid':r['credentials']['Uid'][0]='1'
            elif kind=='tracer':r['credentials']['TracerPid']=['123']
            elif kind=='translation':r['credentials']['NSpid']=['1']
            elif kind=='init':rows[1]['credentials']['NSpid'][-1]='2'
            with self.subTest(kind=kind),self.assertRaises(baseline.BaselineRefused):baseline.authenticate(rows,self.policy,self.expected)
    def test_startup_birth_and_server_argv_are_mandatory(self):
        for key,value in (('pid',1),('starttime','1'),('argv',['darlingserver','/foreign'])):
            expected=copy.deepcopy(self.expected);expected[key]=value
            with self.subTest(key=key),self.assertRaises(baseline.BaselineRefused):baseline.authenticate(self.rows,self.policy,expected)
    def test_overlay_backing_type_and_ambiguity_refuse(self):
        prefix=self.policy['prefix'];line=f'1753 1731 0:157 / {prefix} rw - overlay overlay rw,lowerdir=/usr/libexec/darling,upperdir={prefix},workdir={prefix}.workdir'
        self.assertEqual(baseline.overlay(line,prefix)['upperdir'],prefix)
        for bad in ('',line+'\n'+line,line.replace('upperdir='+prefix,'upperdir=/foreign'),line.replace(' - overlay ',' - tmpfs ')):
            with self.subTest(bad=bad),self.assertRaises(baseline.BaselineRefused):baseline.overlay(bad,prefix)
    def test_final_requires_current_post_stop_startup_receipt(self):
        base=W/'qualification-fixtures';base.mkdir(exist_ok=True)
        root=Path(tempfile.mkdtemp(dir=base));m=copy.deepcopy(self.m);m['output']=str(root)
        journal=root/'activation-journal.json';journal.write_text(json.dumps(dict(scope=dict(accepted_prefix=self.policy['prefix']),events=[dict(phase='accepted-stop-requested',unix_time=time.time()-1)])))
        with self.assertRaisesRegex(baseline.BaselineRefused,'missing current'):baseline.expected_startup(m,final=True)
        target=root/'restored-startup/verification.json';target.parent.mkdir();receipt=json.loads(Path(self.policy['startup_receipt']).read_text());target.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(baseline.BaselineRefused,'pre-stop receipt'):baseline.expected_startup(m,final=True)
        receipt['server']['starttime']=str(int(receipt['server']['starttime'])+1);target.write_text(json.dumps(receipt))
        self.assertEqual(baseline.expected_startup(m,final=True)[0]['server']['starttime'],receipt['server']['starttime'])
    def test_real_lifetime_and_changing_census_refusal_through_admit(self):
        # Samples are qualified below against a real mmap fixture. Here mutate
        # the read-only acquisition boundary, including the final census pass.
        receipt=json.loads(Path(self.policy['startup_receipt']).read_text());before=[dict(pid=r['pid'],start=r['start'],ppid=r['ppid'],comm=r['comm'],exe='loader') for r in self.rows]
        changed=copy.deepcopy(before);changed[-1]['start']='1'
        with patch.object(baseline,'expected_startup',return_value=(receipt,Path(self.policy['startup_receipt']))),patch.object(baseline,'scan',side_effect=[before,changed]),patch.object(baseline,'sample',side_effect=self.rows+self.rows):
            with self.assertRaisesRegex(baseline.BaselineRefused,'census lifetime'):baseline.admit(self.m)
    def test_exact_entrypoint_qualification_binding_and_refusals(self):
        spec=importlib.util.spec_from_file_location('r54_delta_entrypoint',X/'entrypoint.py');entry=importlib.util.module_from_spec(spec);spec.loader.exec_module(entry)
        base=W/'qualification-fixtures';base.mkdir(exist_ok=True);root=Path(tempfile.mkdtemp(dir=base));out=root/'stdout';err=root/'stderr';out.write_text('');err.write_text('synthetic completed test output\n')
        m=copy.deepcopy(self.m);qpath=root/'qualification.json';m['baseline_qualification']=str(qpath)
        sources=dict(m['baseline_sources']);sources.update({str(X/n):h for n,h in m['execution_sources'].items()})
        q=dict(contract='r54-baseline-delta-v1',completed=True,successful=True,source_hashes=sources,commands=[dict(exit_code=0,stdout=str(out),stdout_sha256=sha(out),stderr=str(err),stderr_sha256=sha(err))])
        for kind in ('accepted','stale-source','failed-command','incomplete','stream'):
            bad=copy.deepcopy(q)
            if kind=='stale-source':bad['source_hashes']['foreign']='0'*64
            elif kind=='failed-command':bad['commands'][0]['exit_code']=1
            elif kind=='incomplete':bad['completed']=False
            elif kind=='stream':bad['commands'][0]['stderr_sha256']='0'*64
            qpath.write_text(json.dumps(bad));m['baseline_qualification_sha256']=sha(qpath)
            if kind=='accepted':self.assertTrue(entry.qualify_baseline(m)['successful'])
            else:
                with self.subTest(kind=kind),self.assertRaises(ValueError):entry.qualify_baseline(m)
    @unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') == 'xsim-bootstrap',
                         'bootstrap namespace fixture requires explicit XSIM_OBSERVER_TEST_CONTAINER=xsim-bootstrap')
    def test_owned_linux_lifetimes_in_bootstrap(self):
        base=W/'qualification-fixtures';base.mkdir(exist_ok=True);build=Path(tempfile.mkdtemp(dir=base,prefix='build-'));binary=build/'mldr'
        compile_argv=['cc','-O0','-g','-o',str(binary),str(Path(__file__).with_name('bootstrap_baseline_census_fixture.c'))]
        compiled=subprocess.run(compile_argv,capture_output=True,text=True);(build/'compile.json').write_text(json.dumps(dict(command=compile_argv,exit_code=compiled.returncode,stdout=compiled.stdout,stderr=compiled.stderr)))
        self.assertEqual(compiled.returncode,0,compiled.stderr)
        argv=['docker','exec','--user','root','xsim-bootstrap','env','XSIM_BASELINE_INNER=1','XSIM_BASELINE_FIXTURE='+str(binary),'python3','-B','/workspace/tests/test_bootstrap_baseline_census.py','LinuxLifetimeTests','-v']
        start=time.time();r=subprocess.run(argv,capture_output=True,text=True,timeout=30)
        base=W/'qualification-fixtures';base.mkdir(exist_ok=True);out=Path(tempfile.mkdtemp(dir=base,prefix='container-'))
        (out/'command.json').write_text(json.dumps(dict(command=argv,exit_code=r.returncode,elapsed_seconds=time.time()-start,apple_image=None,provider_execution=None)))
        (out/'stdout').write_text(r.stdout);(out/'stderr').write_text(r.stderr)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_runtime_admit_and_prepare_use_exact_bound_authentication(self):
        code=r'''
import json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from capsule_imports import bind_modules
X=Path(sys.argv[1]);runtime=bind_modules(X,['runtime'])['runtime'];m=json.loads((X/'binding.json').read_text());N=Path(tempfile.mkdtemp(dir=X.parent/'qualification-fixtures',prefix='runtime-'))
config=(m,N,N,None,None,[],{})
for operation in ('admit','prepare'):
 with patch.object(runtime,'configuration',return_value=config),patch.object(runtime,'authenticate_baseline',side_effect=ValueError('synthetic foreign identity')),patch.object(sys,'argv',['runtime.py',operation]):
  try:runtime.main()
  except ValueError as e:assert str(e)=='synthetic foreign identity'
  else:raise AssertionError('foreign identity admitted')
assert not (N/'activation-journal.json').exists()
with patch.object(runtime,'configuration',return_value=config),patch.object(runtime.baseline,'admit',return_value={'successful':True}) as auth,patch.object(sys,'argv',['runtime.py','admit']):
 assert runtime.main()==0;auth.assert_called_once_with(m,final=False)
proof=json.loads((X.parent/'draft-admission-2.stdout').read_text());server=proof['server'];candidate=json.loads(Path(m['marker_baseline']).read_text())['candidate']
old={'names':{'prefix':m['baseline_policy']['prefix']}};new={'names':{'prefix':m['baseline_policy']['candidate_prefix']}}
N=N.parent/('prepare-'+str(__import__('time').time_ns()));N.mkdir();config=(m,N,N,old,new,[],{})
process={'start_ticks':server['start'],'namespaces':server['namespaces']}
with patch.object(runtime,'configuration',return_value=config),patch.object(runtime,'authenticate_baseline',return_value=proof),patch.object(runtime,'census',return_value={'processes':[]}),patch.object(runtime.markers,'process',return_value=process),patch.object(runtime.markers,'capture',side_effect=[{'marker':{'absent':True}},candidate]),patch.object(sys,'argv',['runtime.py','prepare']):
 import contextlib,io
 with contextlib.redirect_stdout(io.StringIO()):assert runtime.main()==0
j=json.loads((N/'activation-journal.json').read_text());assert j['events'][-1]['baseline_authentication']==proof
# The actual final-owner entrypoint must invoke the same bound authentication
# with final=True before it attempts any provider or inventory claim.
import runpy
with patch.object(runtime.baseline,'admit',side_effect=ValueError('synthetic final refusal')) as final,patch.object(sys,'argv',['final-owner-check.py',str(Path(m['controller']).parent.parent)]):
 try:runpy.run_path(str(X/'final-owner-check.py'),run_name='__main__')
 except ValueError as e:assert str(e)=='synthetic final refusal'
 else:raise AssertionError('final authentication skipped')
 final.assert_called_once_with(m,final=True)
'''
        r=subprocess.run([sys.executable,'-B','-c',code,str(X)],env=dict(os.environ,PYTHONPATH=str(X)),capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout)['successful'])

class LinuxLifetimeTests(unittest.TestCase if os.environ.get('XSIM_BASELINE_INNER')=='1' else object):
    @classmethod
    def setUpClass(cls):
        base=W/'qualification-fixtures';base.mkdir(exist_ok=True);cls.root=Path(tempfile.mkdtemp(dir=base,prefix='linux-'));cls.loader=cls.root/'mldr'
        shutil.copyfile(os.environ['XSIM_BASELINE_FIXTURE'],cls.loader);cls.loader.chmod(0o755)
    def start(self,wrong=False):
        root=Path(tempfile.mkdtemp(dir=self.root));prefix=root/'prefix';(prefix/'usr/libexec').mkdir(parents=True);service=prefix/'usr/libexec/service';service.write_bytes(b'owned service mapping\n'*256)
        other=root/'wrong-service';other.write_bytes(b'foreign service image\n'*256)
        ready=root/'ready';go=root/'go';argv=['/usr/libexec/service','mldr',str(other if wrong else service),str(ready),str(go),'0']
        child=subprocess.Popen(argv,executable=str(self.loader));self.addCleanup(self.close,child,go)
        end=time.monotonic()+3
        while not ready.exists() and child.poll() is None and time.monotonic()<end:time.sleep(.005)
        self.assertTrue(ready.exists());p=Path('/proc')/str(child.pid);row=baseline.birth(p);row.update(comm='mldr',exe=str(self.loader))
        # The real fixture runs in the test's existing Linux mount namespace.
        # Only overlay layout is substituted. Descriptor identity, bytes, maps,
        # credentials, namespaces and PID lifetime come from the actual child.
        segment=next(l.split(None,5) for l in (p/'maps').read_text().splitlines() if str(other if wrong else service) in l)
        identity,_=baseline.stable_file(p/'map_files'/segment[0],child.pid);s=(p/'root').stat()
        definition=prefix/'System/Library/LaunchDaemons/synthetic.plist';definition.parent.mkdir(parents=True);definition.write_bytes(plistlib.dumps(dict(Label='test.owned.service',ProgramArguments=argv)))
        policy=dict(prefix=str(prefix),root=dict(device=s.st_dev,inode=s.st_ino),mldr_sha256=sha(self.loader),roles=[dict(argv=argv,sha256=sha(service),definition='/System/Library/LaunchDaemons/synthetic.plist',definition_sha256=sha(definition),label='test.owned.service')])
        return child,row,policy,dict(mount_id=identity['mount_id'],device=identity['mount_device']),service
    def close(self,child,go):
        go.touch()
        try:child.wait(timeout=3)
        except subprocess.TimeoutExpired:child.terminate();child.wait(timeout=3)
    def test_real_owned_mmap_lifetime_image_and_credentials(self):
        child,row,policy,backing,service=self.start()
        with patch.object(baseline,'overlay',return_value=backing):
            proof=baseline.sample(row,policy)
        self.assertEqual(proof['pid'],child.pid)
        self.assertEqual(proof['image']['sha256'],sha(service))
        self.assertEqual(proof['definition']['label'],'test.owned.service')
        self.assertEqual(proof['start'],baseline.birth(Path('/proc')/str(child.pid))['start'])
    def test_real_wrong_service_mapping_and_pid_reuse_refuse(self):
        child,row,policy,backing,service=self.start(wrong=True)
        with patch.object(baseline,'overlay',return_value=backing):
            with self.assertRaisesRegex(baseline.BaselineRefused,'missing executable'):baseline.sample(row,policy)
            bad=copy.deepcopy(row);bad['start']='1'
            with self.assertRaisesRegex(baseline.BaselineRefused,'changed PID'):baseline.sample(bad,policy)
    def test_real_copied_name_wrong_bytes_and_definition_refuse(self):
        child,row,policy,backing,service=self.start()
        for kind in ('loader','image','definition','label','alias'):
            bad=copy.deepcopy(policy)
            if kind=='loader':bad['mldr_sha256']='0'*64
            elif kind=='image':bad['roles'][0]['sha256']='0'*64
            elif kind=='definition':bad['roles'][0]['definition_sha256']='0'*64
            elif kind=='label':bad['roles'][0]['label']='foreign'
            elif kind=='alias':bad['prefix']+='/foreign'
            with self.subTest(kind=kind),patch.object(baseline,'overlay',return_value=backing),self.assertRaises(baseline.BaselineRefused):baseline.sample(row,bad)
    def test_ambiguous_mapping_and_mid_sample_lifetime_change_refuse(self):
        child,row,policy,backing,service=self.start();p=Path('/proc')/str(child.pid);read=Path.read_text
        def ambiguous(path,*a,**kw):
            text=read(path,*a,**kw)
            if path==p/'maps':
                line=next(l for l in text.splitlines() if str(service) in l);f=line.split(None,5);f[4]=str(int(f[4])+1);text+=' '.join(f)+'\n'
            return text
        with patch.object(baseline,'overlay',return_value=backing),patch.object(Path,'read_text',ambiguous),self.assertRaisesRegex(baseline.BaselineRefused,'ambiguous service mapping'):baseline.sample(row,policy)
        before=baseline.birth(p);after=copy.deepcopy(before);after['start']='1'
        with patch.object(baseline,'overlay',return_value=backing),patch.object(baseline,'birth',side_effect=[before,after]),self.assertRaisesRegex(baseline.BaselineRefused,'PID changed during'):baseline.sample(row,policy)
    def test_runtime_root_and_tracer_are_refused_by_actual_scanner(self):
        child,row,policy,backing,service=self.start()
        p=Path('/proc')/str(child.pid);original=Path.read_text
        for kind in ('RuntimeRoot','tracer'):
            def read(path,*a,**kw):
                value=original(path,*a,**kw)
                if kind=='RuntimeRoot' and path==p/'maps':return value+'\n1-2 r-xp 0 00:01 1 /RuntimeRoot/usr/libexec/lsd\n'
                if kind=='tracer' and str(path).startswith(str(p/'task')) and path.name=='status':return value.replace('TracerPid:\t0','TracerPid:\t123')
                return value
            with self.subTest(kind=kind),patch.object(Path,'read_text',read),self.assertRaises(baseline.BaselineRefused):baseline.scan()

if __name__=='__main__':unittest.main()
