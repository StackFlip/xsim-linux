"""Exercise patched production policy getter, including failure non-mutation."""
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class PolicyGetTests(unittest.TestCase):
 def test_probe_compiles(self):
  with tempfile.TemporaryDirectory() as d:
   subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(ROOT/'tools/thread_policy_get_probe.c'),'-o',d+'/p.o'],check=True,capture_output=True)
 def test_runner_cli(self):
  r=subprocess.run(['python3','-m','tools.run_thread_policy_get_probe','--help'],cwd=ROOT,check=True,capture_output=True,text=True)
  self.assertIn('--thread-policy-get',r.stdout)
 def test_production_function(self):
  base=ROOT/'.cache/large/kernel-thread-info-flavor-20261108-r1/source/darlingserver/duct-tape/src/thread.c'
  if not base.exists():self.skipTest('pinned source unavailable')
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'duct-tape/src').mkdir(parents=True);(p/'duct-tape/src/thread.c').write_bytes(base.read_bytes())
   subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',d,'-i',str(ROOT/'native/patches/darlingserver-thread-policy-get.patch')],check=True,capture_output=True)
   s=(p/'duct-tape/src/thread.c').read_text();s=s[s.index('kern_return_t thread_policy_get('):s.index('\nkern_return_t thread_policy_set(')]
   pre='''
#include <assert.h>
#include <stdio.h>
typedef int kern_return_t,thread_policy_flavor_t,boolean_t;typedef int* thread_policy_t;typedef unsigned mach_msg_type_number_t;
struct thread {int active;};typedef struct thread* thread_t;
#define KERN_SUCCESS 0
#define KERN_INVALID_ARGUMENT 4
#define KERN_TERMINATED 37
#define KERN_NOT_SUPPORTED 46
#define TRUE 1
#define THREAD_EXTENDED_POLICY 1
#define THREAD_TIME_CONSTRAINT_POLICY 2
#define THREAD_PRECEDENCE_POLICY 3
#define THREAD_AFFINITY_POLICY 4
#define THREAD_POLICY_STATE 6
#define THREAD_LATENCY_QOS_POLICY 7
#define THREAD_THROUGHPUT_QOS_POLICY 8
#define THREAD_QOS_POLICY 9
#define THREAD_EXTENDED_POLICY_COUNT 1
#define THREAD_TIME_CONSTRAINT_POLICY_COUNT 4
#define THREAD_PRECEDENCE_POLICY_COUNT 1
#define THREAD_POLICY_STATE_COUNT 16
#define THREAD_LATENCY_QOS_POLICY_COUNT 1
#define THREAD_THROUGHPUT_QOS_POLICY_COUNT 1
#define THREAD_QOS_POLICY_COUNT 2
#define THREAD_QOS_UNSPECIFIED 0
#define LATENCY_QOS_TIER_UNSPECIFIED 0
#define THROUGHPUT_QOS_TIER_UNSPECIFIED 0
typedef struct {int timeshare;}* thread_extended_policy_t;
typedef struct {int importance;}* thread_precedence_policy_t;
typedef struct {int qos_tier,tier_importance;}* thread_qos_policy_t;
typedef struct {int thread_latency_qos_tier;}* thread_latency_qos_policy_t;
typedef struct {int thread_throughput_qos_tier;}* thread_throughput_qos_policy_t;
static int locks;
#define thread_mtx_lock(t) (++locks)
#define thread_mtx_unlock(t) (--locks)
#define dtape_log_warning(...) ((void)0)
static struct thread live={1};
'''
   probe=(ROOT/'tools/thread_policy_get_probe.c').read_text();probe=probe[probe.index('int main(void)'):]
   # Same client assertions with local Mach substitutes; verifies real function.
   shim='''
static thread_t mach_thread_self(void){return &live;}
static int mach_task_self_;
static int mach_port_deallocate(int a,thread_t t){return 0;}
static int thread_info(thread_t t,int f,int*o,unsigned*n){assert(locks==0);return 0;}
typedef thread_t port_t;
'''
   extra='''
int main(void) {int out=123,d=1;unsigned n=1;struct thread dead={0};
assert(thread_policy_get(0,1,&out,&n,&d)==4);
assert(thread_policy_get(&live,1,0,&n,&d)==4);
assert(thread_policy_get(&live,1,&out,0,&d)==4);
assert(thread_policy_get(&live,1,&out,&n,0)==4);
assert(thread_policy_get(&dead,1,&out,&n,&d)==37);
assert(out==123 && locks==0);return exercise();}
'''
   (p/'test.c').write_text(pre+s+shim+probe.replace('int main(void)','int exercise(void)')+extra)
   subprocess.run(['cc','-std=c11','-fsanitize=undefined',str(p/'test.c'),'-o',str(p/'test')],check=True,capture_output=True)
   subprocess.run([str(p/'test')],check=True,capture_output=True)
