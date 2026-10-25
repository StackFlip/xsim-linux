"""Exercise the termination permission gate, wire ABI, and exact observer."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ProcTerminateTests(unittest.TestCase):
    def compile_run(self, source):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'test.c').write_text(source)
            build = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I', str(ROOT / 'native'), str(path / 'test.c'),
                            '-o', str(path / 'test')], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            result = subprocess.run([str(path / 'test')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_selected_credential_permission_and_unknown_policy(self):
        self.compile_run(r'''
#include <assert.h>
#include "proc_terminate_backend.h"
int main(void) {
    struct xsim_credentials s={.uid={501,502,503}}, t={.uid={504,502,505}};
    assert(xsim_terminate_permission(12,0,1,&s,&t)==-1);
    t.uid[2]=502;
    assert(xsim_terminate_permission(12,0,1,&s,&t)==0);
    t.uid[2]=503;
    assert(xsim_terminate_permission(12,0,1,&s,&t)==-1);
    t.uid[0]=501;
    assert(xsim_terminate_permission(12,0,1,&s,&t)==0);
    assert(xsim_terminate_permission(12,0,0,&s,&t)==-45);
    s.uid[1]=0;
    assert(xsim_terminate_permission(12,0,1,&s,&t)==0);
    assert(xsim_terminate_permission(1,0,1,&s,&t)==-1);
    assert(xsim_terminate_permission(12,1,1,&s,&t)==-1);
    assert(xsim_terminate_permission(0,0,1,&s,&t)==-22);
    assert(xsim_terminate_permission(-4,0,1,&s,&t)==-22);
    t.flags=XSIM_CRED_FORK_UNRESOLVED;
    assert(xsim_terminate_permission(12,0,1,&s,&t)==-45);
    return 0;
}
''')

    def test_client_raw_signal_errors_and_reply_validation(self):
        self.compile_run(r'''
#include <assert.h>
#include <string.h>
#define XSIM_PROC_INFO_POINTER_DELTA 0
#include "proc_info.c"
uint32_t mach_task_self_=33;
static int value=15, mode, destroyed, put, deallocated;
long __linux_syscall(long a,long b,long c,long d,long e,long f,long g)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;return 0;}
int getpid(void){return 12;}
uint32_t mig_get_reply_port(void){return 44;}
void mig_put_reply_port(uint32_t p){assert(p==44);put++;}
void mig_dealloc_reply_port(uint32_t p){assert(p==44);deallocated++;}
void mach_msg_destroy(void* p){(void)p;destroyed++;}
int mach_msg(void* p,uint32_t opt,uint32_t send,uint32_t cap,uint32_t receive,
             uint32_t timeout,uint32_t notify) {
    struct terminate_request *q=p;
    assert(opt==3 && send==36 && cap==128 && receive==44 && !timeout && !notify);
    assert(q->header.remote==33 && q->header.local==44 && q->header.id==716211);
    assert(q->pid==77 && q->ndr[4]==1);
    if(mode==2)return 0x10000002;
    if(mode==3)return 0x10004003;
    memset(p,0,cap);struct reply *r=p;
    r->header.id=716311;r->header.size=40;r->ndr[4]=1;r->result=value;
    if(mode==1)r->header.size=36;
    return 0;
}
int main(void) {
    assert(xsim_sys_proc_info(7,77,0,0,0,0)==15);
    value=-3;assert(xsim_sys_proc_info(7,77,0,0,0,0)==-3);
    value=-1;assert(xsim_sys_proc_info(7,77,0,0,0,0)==-1);
    mode=1;assert(xsim_sys_proc_info(7,77,0,0,0,0)==-5 && destroyed==1);
    mode=2;assert(xsim_sys_proc_info(7,77,0,0,0,0)==-5 && put==1);
    mode=3;assert(xsim_sys_proc_info(7,77,0,0,0,0)==-5 && deallocated==1);
    return 0;
}
''')

    def test_actual_task_policy_gate_and_delivery_failure_rollback(self):
        patch_text = (ROOT / 'native/patches/darlingserver-proc-terminate.patch').read_text()
        added = '\n'.join(line[1:] for line in patch_text.splitlines()
                          if line.startswith('+') and not line.startswith('+++'))
        function = added.split('int xsim_terminate_task(dtape_task_t* dtask,', 1)[1].split(
            'extern int xsim_registered_proc_terminate', 1)[0]
        self.compile_run(r'''
#include <assert.h>
struct task_requested_policy { int trp_terminated; };
struct task_effective_policy {
    int tep_darwinbg,tep_lowpri_cpu,tep_io_tier,tep_tal_engaged;
    int tep_suppressed_cpu,tep_qos_clamp,tep_qos_ceiling,tep_terminated,tep_role;
};
struct task { int active,suspend_count,user_stop_count,locked;
    struct task_requested_policy requested_policy;
    struct task_effective_policy effective_policy; };
typedef struct task *task_t;
typedef struct { struct task xnu_task; } dtape_task_t;
#define TASK_UNSPECIFIED 0
static void task_lock(task_t t){assert(!t->locked);t->locked=1;}
static void task_unlock(task_t t){assert(t->locked);t->locked=0;}
''' + 'int xsim_terminate_task(dtape_task_t* dtask,' + function + r'''
static int calls, outcome;
static int deliver(void *p) {
    task_t t=p;calls++;
    assert(t->locked && t->requested_policy.trp_terminated);
    assert(t->effective_policy.tep_terminated && t->effective_policy.tep_role==0);
    return outcome;
}
int main(void) {
    dtape_task_t d={0};task_t t=&d.xnu_task;
    assert(xsim_terminate_task(&d,deliver,t)==-3 && !calls);
    t->active=1;t->suspend_count=1;
    assert(xsim_terminate_task(&d,deliver,t)==-45 && !calls);
    t->suspend_count=0;t->effective_policy.tep_qos_clamp=2;
    assert(xsim_terminate_task(&d,deliver,t)==-45 && !calls);
    t->effective_policy.tep_qos_clamp=0;t->effective_policy.tep_role=3;
    outcome=-1;assert(xsim_terminate_task(&d,deliver,t)==-1 && calls==1);
    assert(!t->requested_policy.trp_terminated && !t->effective_policy.tep_terminated);
    assert(t->effective_policy.tep_role==3 && !t->locked);
    outcome=0;assert(xsim_terminate_task(&d,deliver,t)==15 && calls==2);
    assert(t->requested_policy.trp_terminated && t->effective_policy.tep_terminated);
    return 0;
}
''')

    def qualify(self, mode):
        source = Path(os.environ.get('XSIM_PROC_TERMINATE_OBSERVER',
                                     ROOT / 'tools/bootstrap_service_stop.py'))
        spec = importlib.util.spec_from_file_location(
            'terminate_startup_fixture', Path(__file__).with_name('test_parent_startup_observer.py'))
        fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture)
        with patch.object(fixture, 'SOURCE', source):
            fixture.ParentStartupObserverTests().qualify(mode, 'service_proc_terminate')

    def test_exact_observer_ordinary_signals_breakpoint_and_fault(self):
        self.qualify('fault')

    def test_exact_observer_bounded_detach(self):
        self.qualify('bound')


if __name__ == '__main__':
    unittest.main()
