"""Compile the patched production function with synthetic thread state."""
import pathlib
import subprocess
import tempfile
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
class ThreadInfoTests(unittest.TestCase):
 def test_compiled_function(self):
  base=ROOT/'.cache/large/kernel-installd-csidentity-20261107-r1/source/darlingserver/duct-tape/src/thread.c'
  if not base.exists(): self.skipTest('pinned server source unavailable')
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'duct-tape/src').mkdir(parents=True)
   (p/'duct-tape/src/thread.c').write_bytes(base.read_bytes())
   subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',d,'-i',str(ROOT/'native/patches/darlingserver-thread-info-errors.patch')],check=True,capture_output=True)
   s=(p/'duct-tape/src/thread.c').read_text();s=s[s.index('kern_return_t thread_info('):s.index('\nkern_return_t thread_policy(')]
   pre=r'''
#include <assert.h>
#include <string.h>
#include <stdio.h>
typedef int kern_return_t;typedef int thread_flavor_t;typedef int *thread_info_t;typedef unsigned mach_msg_type_number_t;
#define KERN_INVALID_ARGUMENT 4
#define KERN_SUCCESS 0
#define KERN_INVALID_POLICY 28
#define KERN_NOT_SUPPORTED 46
#define THREAD_IDENTIFIER_INFO 4
#define THREAD_BASIC_INFO 3
#define THREAD_EXTENDED_INFO 5
#define THREAD_SCHED_TIMESHARE_INFO 10
#define THREAD_SCHED_RR_INFO 11
#define THREAD_SCHED_FIFO_INFO 12
#define THREAD_IDENTIFIER_INFO_COUNT 6
#define THREAD_BASIC_INFO_COUNT 10
#define THREAD_EXTENDED_INFO_COUNT 28
#define POLICY_TIMESHARE_INFO_COUNT 5
#define POLICY_FIFO_INFO_COUNT 4
#define POLICY_RR_INFO_COUNT 5
#define TH_STATE_RUNNING 1
#define TH_STATE_STOPPED 2
#define TH_STATE_WAITING 3
#define TH_STATE_UNINTERRUPTIBLE 4
typedef struct {unsigned long long thread_id,thread_handle,dispatch_qaddr;} *thread_identifier_info_t;
typedef struct {struct {int seconds,microseconds;} user_time,system_time;int cpu_usage,policy,run_state,flags,suspend_count,sleep_time;} *thread_basic_info_t;
typedef struct {unsigned long long thread_id;int user_stop_count;} *thread_t;
typedef enum {dtape_thread_state_dead,dtape_thread_state_running,dtape_thread_state_stopped,dtape_thread_state_interruptible,dtape_thread_state_uninterruptible} dtape_thread_state_t;
typedef struct {unsigned long long pthread_handle,dispatch_qaddr;int suspension_mutex,waiting_suspended;void *context;} dtape_thread_t;
static dtape_thread_t fixture={99,123,0,0,0};
static dtape_thread_t *dtape_thread_for_xnu_thread(thread_t t){return &fixture;}
static dtape_thread_state_t state(void *p){return dtape_thread_state_running;}
static struct {dtape_thread_state_t (*thread_get_state)(void*);} hooks={state},*dtape_hooks=&hooks;
#define thread_lock(x) ((void)0)
#define thread_unlock(x) ((void)0)
#define dtape_mutex_lock(x) ((void)0)
#define dtape_mutex_unlock(x) ((void)0)
#define dtape_log_warning(...) ((void)0)
#define panic(...) assert(0)
'''
   main=r'''
int main(void){struct {unsigned long long thread_id;int user_stop_count;} t={42,2};int out[64];unsigned n;
int flavors[]={3,4,5,6,10,11,12,999};int expected[]={0,0,46,46,46,46,28,4};
for(int i=0;i<8;i++){memset(out,0x55,sizeof(out));n=64;assert(thread_info((thread_t)&t,flavors[i],out,&n)==expected[i]);if(expected[i])assert(out[0]==0x55555555);if(i!=3&&i!=7){n=0;assert(thread_info((thread_t)&t,flavors[i],out,&n)==4);assert(n==0);}}
n=64;assert(thread_info((thread_t)&t,4,out,&n)==0);thread_identifier_info_t id=(void*)out;assert(n==6&&id->thread_id==42&&id->thread_handle==99&&id->dispatch_qaddr==123);
n=64;assert(thread_info((thread_t)&t,3,out,&n)==0);thread_basic_info_t b=(void*)out;assert(n==10&&b->suspend_count==2&&b->run_state==1);
assert(thread_info(0,4,out,&n)==4);assert(thread_info((thread_t)&t,4,0,&n)==4);assert(thread_info((thread_t)&t,4,out,0)==4);return 0;}
'''
   (p/'t.c').write_text(pre+s+main)
   subprocess.run(['cc','-std=c11',str(p/'t.c'),'-o',str(p/'t')],check=True,capture_output=True)
   subprocess.run([str(p/'t')],check=True)
 def test_runner_cli(self):
  result=subprocess.run(['python3','-m','tools.run_kevent_poke_probe','--help'],cwd=ROOT,capture_output=True,text=True,check=True)
  self.assertIn('--thread-info',result.stdout)
 def test_probe_builds(self):
  with tempfile.TemporaryDirectory() as d:
   subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-Wno-unused-variable','-c',str(ROOT/'tools/thread_info_probe.c'),'-o',d+'/p.o'],check=True,capture_output=True)
