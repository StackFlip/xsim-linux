"""Execute our actual helper on a Linux ABI shim, never an Apple library."""
from pathlib import Path
import hashlib
import json
import os
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT', '/mnt/DATA/xsim-linux-cache/r54-prelookup-fixtures'))
DARWIN_GATE_MAIN = r'''
#include "bootstrap_runtime_launch_gate.h"
extern int printf(const char *, ...), fflush(void *);
int main(int argc, char **argv) {
    int r=xsim_prelookup_gate(argc,argv);
    printf("AUTHORED_GATE_CONTROL result=%d errno=%d\n",r,*__error());fflush(0);
    return r ? 78 : 0;
}
'''
SHIM = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <unistd.h>
#include "bootstrap_runtime_launch_gate.h"
static void *base;
static int shim_uid(void) { return getuid(); }
static int shim_euid(void) { return geteuid(); }
static int shim_flush(void *stream) { return fflush(stream); }
static int *shim_errno(void) { return &errno; }
static int shim_open(const char *p, int flags, ...) {
    (void)flags; return open(p, O_WRONLY|O_CREAT|O_TRUNC, 0600);
}
static int shim_spawn(const char *label,const char *path,char *const *args,char *const *env,
 const char *dir,int input,int output,int error,int cpu,uint64_t flags,int *pid) {
    printf("SHIM label=%s path=%s dir=%s fds=%d,%d,%d cpu=%x flags=%llu initial_pid=%d errno=%d\\n",
     label,path,dir,input,output,error,cpu,(unsigned long long)flags,*pid,errno);
    for (int i=0;args[i];i++) printf("SHIM argv[%d]=%s\\n",i,args[i]);
    for (int i=0;env[i];i++) printf("SHIM env[%d]=%s\\n",i,env[i]);
    for (int i=3;i<64;i++) if(fcntl(i,F_GETFD)>=0) printf("SHIM fd=%d\\n",i);
    if (getenv("SHIM_FAIL")) return atoi(getenv("SHIM_FAIL"));
    if (getenv("SHIM_NULL_PID")) return 0;
    *pid=fork(); if(!*pid) _exit(getenv("SHIM_CHILD_EXIT") ? atoi(getenv("SHIM_CHILD_EXIT")) : 0); return *pid<0?1:0;
}
static int shim_wait(const char *label,int pid,int *status) {
    (void)label; int r=waitpid(pid,status,0)==pid?0:1;
    if(getenv("SHIM_WAIT_FAIL")) return atoi(getenv("SHIM_WAIT_FAIL")); return r;
}
static void trampoline(unsigned char *p,void *target) {
    p[0]=0x48;p[1]=0xb8;memcpy(p+2,&target,8);p[10]=0xff;p[11]=0xe0;
}
static void *shim_dlopen(const char *p,int flags) {
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
    (void)p;(void)flags; base=mmap(NULL,8192,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(base==MAP_FAILED) return NULL;
    uint32_t *h=base; h[0]=0xfeedfacf;h[1]=0x01000007;h[4]=1;h[5]=24;h[8]=0x1b;h[9]=24;
    const unsigned char uuid[]={0xfe,0x19,0x54,0x87,0x32,0x94,0x3c,0x04,0x8c,0x32,0x86,0xd3,0xb8,0xea,0x37,0x35};
    memcpy(h+10,uuid,16);if(getenv("SHIM_BAD_UUID")) ((char*)(h+10))[0]^=1;trampoline((unsigned char*)base+0xdc5,shim_spawn);
    trampoline((unsigned char*)base+0x1148,shim_wait);return base;
}
static void *shim_dlsym(void *h,const char *n) {return (unsigned char*)h+(!strcmp(n,"launch_sim_spawn")?0xdc5:(getenv("SHIM_BAD_WAIT_SITE")?0x1149:0x1148));}
static int shim_close(void *h) {return munmap(h,8192);}
#define dladdr shim_dladdr
#include "display/apple_image.h"
int shim_dladdr(const void *s,struct xsim_dl_info *i) {
    (void)s;i->path="synthetic-host-ABI";i->base=base;errno=37;return 1;
}
#define getuid shim_uid
#define geteuid shim_euid
#define __error shim_errno
#define fflush shim_flush
#define open shim_open
#define dlopen shim_dlopen
#define dlsym shim_dlsym
#define dlclose shim_close
#include "bootstrap_runtime_launch.c"
'''.replace('\\n', '\n')


class PrelookupGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BASE.mkdir(parents=True, exist_ok=True)
        cls.build = Path(tempfile.mkdtemp(dir=BASE, prefix='actual-gate-'))
        source = cls.build / 'host_abi_shim.c'
        source.write_text(SHIM.replace('#include "bootstrap_runtime_launch.c"', ''))
        cls.binary = cls.build / 'helper'
        command = ['cc', '-std=c11', '-O0', '-g', '-Wall', '-Wextra', '-I'+str(ROOT/'native'), '-include', str(source), str(ROOT/'native/bootstrap_runtime_launch.c'), '-o', str(cls.binary)]
        start = time.time()
        r = subprocess.run(command, capture_output=True, text=True)
        (cls.build/'build.json').write_text(json.dumps(dict(command=command,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,elapsed_seconds=time.time()-start,
            source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),mode='synthetic Linux ABI shim; actual helper/gate source'),indent=2))
        if r.returncode: raise RuntimeError(r.stderr)
        # Compile the exact former guard as a negative control on the same shim.
        old = cls.build/'former.c'
        old.write_text((ROOT/'native/bootstrap_runtime_launch.c').read_text().replace(
            'if (argc < 9) return 64;', 'if (argc < 9 || getuid() || geteuid()) return 64;'))
        cls.former = cls.build/'former-helper'
        subprocess.run([*command[:command.index(str(ROOT/'native/bootstrap_runtime_launch.c'))],str(old),'-o',str(cls.former)],check=True,capture_output=True)

    def start(self, controls=None, default=True, fail=False, before_start=None, binary=None, extra_env=None, argv_edit=None):
        d=Path(tempfile.mkdtemp(dir=self.build,prefix='case-'));gate=d/'gate';gate.mkdir(mode=0o700)
        env=dict(os.environ);env.pop('XSIM_BOOTSTRAP_PRELOOKUP_DIR',None);env.pop('XSIM_BOOTSTRAP_PRELOOKUP_NONCE',None)
        if default:env['XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO']='1'
        else:env.pop('XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO',None)
        if fail:env['SHIM_FAIL']='1'
        if extra_env:env.update(extra_env)
        if controls is not None:
            env.update(XSIM_BOOTSTRAP_PRELOOKUP_DIR=str(gate),XSIM_BOOTSTRAP_PRELOOKUP_NONCE='a'*64)
            env.update(controls)
            env={k:v for k,v in env.items() if v is not None}
        argv=[str(binary or self.binary),'synthetic-library','service','/data',str(d/'out'),str(d/'err'),'/original/launchctl','start','com.apple.lsd','--','HOME=/data','XPC=service']
        if argv_edit:argv=argv_edit(argv)
        if before_start:before_start(gate,env)
        start=time.time();p=subprocess.Popen(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        p.evidence=(d,argv,start);return p,gate

    def finish(self,p,expected):
        out,err=p.communicate(timeout=35);d,argv,start=p.evidence
        (d/'stdout').write_text(out);(d/'stderr').write_text(err)
        (d/'run.json').write_text(json.dumps(dict(command=argv,exit_code=p.returncode,elapsed_seconds=time.time()-start),indent=2))
        self.assertEqual(p.returncode,expected,out+err);return out

    def ready(self,p,g):
        end=time.monotonic()+3
        while not (g/'ready').exists() and p.poll() is None and time.monotonic()<end:time.sleep(.005)
        self.assertTrue((g/'ready').exists());record=(g/'ready').read_text()
        self.assertTrue(record.startswith('xsim-prelookup-v1 '+'a'*64+' '+str(p.pid)+' '));return record

    def publish(self,g,name,text):
        fd=os.open(g/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:f.write(text)

    def test_ungated_actual_tuple_and_stdio(self):
        for default in (True,False):
            p,g=self.start(default=default);out=self.finish(p,0)
            self.assertEqual(list(g.iterdir()),[])
            self.assertIn('initial_pid=-1',out);self.assertIn('cpu=1000007 flags=0',out)
            self.assertIn('errno=37',out)
            self.assertIn('SHIM argv[2]=com.apple.lsd',out);self.assertIn('SHIM env[0]=HOME=/data',out)
            self.assertNotIn('XSIM_BOOTSTRAP_PRELOOKUP',out)
            self.assertEqual(out.count('SHIM fd='),0 if default else 2)

    def test_nonroot_entry_old_refusal_and_corrected_identical_tuple(self):
        self.assertNotEqual(os.geteuid(),0,'run this host fixture as the ordinary user')
        p,g=self.start(binary=self.former);self.assertEqual(self.finish(p,64),'')
        p,g=self.start();self.assertIn('SHIM label=service',self.finish(p,0))

    def test_argument_image_site_and_result_contracts(self):
        for edit in (lambda a:a[:8],lambda a:[v for v in a if v!='--']):
            p,g=self.start(argv_edit=edit);self.assertEqual(self.finish(p,64),'')
        for key in ('SHIM_BAD_UUID','SHIM_BAD_WAIT_SITE'):
            p,g=self.start(extra_env={key:'1'});self.assertNotIn('SHIM label=',self.finish(p,78))
        for key,value,exit_code in (('SHIM_FAIL','13',78),('SHIM_NULL_PID','1',78),('SHIM_CHILD_EXIT','42',42),('SHIM_WAIT_FAIL','5',78)):
            p,g=self.start(extra_env={key:value});out=self.finish(p,exit_code)
            if key=='SHIM_FAIL':self.assertIn('result=13 actual_child_pid=-1',out)
            if key in ('SHIM_FAIL','SHIM_NULL_PID'):self.assertNotIn('launch_sim_waitpid result=',out)

    def test_opt_in_gate_holds_actual_call_and_releases_once(self):
        p,g=self.start({});r=self.ready(p,g);self.assertIsNone(p.poll())
        self.assertFalse((g.parent/'out').exists())
        self.publish(g,'go',r.replace('before-launch_sim_spawn','go'))
        out=self.finish(p,0);self.assertNotIn('SHIM fd=',out);self.assertNotIn('XSIM_BOOTSTRAP_PRELOOKUP',out)
        self.assertIn('errno=37',out)
        self.assertTrue((g/'consumed').exists())
        with self.assertRaises(FileExistsError):self.publish(g,'go','duplicate')

    def test_partial_empty_and_malformed_controls_refuse(self):
        for controls in ({'XSIM_BOOTSTRAP_PRELOOKUP_NONCE':None},{'XSIM_BOOTSTRAP_PRELOOKUP_DIR':None},
                         {'XSIM_BOOTSTRAP_PRELOOKUP_NONCE':''},{'XSIM_BOOTSTRAP_PRELOOKUP_NONCE':'z'*64},
                         {'XSIM_BOOTSTRAP_PRELOOKUP_DIR':'relative'}):
            p,g=self.start(controls);self.assertNotIn('Original launch_sim_spawn',self.finish(p,78))

    def test_abort_wins_and_wrong_record_refuses_without_spawn(self):
        for kind in ('abort','wrong-nonce','wrong-pid','wrong-request','symlink','directory','both','embedded-nul','trailing-bytes'):
            p,g=self.start({});r=self.ready(p,g)
            if kind in ('abort','both'):self.publish(g,'abort',r.replace('before-launch_sim_spawn','abort'))
            if kind=='symlink':(g/'go').symlink_to(g/'ready')
            elif kind=='directory':(g/'go').mkdir()
            elif kind!='abort':
                value=r.replace('before-launch_sim_spawn','go')
                if kind=='embedded-nul':value+='\0suffix'
                if kind=='trailing-bytes':value+='suffix'
                if kind=='wrong-nonce':value=value.replace('a'*64,'b'*64)
                if kind=='wrong-pid':value=value.replace(' '+str(p.pid)+' ',' 1 ')
                if kind=='wrong-request':value=value.replace(r.split()[3],'0'*16)
                self.publish(g,'go',value)
            self.assertNotIn('SHIM label=',self.finish(p,78))

    def test_actual_failure_one_negative_pid_is_not_errno(self):
        p,g=self.start(fail=True);out=self.finish(p,78)
        self.assertIn('result=1 actual_child_pid=-1',out);self.assertNotIn('launch_sim_waitpid result=',out)

    def test_preexisting_replay_records_and_directory_permissions_refuse(self):
        for name in ('ready','go','abort','consumed','.publishing'):
            p,g=self.start({},before_start=lambda g,e:(g/name).write_text('old-run'))
            self.assertNotIn('SHIM label=',self.finish(p,78))
        p,g=self.start({},before_start=lambda g,e:g.chmod(0o755))
        self.assertNotIn('SHIM label=',self.finish(p,78))

    def test_replaced_directory_and_nonregular_release_refuse(self):
        p,g=self.start({});r=self.ready(p,g);old=g.with_name('old-gate');g.rename(old);g.mkdir(mode=0o700)
        self.publish(old,'go',r.replace('before-launch_sim_spawn','go'))
        self.assertNotIn('SHIM label=',self.finish(p,78))
        p,g=self.start({});r=self.ready(p,g);os.mkfifo(g/'go',0o600)
        self.assertNotIn('SHIM label=',self.finish(p,78))

    def test_deadline_still_expires_during_actual_pinned_debugger_stop(self):
        p,g=self.start({});r=self.ready(p,g);d=g.parent;marker=d/'ptrace-stopped.json';script=d/'deadline.gdb'
        script.write_text('set pagination off\nset confirm off\npython\nimport gdb,json,pathlib,time,os\n'
            +"assert gdb.selected_inferior().pid=="+str(p.pid)+'\n'
            +"pathlib.Path("+repr(str(marker))+").write_text(json.dumps(dict(inferior=gdb.selected_inferior().pid,debugger=os.getpid(),started=time.monotonic())))\n"
            +'time.sleep(30.1)\nend\ndetach\n')
        debugger='/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
        command=['env','SHELL=/bin/sh','timeout','--signal=INT','--kill-after=10','580',debugger,'-q','-nx','-batch','-p',str(p.pid),'-x',str(script)]
        start=time.time();observer=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        end=time.monotonic()+4
        while not marker.exists() and observer.poll() is None and time.monotonic()<end:time.sleep(.01)
        self.assertTrue(marker.exists(),'actual pinned debugger did not stop the helper')
        self.publish(g,'go',r.replace('before-launch_sim_spawn','go'))
        out,err=observer.communicate(timeout=35)
        (d/'debugger.stdout').write_text(out);(d/'debugger.stderr').write_text(err)
        (d/'debugger.json').write_text(json.dumps(dict(command=command,exit_code=observer.returncode,elapsed_seconds=time.time()-start),indent=2))
        self.assertEqual(observer.returncode,0,out+err);self.assertIn('detached',out)
        self.assertNotIn('SHIM label=',self.finish(p,78));self.assertGreaterEqual(time.time()-start,30)

    def test_unreleased_signal_never_enters_spawn(self):
        p,g=self.start({});self.ready(p,g);os.kill(p.pid,signal.SIGTERM)
        self.assertNotIn('SHIM label=',self.finish(p,-signal.SIGTERM))


# Only geteuid is substituted. All filesystem calls and Linux credentials are real.
SPLIT_GATE_MAIN = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>
static unsigned darwin_euid(void) { return (unsigned)atoi(getenv("FIXTURE_DARWIN_EUID")); }
static int assignments;
static int assign_owner(int fd, unsigned uid, unsigned gid) {
    ++assignments;
    const char *mode = getenv("FIXTURE_ASSIGNMENT");
    if (mode && (!strcmp(mode, "fail") || (!strcmp(mode, "fail-consumed") && assignments == 2))) {
        errno = EPERM; return -1;
    }
    if (mode && !strcmp(mode, "noop")) return 0;
    return fchown(fd, uid, gid);
}
#define geteuid darwin_euid
#define fchown assign_owner
#include "bootstrap_runtime_launch_gate.h"
int main(int argc, char **argv) {
    if (getuid() != 0) return 77;
    printf("host_uid=%u darwin_euid=%u\n", getuid(), geteuid()); fflush(stdout);
    errno = 37;
    int result = xsim_prelookup_gate(argc, argv);
    printf("result=%d errno=%d assignments=%d\n", result, errno, assignments);
    return result ? 78 : 0;
}
""".replace('#include <stdio.h>', '#include <stdio.h>\n#include <string.h>')

FORMER_PUBLISHER = r"""static int xsim_gate_publish(int dir, const char *name, const char *text)
{
    int fd = openat(dir, ".publishing", XG_WRITE | XG_CREATE | XG_EXCL | XG_NOFOLLOW | XG_CLOEXEC, 0600);
    if (fd < 0) return -1;
    size_t n = 0; while (text[n]) ++n;
    int ok = write(fd, text, n) == (long)n && !fsync(fd);
    if (close(fd)) ok = 0;
    if (ok && linkat(dir, ".publishing", dir, name, 0)) ok = 0;
    if (unlinkat(dir, ".publishing", 0)) ok = 0;
    return ok ? 0 : -1;
}
"""


def split_gate_worker(directory, case):
    """Run only authored host fixtures, as Linux root in xsim-bootstrap."""
    import sys
    sys.path.insert(0, '/mnt/DATA/xsim-linux-cache/bootstrap-matching-caller-20261027-r1/sources')
    import controller as strict
    d = Path(directory)
    uid = 0 if case == 'root' else 1000
    gate = strict.new_gate(d, owner_uid=0 if case == 'wrong-gate-owner' else uid)
    g = Path(gate['path'])
    env = dict(os.environ, FIXTURE_DARWIN_EUID=str(uid),
               XSIM_BOOTSTRAP_PRELOOKUP_DIR=str(g), XSIM_BOOTSTRAP_PRELOOKUP_NONCE=gate['nonce'])
    if case in ('fail', 'fail-consumed', 'noop'): env['FIXTURE_ASSIGNMENT'] = case
    argv = [str(d / ('former' if case == 'former' else 'fixed')), 'authored-only']
    expected = 'xsim-prelookup-v1 %s %%d %s before-launch_sim_spawn\n' % (gate['nonce'], strict.request_checksum(argv))
    p = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    facts = dict(case=case, gate=gate)
    try:
        end = time.monotonic() + 4
        while not (g/'ready').exists() and p.poll() is None and time.monotonic() < end: time.sleep(.005)
        status = Path('/proc', str(p.pid), 'status')
        if status.exists():
            facts['linux_status'] = status.read_text()
            assert 'Uid:\t0\t0\t0\t0' in facts['linux_status']
        if case in ('fail', 'noop', 'wrong-gate-owner'):
            out, err = p.communicate(timeout=4)
            assert p.returncode == 78 and not (g/'ready').exists() and not (g/'.publishing').exists(), (out, err)
            if case == 'fail': assert 'errno=1 ' in out
        elif case == 'former':
            assert (g/'ready').stat().st_uid == 0
            try: strict.exact_record(gate, 'ready', expected % p.pid)
            except ValueError as e: assert str(e) == 'nonregular or incomplete gate record'
            else: raise AssertionError('former root-owned publication passed strict authentication')
            strict.publish({'gate': gate}, 'abort', (expected % p.pid).replace('before-launch_sim_spawn', 'abort'))
            out, err = p.communicate(timeout=4)
            assert p.returncode == 78
        else:
            ready = strict.exact_record(gate, 'ready', expected % p.pid)
            facts['ready'] = dict(uid=(g/'ready').stat().st_uid, gid=(g/'ready').stat().st_gid,
                                  mode=oct((g/'ready').stat().st_mode & 0o7777), text=ready)
            assert facts['ready']['uid'] == uid and facts['ready']['gid'] == uid and facts['ready']['mode'] == '0o600'
            go = ready.replace('before-launch_sim_spawn', 'go')
            controlled = case in ('wrong-go-owner', 'wrong-go-mode', 'linked-go', 'symlink-go')
            target = g/('held' if controlled else 'go')
            strict.publish({'gate': gate}, target.name, go if case != 'wrong-nonce' else go.replace(gate['nonce'], 'b'*64))
            if case == 'wrong-go-owner': os.chown(target, 0, 0)
            if case == 'wrong-go-mode': target.chmod(0o644)
            if case == 'linked-go': os.link(target, g/'extra-link')
            if case == 'symlink-go': (g/'go').symlink_to(target)
            elif controlled: target.rename(g/'go')
            out, err = p.communicate(timeout=4)
            refused = case not in ('fixed', 'root')
            assert p.returncode == (78 if refused else 0), (out, err)
            assert (g/'consumed').exists() != refused
            if not refused:
                assert strict.exact_record(gate, 'consumed', go) == go
                st = (g/'consumed').stat()
                facts['consumed'] = dict(uid=st.st_uid, gid=st.st_gid, mode=oct(st.st_mode & 0o7777))
                assert (st.st_uid, st.st_gid, st.st_mode & 0o7777) == (uid, uid, 0o600)
                assert 'errno=37 ' in out
            if case == 'fail-consumed': assert 'errno=1 ' in out and not (g/'.publishing').exists()
        facts.update(stdout=out, stderr=err, exit_code=p.returncode)
    finally:
        if p.poll() is None: p.kill(); p.communicate()
        (d/'facts.json').write_text(json.dumps(facts, indent=2)+'\n')


@unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') == 'xsim-bootstrap',
                         'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER')
class SplitCredentialPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BASE.mkdir(parents=True, exist_ok=True)
        cls.build = Path(tempfile.mkdtemp(dir=BASE, prefix='split-publication-'))
        cls.build.chmod(0o755)
        (cls.build/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
        header = (ROOT/'native/bootstrap_runtime_launch_gate.h').read_text()
        for variant in ('fixed', 'former'):
            d = cls.build/variant; d.mkdir()
            source = d/'fixture.c'; source.write_text(SPLIT_GATE_MAIN)
            content = header
            if variant == 'former':
                start = content.index('static int xsim_gate_publish(')
                end = content.index('\nstatic int xsim_prelookup_gate(', start)
                content = content[:start]+FORMER_PUBLISHER+content[end:]
            (d/'bootstrap_runtime_launch_gate.h').write_text(content)
            command = ['cc', '-std=c11', '-O0', '-Wall', '-Wextra', str(source), '-o', str(d/'fixture')]
            t = time.monotonic(); r = subprocess.run(command, capture_output=True, text=True)
            (d/'build.json').write_text(json.dumps(dict(command=command, exit_code=r.returncode,
                stdout=r.stdout, stderr=r.stderr, elapsed_seconds=time.monotonic()-t,
                header_sha256=hashlib.sha256(content.encode()).hexdigest()), indent=2)+'\n')
            if r.returncode: raise RuntimeError(r.stderr)

    def run_case(self, case):
        import shutil
        d = Path(tempfile.mkdtemp(dir=self.build, prefix=case+'-')); d.chmod(0o755)
        for variant in ('fixed', 'former'): shutil.copyfile(self.build/variant/'fixture', d/variant); (d/variant).chmod(0o755)
        program = 'import sys;sys.path.insert(0,sys.argv[1]);from test_bootstrap_runtime_launch_prelookup import split_gate_worker;split_gate_worker(sys.argv[2],sys.argv[3])'
        command = ['docker', 'exec', '--user', 'root', 'xsim-bootstrap', '/usr/bin/python3', '-B', '-c',
                   program, str(self.build), str(d), case]
        t = time.monotonic(); r = subprocess.run(command, capture_output=True, text=True, timeout=15)
        (d/'worker.json').write_text(json.dumps(dict(command=command, exit_code=r.returncode,
            stdout=r.stdout, stderr=r.stderr, elapsed_seconds=time.monotonic()-t), indent=2)+'\n')
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)

    def test_linux_root_darwin_1000_real_ready_and_consumed_ownership(self): self.run_case('fixed')
    def test_former_publisher_fails_unchanged_strict_owner_check(self): self.run_case('former')
    def test_assignment_failure_and_false_success_never_publish(self):
        for case in ('fail', 'noop', 'fail-consumed'):
            with self.subTest(case=case): self.run_case(case)
    def test_wrong_gate_owner_refuses_and_root_still_works(self):
        for case in ('wrong-gate-owner', 'root'):
            with self.subTest(case=case): self.run_case(case)
    def test_strict_release_owner_mode_nonce_link_and_symlink_refusals(self):
        for case in ('wrong-go-owner', 'wrong-go-mode', 'wrong-nonce', 'linked-go', 'symlink-go'):
            with self.subTest(case=case): self.run_case(case)


if __name__=='__main__':unittest.main()
