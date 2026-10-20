"""Qualify sandbox arguments, backend errno and entry caller captures offline."""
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

from test_process_connection_observer import SOURCE as CONNECTION_SOURCE
from test_startup_trap_observer import stop_fixture

ROOT = Path(__file__).resolve().parents[1]
EXTRA = r'''
#include <asm/prctl.h>
#include <sys/syscall.h>
static __thread uint64_t fixture_gs[2];
static __thread int fixture_errno;
static void setup_gs(void) {
    fixture_gs[1]=(uintptr_t)&fixture_errno;
    if (syscall(SYS_arch_prctl,ARCH_SET_GS,fixture_gs)) _exit(4);
}
static const char fixture_policy[]="Sandbox";
extern int fixture_rbs(int,const char *,unsigned,const char *);
__asm__(
".text\n.global fixture_rbs\nfixture_rbs:\nsub $8,%rsp\n"
".global fixture_rbs_call\nfixture_rbs_call:\ncall fixture_sandbox\n"
".global fixture_rbs_return\nfixture_rbs_return:\nnop\nadd $8,%rsp\nret\n"
".global fixture_sandbox\nfixture_sandbox:\npush %rbp\nmov %rsp,%rbp\npush %rbx\nsub $72,%rsp\n"
"lea -16(%rbp),%rax\nmovq $0,(%rax)\nmov %rax,-64(%rbp)\n"
"movslq %edi,%rax\nmov %rax,-56(%rbp)\nmov %rsi,-48(%rbp)\n"
"movq $6,-40(%rbp)\nmov %rcx,-32(%rbp)\nmovq $1,-24(%rbp)\n"
"lea fixture_policy(%rip),%rdi\nmov $2,%esi\nlea -64(%rbp),%rdx\n"
".global fixture_backend_call\nfixture_backend_call:\nnop\ncall fixture_provider\n"
".global fixture_backend_return\nfixture_backend_return:\nnop\nadd $72,%rsp\npop %rbx\nleave\nret\n"
".global fixture_provider\nfixture_provider:\nnop\nmov $-45,%rax\n"
".global fixture_provider_raw\nfixture_provider_raw:\nnop\n"
"mov %gs:8,%rcx\nmovl $45,(%rcx)\nmov $-1,%eax\nret\n");
'''
SOURCE = CONNECTION_SOURCE.replace('static void *event_worker(void *argument) {',
    EXTRA+'\nstatic void *event_worker(void *argument) {').replace(
    'EventBlock *block=argument;',
    'EventBlock *block=argument; setup_gs(); fixture_rbs(123,"mach-lookup",0x40000002,"com.example.runningboard"); fixture_rbs(123,0,0,(void *)1);')
SCOPED_HELPERS = r'''
extern int fixture_sandbox(int,const char *,unsigned,const char *);
static atomic_int fixture_interleave_enabled, fixture_interleave_once;
static void *fixture_unrelated(void *argument) {
    setup_gs(); fixture_sandbox(777,"mach-lookup",2,"com.example.unrelated");
    return 0;
}
static void fixture_interleave(void) {
    if (atomic_load(&fixture_interleave_enabled) &&
        !atomic_exchange(&fixture_interleave_once,1)) {
        pthread_t thread;
        pthread_create(&thread,0,fixture_unrelated,0); pthread_join(thread,0);
    }
}
'''
SCOPED_SOURCE = SOURCE.replace('extern int fixture_rbs',SCOPED_HELPERS+'\nextern int fixture_rbs').replace(
    '"lea fixture_policy', '"call fixture_interleave\\n"\n"lea fixture_policy').replace(
    'setup_gs(); fixture_rbs',
    'setup_gs(); fixture_sandbox(777,"mach-lookup",2,"com.example.before"); atomic_store(&fixture_interleave_enabled,1); fixture_rbs').replace(
    'fixture_rbs(123,0,0,(void *)1);',
    'fixture_rbs(123,0,0,(void *)1); atomic_store(&fixture_interleave_enabled,0); fixture_sandbox(888,"mach-lookup",2,"com.example.after");')


