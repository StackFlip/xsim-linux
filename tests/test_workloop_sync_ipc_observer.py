"""Rule-10 fixture for the actual adapter workloop tuple observer."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix

ROOT = Path(__file__).resolve().parents[1]


class WorkloopSyncIpcObserverTests(unittest.TestCase):
    def test_request_tuple_through_signals_and_fault(self):
        self.run_fixture(False)

    def test_timeout_interrupt_detaches(self):
        self.run_fixture(True)

    def test_normal_exit_preserves_completed_returns(self):
        self.run_fixture(False, normal_exit=True)

    def test_follow_success_until_refusal_keeps_bounded_recent_requests(self):
        self.run_fixture(False, follow_refusal=True)

    def test_record_only_reads_refusal_record_at_fault(self):
        # No breakpoint is set; the observer survives SIGRTMIN+1 and int3,
        # then reads the adapter's fixed 184-byte record at the fault.
        prefix = observer_prefix()
        local = not prefix
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='sync-record-observer-') as tmp:
            directory = Path(tmp).resolve()
            source, binary, ready, go = [directory / name for name in ('fixture.c', 'fixture', 'ready', 'go')]
            source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
#include "workloop_sync_ipc_refusal.h"
struct xsim_sync_ipc_refusal xsim_workloop_sync_ipc_refusal;
static volatile sig_atomic_t handled;
static void handler(int signal) {(void)signal;handled++;}
int main(int argc,char **argv) {
    (void)argc;prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);
    FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
    while(access(argv[2],F_OK))usleep(1000);
    raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
    struct xsim_sync_ipc_refusal *r=&xsim_workloop_sync_ipc_refusal;
    *r=(struct xsim_sync_ipc_refusal){.magic=XSIM_SYNC_IPC_REFUSAL_MAGIC,.version=1,.count=3,.branch=6,.error=45,
        .current=0x3303,.loop_id=0x1234,.ident=0xbc2f,.flags=9,.fflags=0x80000100U,.servicer=0x3303,.active=1,
        .validation=45,.backend=45,.port_state=0x10400040000ULL,.inspect={0,0,7,0},.current_tid=77,
        .current_priority=1,.servicer_tid=77,.servicer_priority=1,.base_nice=12,.realtime_sec=1792592118};
    printf("handled=%d survived_int3=1 recorded=1\n",handled);fflush(stdout);
    __asm__ volatile("ud2");return 0;
}
''')
            subprocess.run(['gcc', '-g', '-O0', '-static', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'native'),
                            str(source), '-o', str(binary)], check=True)
            symbols = subprocess.check_output(['nm', str(binary)], text=True).splitlines()
            address = next(int(line.split()[0], 16) for line in symbols if line.endswith(' xsim_workloop_sync_ipc_refusal'))
            script = directory / 'observe.gdb'
            config = {'entry': None, 'record_address': address}
            script.write_text((ROOT / 'tools/workloop_sync_ipc_observer.gdb.in').read_text().replace(
                'OBSERVER_CONFIG', repr(config)))
            target = subprocess.Popen([*prefix, str(binary), str(ready), str(go)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                debugger_prefix = observer_prefix(environment={'XSIM_SYNC_LOOP_GO': str(go)})
                observed = subprocess.run([*debugger_prefix, 'gdb', '-q', '-nx', '-batch', '-p', ready.read_text(), '-x', str(script)],
                                          capture_output=True, text=True, env=dict(os.environ, XSIM_SYNC_LOOP_GO=str(go)), timeout=15)
                self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                stdout, stderr = target.communicate(timeout=5)
                rows = [json.loads(line.removeprefix('XSIM_SYNC_LOOP_RESULT ')) for line in observed.stdout.splitlines()
                        if line.startswith('XSIM_SYNC_LOOP_RESULT ')]
                self.assertEqual(len(rows), 1, observed.stdout + observed.stderr)
                row = rows[0]
                self.assertEqual((row['outcome'], row['signal'], row['detached'], row['request_count']), ('fault-observed', 4, True, 0))
                self.assertEqual(row['observations'], [])
                record = row['refusal_record']
                self.assertEqual(record['address'], address)
                self.assertEqual(len(bytes.fromhex(record['bytes'])), 184)
                fields = record['fields']
                self.assertEqual((fields['magic'], fields['count'], fields['branch'], fields['error'], fields['ident'],
                                  fields['flags'], fields['fflags'], fields['backend'], fields['port_state'],
                                  fields['inspect_inheritor'], fields['servicer_tid'], fields['servicer_priority'],
                                  fields['base_nice'], fields['realtime_sec']),
                                 (0x31637973, 3, 6, 45, 0xbc2f, 9, 0x80000100, 45, 0x10400040000, 7, 77, 1, 12, 1792592118))
                self.assertIn('handled=2 survived_int3=1 recorded=1', stdout, stderr)
                self.assertEqual(target.returncode, -signal.SIGILL if local else 128 + signal.SIGILL)
            finally:
                if target.poll() is None:
                    if not local and ready.exists():
                        subprocess.run([*prefix, 'kill', '-KILL', ready.read_text()], capture_output=True)
                    target.kill()
                    target.communicate()
                target.stdout.close()
                target.stderr.close()

    def run_fixture(self, bounded, normal_exit=False, follow_refusal=False):
        prefix = observer_prefix()
        local = not prefix
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='sync-loop-observer-') as tmp:
            directory = Path(tmp).resolve()
            source, binary, ready, go = [directory / name for name in ('fixture.c', 'fixture', 'ready', 'go')]
            source.write_text(r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) {(void)signal;handled++;}
struct event {uint64_t ident;int16_t filter;uint16_t flags;int32_t qos;uint64_t udata;uint32_t fflags,xflags;int64_t data;uint64_t ext[4];};
struct note {int used,signalled,waiting,vanish_requested,detached,disabled,deferred;uint32_t wake;struct event event;};
struct loop {uint64_t id;int descriptor,error,stopping,active,request_pending;uint32_t wake,owner,servicer,references,callbacks;int ctl_retained,sched_priority;struct note notes[64];};
__attribute__((noinline)) int workloop_change(struct loop *loop,struct event *event) {
    __asm__ volatile("" : : "r"(loop), "r"(event) : "memory");
    if(event->data){loop->notes[0].used=1;loop->notes[0].event=*event;return 0;}
    return 45;
}
int main(int argc,char **argv) {
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);
    unsigned char pthread[0x100]={0};*(uint32_t *)(pthread+0xf8)=0x3303;
    void *gs[1]={pthread};if(syscall(SYS_arch_prctl,0x1001,gs))return 19;
    FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
    while(access(argv[2],F_OK))usleep(1000);
    raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
    uint64_t value=0x1234567890;
    struct loop loop={.id=0x1234,.descriptor=7,.active=1,.request_pending=2,.wake=0x103,.owner=0x203,.servicer=0x303,.references=4,.callbacks=5,.ctl_retained=1,.sched_priority=63};
    struct event event={.ident=0xe6a0f,.filter=-17,.flags=9,.udata=0x5678,.fflags=1};
    workloop_change(&loop,&event);
    event.fflags=0x80000100;event.ext[1]=(uintptr_t)&value;event.ext[2]=UINT64_MAX;event.ext[3]=value;
    int follow=argc>3 && !strcmp(argv[3],"follow");
    event.data=follow?1:0;int result=workloop_change(&loop,&event);
    event.data=follow?0:1;int passed=workloop_change(&loop,&event);
    printf("handled=%d survived_int3=1 result=%d passed=%d\n",handled,result,passed);fflush(stdout);
    if(argc>3 && !strcmp(argv[3],"exit"))return 0;
    if(argc>3)sleep(3);
    __asm__ volatile("movl $1, 0" ::: "memory");return 0;
}
''')
            subprocess.run(['gcc', '-g', '-O0', '-static', '-Wall', '-Wextra', '-Werror', str(source), '-o', str(binary)], check=True)
            script = directory / 'observe.gdb'
            config = {'entry': '*workloop_change', 'max_observations': 2}
            if follow_refusal:
                config.update(stop_after_result=45, max_observations=1, max_total_requests=4)
            script.write_text((ROOT / 'tools/workloop_sync_ipc_observer.gdb.in').read_text().replace(
                'OBSERVER_CONFIG', repr(config)))
            target = subprocess.Popen([*prefix, str(binary), str(ready), str(go), *(['follow'] if follow_refusal else ['exit'] if normal_exit else ['bounded'] if bounded else [])],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                debugger_prefix = observer_prefix(environment={'XSIM_SYNC_LOOP_GO': str(go)})
                bound = ['timeout', '--signal=INT', '--kill-after=3', '1'] if bounded else []
                observed = subprocess.run([*debugger_prefix, *bound, 'gdb', '-q', '-nx', '-batch', '-p', ready.read_text(), '-x', str(script)],
                                          capture_output=True, text=True, env=dict(os.environ, XSIM_SYNC_LOOP_GO=str(go)), timeout=15)
                self.assertEqual(observed.returncode, 124 if bounded else 0, observed.stdout + observed.stderr)
                stdout, stderr = target.communicate(timeout=5)
                rows = [json.loads(line.removeprefix('XSIM_SYNC_LOOP_RESULT ')) for line in observed.stdout.splitlines()
                        if line.startswith('XSIM_SYNC_LOOP_RESULT ')]
                self.assertEqual(len(rows), 1, observed.stdout + observed.stderr)
                row = rows[0]
                self.assertEqual(row['outcome'], 'inferior-exited' if normal_exit else 'bounded-interrupt' if bounded else 'fault-observed')
                self.assertEqual(row['detached'], not normal_exit)
                self.assertEqual(row['signal'], None if normal_exit else 2 if bounded else 11)
                if not normal_exit:
                    self.assertIn(str(binary), row['final_maps'])
                if follow_refusal:
                    returns = [json.loads(line.removeprefix('XSIM_SYNC_LOOP_RETURN ')) for line in observed.stdout.splitlines()
                               if line.startswith('XSIM_SYNC_LOOP_RETURN ')]
                    self.assertEqual([item['result'] for item in returns], [0, 45])
                    self.assertEqual(row['request_count'], 2)
                    self.assertEqual(len(row['observations']), 1)
                    self.assertEqual(row['observations'][0]['result'], 45)
                    self.assertGreater(row['observations'][0]['caller_return_address'], 0)
                    self.assertTrue(row['observations'][0]['caller_frame_chain'])
                    self.assertTrue(row['observations'][0]['debounce']['matches'])
                    self.assertIn('handled=2 survived_int3=1 result=0 passed=45', stdout, stderr)
                    self.assertEqual(target.returncode, -signal.SIGSEGV if local else 128 + signal.SIGSEGV)
                    return
                self.assertEqual(len(row['observations']), 2, observed.stdout)
                self.assertEqual([r['result'] for r in row['observations']], [45, 0])
                self.assertEqual(row['observations'][0]['retained_sync_notes'], [])
                self.assertEqual(row['observations'][1]['retained_sync_notes'], [dict(ident=0xe6a0f, flags=9, fflags=0x80000100)])
                request = row['observations'][0]
                self.assertEqual(request['loop'], dict(id=0x1234,descriptor=7,error=0,stopping=0,active=1,request_pending=2,
                                                      wake=0x103,owner=0x203,servicer=0x303,references=4,callbacks=5,
                                                      ctl_retained=1,sched_priority=63))
                self.assertEqual(request['event']['ident'], 0xe6a0f)
                self.assertEqual(request['event']['fflags'], 0x80000100)
                self.assertEqual(len(bytes.fromhex(request['event_bytes'])), 72)
                self.assertEqual(request['debounce']['actual'], 0x1234567890)
                self.assertTrue(request['debounce']['matches'])
                self.assertEqual(request['pthread']['mach_thread'], 0x3303)
                self.assertEqual(request['thread'][0], target.pid if local else int(ready.read_text()))
                self.assertIn('handled=2 survived_int3=1 result=45', stdout, stderr)
                self.assertEqual(target.returncode, 0 if normal_exit else -signal.SIGSEGV if local else 128 + signal.SIGSEGV)
            finally:
                if target.poll() is None:
                    if not local and ready.exists():
                        subprocess.run([*prefix, 'kill', '-KILL', ready.read_text()], capture_output=True)
                    target.kill()
                    target.communicate()
                target.stdout.close()
                target.stderr.close()