class SandboxCheckObserverTests(unittest.TestCase):
    def test_arguments_backend_errno_and_direct_entry_return_address(self):
        self.run_control(False)

    def test_backend_capture_requires_active_rbs_call_on_that_worker(self):
        self.run_control(True)

    def run_control(self, scoped):
        from tools.observe_logger_reader import render_script
        prefix=[] if shutil.which('gdb') else ['docker','exec','--user','root','xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='sandbox-observer-') as tmp:
            directory=Path(tmp).resolve()
            source,binary,observer=[directory/n for n in ('fixture.c','fixture','observe.gdb')]
            ready,go,live=[directory/n for n in ('ready','go','observer-live.log')]
            source.write_text(SCOPED_SOURCE if scoped else SOURCE)
            built=subprocess.run(['gcc','-static','-pthread','-g','-O0','-fno-omit-frame-pointer',
                                  '-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            nm=subprocess.run(['nm',str(binary)],capture_output=True,text=True,check=True)
            symbols={l.split()[-1]:int(l.split()[0],16) for l in nm.stdout.splitlines() if len(l.split())==3}
            definitions={
                'call':('fixture_rbs_call',['sandbox-check-entry']),
                'entry':('fixture_sandbox',['sandbox-check-entry','return-caller']),
                'backend':('fixture_backend_call',['sandbox-backend-entry','darwin-errno']),
                'provider':('fixture_provider',['sandbox-backend-entry','return-caller']),
                'raw':('fixture_provider_raw',['darwin-errno']),
                'backend_return':('fixture_backend_return',['signed-eax','darwin-errno']),
                'result':('fixture_rbs_return',['signed-eax','darwin-errno']),
                'disconnect':('fixture_disconnect',['rbs-connection','return-caller']),
                'stored':('fixture_disconnect_after',['rbs-connection-rbx']),
            }
            sites={name:[['image',str(binary),symbols[symbol],0x400000,0],captures]
                   for name,(symbol,captures) in definitions.items()}
            digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            target=dict(original_path=str(binary),original_sha256=digest,text_vm=0,
                        text_file_offset=0,fat_offset=0,preserve_sigtrap=True,selected_thread_only=True,
                        checked_mapped_images={str(binary):dict(sha256=digest)})
            if scoped:
                target['sandbox_scope']=dict(begin_site='call',end_site='result',
                    guarded_sites=['entry','backend','provider','raw','backend_return'])
            render_script(observer,sites,{},target)
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go)],
                                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                command=prefix+['gdb','-q','-nx','-batch','-p',ready.read_text(),
                    '-ex','set logging file '+str(live),'-ex','set logging overwrite on',
                    '-ex','set logging enabled on','-ex','shell touch '+str(go),'-x',str(observer)]
                started=time.monotonic();result=subprocess.run(command,capture_output=True,text=True,timeout=30)
                output,error=process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved=Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE'])/('sandbox-check-scoped' if scoped else 'sandbox-check');saved.mkdir(parents=True,exist_ok=True)
                    for name,value in [('gdb.stdout',result.stdout),('gdb.stderr',result.stderr),
                                       ('fixture.stdout',output),('fixture.stderr',error),('observer-live.log',live.read_text())]:
                        (saved/name).write_text(value)
                    (saved/'command.json').write_text(json.dumps(dict(command=command,exit_code=result.returncode,
                        elapsed_seconds=time.monotonic()-started,fixture_sha256=digest,fixture_exit_code=process.returncode),indent=2)+'\n')
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                rows=[json.loads(l.removeprefix('XSIM_LOGGER_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(rows),1,result.stdout);row=rows[0]
                self.assertEqual(row['outcome'],'fault-observed');self.assertEqual(row['signal'],'SIGSEGV')
                self.assertEqual(row['armed_breakpoint_count'],len(definitions));self.assertNotIn('arm_errors',row)
                captured=row['sites'];self.assertEqual(len(captured),16)
                for site in captured:self.assertFalse([k for k in site if k.startswith('capture_error')],site)
                byname={name:[r for r in captured if r['name']==name] for name in definitions}
                check=byname['call'][0]['sandbox_check']
                self.assertEqual((check['pid'],check['operation'],check['filter'],check['service']),
                                 (123,'mach-lookup',0x40000002,'com.example.runningboard'))
                self.assertIsNone(byname['call'][1]['sandbox_check']['operation'])
                self.assertIsNone(byname['call'][1]['sandbox_check']['service'])
                self.assertEqual(byname['entry'][0]['return_caller']['return_pc'],symbols['fixture_rbs_return'])
                self.assertEqual(byname['provider'][0]['return_caller']['return_pc'],symbols['fixture_backend_return'])
                for index in range(2):
                    backend=byname['backend'][index]['sandbox_backend'];provider=byname['provider'][index]['sandbox_backend']
                    self.assertEqual(backend,provider);self.assertEqual(len(bytes.fromhex(backend['header_bytes'])),48)
                    self.assertEqual(backend['policy'],'Sandbox');self.assertEqual(backend['call'],2)
                    self.assertEqual(backend['pid'],123);self.assertEqual(backend['flags'],1)
                    raw=byname['raw'][index];self.assertEqual(raw['registers']['rax'],(1<<64)-45)
                    for name in ['backend_return','result']:
                        self.assertEqual(byname[name][index]['signed_eax'],-1)
                        self.assertEqual(byname[name][index]['darwin_errno']['value'],45)
                        self.assertNotEqual(byname[name][index]['darwin_errno']['address'],0)
                self.assertTrue(byname['disconnect'][0]['return_caller']['return_pc'])
                self.assertIn('handled=3',output);self.assertEqual(len(row['trap_observations']),1)
                self.assertIn('detached',row['detach'].lower())
                self.assertEqual(process.returncode,128+signal.SIGSEGV if prefix else -signal.SIGSEGV)
                if scoped:
                    scope=row['sandbox_scope']
                    self.assertEqual((scope['begun'],scope['ended']),(2,2))
                    self.assertNotIn('unmatched_returns',scope)
                    self.assertEqual(scope['suppressed_site_hits'],dict.fromkeys(
                        ['entry','backend','provider','raw','backend_return'],3))
                    for index in range(2):
                        for name in ['call','entry','backend','provider','raw','backend_return','result']:
                            self.assertEqual(byname[name][index]['sandbox_scope_id'],index+1)
                    self.assertNotIn('sandbox_scope_id',byname['disconnect'][0])
            finally:
                stop_fixture(process,ready,binary,prefix);process.communicate()
