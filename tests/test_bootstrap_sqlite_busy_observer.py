"""Offline host qualification of the exact busy observer and wrapper."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from tools.bootstrap_sqlite_busy_observer import default_config, identity, render_gdb


ROOT = Path(__file__).resolve().parents[1]
DEVELOPMENT = Path('/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-lock-20261024-r36/incomplete-db-correction')
SOURCE = r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <sys/syscall.h>
#include <sys/mman.h>
#include <asm/prctl.h>
#include <pthread.h>
static unsigned char db[0x318], entry[64], btree[32], shared[32];
unsigned char pager[256], file[192], inode[112], methods[80];
static unsigned char fake_pthread[0x500], queue[128];
volatile int fixture_errno, mode, handled;
struct darwinflock {int64_t start,len;int32_t pid;int16_t type,whence;};
static void handler(int sig){handled++;}
static void pointer(void *base,int offset,void *value){memcpy((char*)base+offset,&value,8);}
static void integer(void *base,int offset,int value){memcpy((char*)base+offset,&value,4);}
__attribute__((noinline)) int fixture_error(void){return fixture_errno;}
__attribute__((noinline)) void fixture_getter(void){__asm__ volatile("nop");}
__attribute__((noinline)) void fixture_setter(void){__asm__ volatile("nop");}
void *getter_binding=fixture_getter, *setter_binding=fixture_setter;
extern long fixture_legacy_call(int,int,void*);
__attribute__((noinline)) int fixture_fcntl(int fd,int command,struct darwinflock *d){
 struct flock lock={.l_type=F_RDLCK,.l_whence=SEEK_SET,.l_start=d->start,.l_len=d->len};
 if(command==90){fixture_errno=22;return -1;}
 long r=fixture_legacy_call(fd,F_SETLK,&lock);
 if(r<0){fixture_errno=-r;return -1;}fixture_errno=0;return r;
}
void *fcntl_binding=fixture_fcntl, *errno_binding=fixture_error;
__attribute__((noinline)) int fixture_unix_file(void *f,struct darwinflock *l){
 int fd;memcpy(&fd,(char*)f+0x18,4);return fixture_fcntl(fd,mode==7?90:8,l);
}
__attribute__((noinline)) int fixture_xlock(void *f,int level){
 if(*((unsigned char*)f+0x1c)>=level)return 0;
 if(mode==2)return 5;
 struct darwinflock l={.start=1073741824,.len=1,.type=1,.whence=0};
 return fixture_unix_file(f,&l)==-1?5:0;
}
__attribute__((noinline)) int fixture_busy(void *connection,int count){
 if(mode==3)while(1)usleep(10000);
 if(mode==4)*(volatile int*)0=1;
 if(mode==12)syscall(SYS_exit,0);
 return 1;
}
extern int fixture_prepare(void*,char*);
__asm__(".text\n.global fixture_legacy_call\nfixture_legacy_call:\n"
 "push %rbp\nmov %rsp,%rbp\nsub $16,%rsp\nmovl $0xfeedbeef,4(%rsp)\nmovl $72,(%rsp)\n"
 ".global fixture_kernel_call\nfixture_kernel_call:\ncall fixture_linux_syscall\n"
 ".global fixture_kernel_return\nfixture_kernel_return:\nadd $16,%rsp\npop %rbp\nret\n"
 ".global fixture_linux_syscall\nfixture_linux_syscall:\nmov 8(%rsp),%eax\nmov %rcx,%r10\n"
 ".global fixture_syscall\nfixture_syscall:\nsyscall\n"
 ".global fixture_syscall_return\nfixture_syscall_return:\nret\n"
 ".global fixture_prepare\nfixture_prepare:\n"
 "push %rbp\nmov %rsp,%rbp\npush %rbx\nsub $0x208,%rsp\n"
 "mov %rdi,-0x30(%rbp)\nmov %rdi,-0x1e8(%rbp)\nmov %rsi,-0x38(%rbp)\n"
 "lea pager(%rip),%rbx\ncall fixture_btree\n"
 ".global fixture_prepare_return\nfixture_prepare_return:\n"
 "add $0x208,%rsp\npop %rbx\npop %rbp\nret\n"
 ".global fixture_btree\nfixture_btree:\n"
 "push %rbp\nmov %rsp,%rbp\npush %r14\npush %rbx\n"
 "mov %rdi,%rbx\nxor %esi,%esi\ncall fixture_busy\n"
 ".global fixture_busy_return\nfixture_busy_return:\n"
 "lea pager(%rip),%rbx\nlea file(%rip),%rdi\nlea methods(%rip),%rax\nmov $1,%esi\n"
 ".global fixture_pager_call\nfixture_pager_call:\ncall *0x38(%rax)\n"
 ".global fixture_pager_return\nfixture_pager_return:\n"
 "pop %rbx\npop %r14\npop %rbp\nret\n"
 ".global fixture_sql\nfixture_sql:\n.asciz \"PRAGMA journal_mode=WAL;\"\n");
extern char fixture_sql[];
static void *worker(void *arg){fixture_prepare(db,fixture_sql);return 0;}
int main(int argc,char **argv){
 struct rlimit no_core={0,0};setrlimit(RLIMIT_CORE,&no_core);
 alarm(30);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 mode=atoi(argv[4]);int fd=open(argv[3],O_CREAT|O_RDWR,0600);
 if(fd<0)return 70;
 int child=-1, pipefd[2]={-1,-1};
 if(mode==1){
  int ready[2];pipe(ready);pipe(pipefd);child=fork();
  if(!child){close(ready[0]);close(pipefd[1]);
   struct flock l={.l_type=F_WRLCK,.l_whence=SEEK_SET,.l_start=1073741824,.l_len=1};
   if(fcntl(fd,F_SETLK,&l))_exit(71);write(ready[1],"r",1);close(ready[1]);
   char c;read(pipefd[0],&c,1);_exit(0);
  }
  close(ready[1]);close(pipefd[0]);char c;if(read(ready[0],&c,1)!=1)return 72;close(ready[0]);
 }
 pointer(db,0x20,entry);integer(db,0x28,1);
 pointer(db,0x298,fixture_busy);pointer(db,0x2a0,db);pointer(db,0x2a8,db);integer(db,0x2b0,0);
 pointer(entry,0,"main");pointer(entry,8,btree);pointer(btree,8,shared);
 pointer(shared,0,pager);pointer(shared,8,db);pointer(pager,0x48,file);pointer(file,0,methods);
 pointer(file,0x10,inode);integer(file,0x18,fd);integer(inode,0x58,-1);
 pointer(methods,0x38,fixture_xlock);
 void *gs=fake_pthread+0xe0;
 pointer(gs,0,fake_pthread);pointer(gs,8,(void*)&fixture_errno);integer(gs,0x18,12340);
 pointer(gs,0xa0,queue);pointer(queue,0x48,"com.apple.baseboard.sqlite.database");
 if(syscall(SYS_arch_prctl,ARCH_SET_GS,gs))return 73;
 if(mode==6)pointer(db,0x2a0,entry);
 if(mode==8)pointer(db,0x2a8,entry);
 if(mode==9)pointer(shared,8,entry);
 if(mode==10)pointer(queue,0x48,"wrong.queue");
 if(mode==11)pointer(gs,0,fake_pthread+8);
 if(mode==14){pointer(file,0x10,0);file[0x1c]=1;}
 if(mode==15)pointer(file,0x10,(void*)0x1000);
 if(mode==16)pointer(btree,8,0);
 if(mode==17)pointer(methods,0x38,fixture_busy);
 if(mode==18)pointer(queue,0x48,(void*)0x1000);
 if(mode==19)pointer(btree,8,(void*)0x1000);
 if(mode==20)pointer(shared,0,0);
 if(mode==21)pointer(pager,0x48,0);
 if(mode==22)pointer(file,0,0);
 if(mode==23){memcpy(entry+32,entry,32);integer(db,0x28,2);}
 if(mode==24){
  long page=sysconf(_SC_PAGESIZE);
  char *pages=mmap(0,2*page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  if(pages==MAP_FAILED)return 74;
  char *slots=pages+page-32;
  memcpy(slots,entry,32);memcpy(slots+32,entry,32);
  pointer(db,0x20,slots);integer(db,0x28,2);
  if(munmap(pages+page,page))return 75;
 }
 FILE *r=fopen(argv[1],"w");fprintf(r,"%d %d %d",getpid(),fd,child);fclose(r);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 if(mode==5)while(1)usleep(10000);
 int result=0;
 if(mode==12){pthread_t thread;pthread_create(&thread,0,worker,0);pthread_join(thread,0);}
 else result=fixture_prepare(db,mode==13?strdup(fixture_sql):fixture_sql);
 if(child>0){close(pipefd[1]);waitpid(child,0,0);}
 printf("handled=%d lockret=%d errno=%d\n",handled,result,fixture_errno);fflush(stdout);
 *(volatile int*)0=1;return 0;
}
'''


class BusyObserverTests(unittest.TestCase):
    def test_script_is_self_contained_and_hardware_only(self):
        script = render_gdb(default_config())
        self.assertIn('gdb.BP_HARDWARE_BREAKPOINT', script)
        self.assertNotIn('gdb.BP_BREAKPOINT', script)
        self.assertNotIn("gdb.execute('call", script)
        self.assertIn('set auto-load off', script)

    def test_successful_actual_lock_and_fault(self):
        self.qualify(0)

    def test_actual_conflicting_lock_and_authenticated_holder(self):
        self.qualify(1)

    def test_internal_refusal_without_fcntl(self):
        self.qualify(2)

    def test_busy_then_timeout_detach(self):
        self.qualify(3)

    def test_busy_then_fault_delivery(self):
        self.qualify(4)

    def test_no_busy_timeout_remains_unknown(self):
        self.qualify(5)

    def test_bad_busy_context_rejected_and_detached(self):
        self.qualify(6)

    def test_darwin_refusal_without_linux_request(self):
        self.qualify(7)

    def test_bad_auxiliary_context_rejected(self):
        self.qualify(8)

    def test_bad_shared_database_rejected(self):
        self.qualify(9)

    def test_wrong_current_queue_rejected(self):
        self.qualify(10)

    def test_bad_pthread_tsd_identity_rejected(self):
        self.qualify(11)

    def test_selected_worker_exit_aborts_observation(self):
        self.qualify(12)

    def test_heap_sql_without_immutable_mapping_rejected(self):
        self.qualify(13)

    def test_null_inode_preserves_fields_without_dereference(self):
        self.qualify(14)

    def test_inode_read_failure_retains_partial_chain(self):
        self.qualify(15)

    def test_null_shared_retains_pointer_and_queue(self):
        self.qualify(16)

    def test_wrong_file_methods_rejected_before_unix_decode(self):
        self.qualify(17)

    def test_queue_read_failure_retains_identity(self):
        self.qualify(18)

    def test_shared_read_failure_retains_pointer(self):
        self.qualify(19)

    def test_null_pager_retains_shared_fields(self):
        self.qualify(20)

    def test_null_file_retains_pager_fields(self):
        self.qualify(21)

    def test_null_methods_retains_file_bytes(self):
        self.qualify(22)

    def test_ambiguous_main_pager_rejected(self):
        self.qualify(23)

    def test_unreadable_second_candidate_blocks_unique_join(self):
        self.qualify(24)

    def qualify(self, mode):
        gdb = os.environ.get('XSIM_BUSY_GDB') or shutil.which('gdb')
        if not gdb:
            self.skipTest('host GDB missing; set XSIM_BUSY_GDB for qualification')
        base = Path(os.environ.get('XSIM_BUSY_QUALIFICATION_ROOT', str(DEVELOPMENT)))
        base.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix='case-%d-' % mode, dir=base))
        source, binary, ready, go = [directory / name for name in ('fixture.c', 'fixture', 'ready', 'go')]
        source.write_text(SOURCE)
        commands = []

        def record(label, command):
            tick, wall = time.monotonic(), time.time()
            result = subprocess.run(command, capture_output=True, text=True, timeout=40)
            (directory / (label + '.stdout')).write_text(result.stdout)
            (directory / (label + '.stderr')).write_text(result.stderr)
            commands.append(dict(command=command, exit_code=result.returncode,
                                 started_unix_time=wall, elapsed_seconds=time.monotonic() - tick,
                                 stdout_sha256=hashlib.sha256(result.stdout.encode()).hexdigest(),
                                 stderr_sha256=hashlib.sha256(result.stderr.encode()).hexdigest()))
            (directory / 'commands.json').write_text(json.dumps(commands, indent=2))
            return result

        built = record('compile', ['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                                   '-o', str(binary), str(source)])
        self.assertEqual(built.returncode, 0, built.stderr)
        nm = record('symbols', ['nm', str(binary)])
        symbols = {line.split()[-1]: int(line.split()[0], 16) for line in nm.stdout.splitlines()
                   if len(line.split()) == 3}
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        config = default_config()
        image = dict(suffix=str(binary), path=str(binary), sha256=digest, text_vm=0x400000, fat_offset=0)
        config.update(images={key: image for key in ['sqlite', 'kernel', 'original', 'sql', 'dispatch', 'pthread']},
                      sites={key: symbols[value] for key, value in dict(
                          busy='fixture_busy', pager_call='fixture_pager_call', pager_return='fixture_pager_return',
                          unix_file='fixture_unix_file', fcntl='fixture_fcntl',
                          kernel_call='fixture_kernel_call', kernel_return='fixture_kernel_return',
                          syscall='fixture_syscall', syscall_return='fixture_syscall_return').items()},
                      guards=dict(sqlite=[symbols['fixture_prepare'], symbols['fixture_btree']], kernel=[]),
                      busy_returns=[symbols['fixture_busy_return']],
                      prepare_range=[symbols['fixture_prepare_return'], symbols['fixture_prepare_return'] + 1],
                      expected_xlock_vm=symbols['fixture_xlock'], fcntl_got_vm=symbols['fcntl_binding'],
                      errno_got_vm=symbols['errno_binding'], errno_vm=symbols['fixture_error'],
                      dispatch_bindings=dict(getter_got=symbols['getter_binding'], setter_got=symbols['setter_binding'],
                                             getter_vm=symbols['fixture_getter'], setter_vm=symbols['fixture_setter']),
                      qualification_only=True, fixture_errno=symbols['fixture_errno'],
                      database_suffix='/applicationState.db')
        config_path = directory / 'config.json'
        config_path.write_text(json.dumps(config, indent=2))
        output = directory / 'capture'
        with (directory / 'fixture.stdout').open('w') as stdout, (directory / 'fixture.stderr').open('w') as stderr:
            fixture = subprocess.Popen([str(binary), str(ready), str(go), str(directory / 'applicationState.db'), str(mode)],
                                       stdout=stdout, stderr=stderr, start_new_session=True)
        wrapper = None
        try:
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            process_identity = identity(fixture.pid)
            seconds = 3 if mode in (3, 5) else 10
            command = [sys.executable, '-I', '-B', str(ROOT / 'tools/bootstrap_sqlite_busy_observer.py'),
                       str(fixture.pid), process_identity['starttime'], str(output), str(seconds),
                       '--config', str(config_path), '--gdb', str(gdb)]
            tick = time.monotonic()
            with (directory / 'wrapper.stdout').open('w') as stdout, (directory / 'wrapper.stderr').open('w') as stderr:
                wrapper = subprocess.Popen(command, stdout=stdout, stderr=stderr)
            deadline = time.monotonic() + 5
            while not Path(str(output) + '.armed.json').exists() and wrapper.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(Path(str(output) + '.armed.json').exists(), (directory / 'wrapper.stderr').read_text() +
                            (Path(str(output) + '.stdout').read_text() if Path(str(output) + '.stdout').exists() else ''))
            go.touch()
            code = wrapper.wait(timeout=seconds + 15)
            commands.append(dict(command=command, exit_code=code, elapsed_seconds=time.monotonic() - tick))
            (directory / 'commands.json').write_text(json.dumps(commands, indent=2))
            receipt = json.loads(Path(str(output) + '.receipt.json').read_text())
            result = json.loads(Path(str(output) + '.result.json').read_text())
            qualification = dict(mode=mode, wrapper_exit_code=code, receipt=receipt,
                                 result_outcome=result['outcome'], image_sha256=digest,
                                 observer_sha256=hashlib.sha256((ROOT / 'tools/bootstrap_sqlite_busy_observer.py').read_bytes()).hexdigest(),
                                 script_sha256=receipt['script_sha256'])
            (directory / 'qualification.json').write_text(json.dumps(qualification, indent=2))
            rejected = (6, 8, 9, 10, 11, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24)
            self.assertEqual(code, 1 if mode in rejected else 0, result.get('error', result['outcome']))
            self.assertTrue(receipt.get('target_exited') or receipt.get('same_generation') and receipt.get('detached'))
            self.assertEqual(sum(s['signal'] == 'SIGTRAP' for s in result['signals']), 1)
            names = [event['name'] for event in result['events']]
            if mode in (0, 1, 2, 7, 14):
                self.assertEqual(result['outcome'], 'current-xlock-return-observed')
                self.assertEqual(names[0:2], ['busy', 'pager-call'])
                self.assertEqual(names[-1], 'pager-return')
                self.assertIn('unix-lock-entry', names)
                busy = result['events'][0]
                self.assertEqual(busy['prepare'][0]['sql'], 'PRAGMA journal_mode=WAL;')
                self.assertEqual(busy['queue_identity']['mach_name'], 12340)
                self.assertEqual(busy['queue_identity']['label'], 'com.apple.baseboard.sqlite.database')
                self.assertTrue(busy['same_stop_snapshot']['census_matches'])
                self.assertEqual(result['events'][-1]['signed_eax'], 0 if mode in (0, 14) else 5)
                if mode == 14:
                    file = busy['selected_database']['file']
                    self.assertEqual(file['inode_address'], 0)
                    self.assertEqual(file['inode_state'], 'null')
                    self.assertIsNone(file['lock_fd'])
                    self.assertEqual(file['lock_state'], 1)
                    self.assertNotIn('inode_bytes', file)
                    self.assertFalse(any(read['address'] == 0x58 for read in file['reads']))
                if mode in (2, 14):
                    self.assertNotIn('fcntl-entry', names)
                    self.assertNotIn('unix-file', names)
                else:
                    entry = next(e for e in result['events'] if e['name'] == 'fcntl-entry')
                    returned = next(e for e in result['events'] if e['name'] == 'fcntl-return')
                    self.assertEqual(entry['flock']['start'], 1073741824)
                    self.assertEqual(entry['flock']['length'], 1)
                    self.assertEqual(returned['signed_eax'], -1 if mode in (1, 7) else 0)
                    if mode == 7:
                        self.assertNotIn('linux-syscall', names)
                        self.assertEqual(returned['signed_eax'], -1)
                        self.assertEqual(returned['errno_after']['value'], 22)
                    else:
                        self.assertIn('linux-syscall', names)
                        linux_return = next(e for e in result['events'] if e['name'] == 'linux-syscall-return')
                        self.assertEqual(linux_return['raw_signed_rax'], -11 if mode == 1 else 0)
                        linux_call = next(e for e in result['events'] if e['name'] == 'kernel-call')
                        self.assertEqual(linux_call['stack_slot_bytes'], '48000000efbeedfe')
                    if mode == 1:
                        self.assertIn(returned['errno_after']['value'], (11, 13))
                        holders = busy['locks']['matching_rows']
                        self.assertTrue(any(h.get('fds') and h['pid'] == int(ready.read_text().split()[2]) for h in holders), holders)
            elif mode in (3, 5):
                self.assertEqual(result['outcome'], 'bounded-timeout')
                self.assertEqual(names, ['busy'] if mode == 3 else [])
                self.assertEqual(identity(fixture.pid)['tracer_pid'], 0)
            elif mode == 4:
                self.assertEqual(result['outcome'], 'fault-observed')
                self.assertEqual(result['detach_signal'], 'SIGSEGV')
            elif mode == 12:
                self.assertEqual(result['outcome'], 'selected-worker-exited')
                self.assertIn('selected_worker_exit', result)
            else:
                self.assertEqual(result['outcome'], 'observer-error')
                self.assertFalse(Path(str(output) + '.busy-ready.json').exists())
                busy = result['events'][0]
                self.assertIn('queue_identity', busy)
                partial_path = Path(str(output) + '.busy-partial.json')
                self.assertEqual(json.loads(partial_path.read_text()), busy)
                self.assertEqual(receipt['hashes']['.busy-partial.json'],
                                 hashlib.sha256(partial_path.read_bytes()).hexdigest())
                if mode in (15, 16, 17, 18, 19, 20, 21, 22, 23, 24):
                    self.assertEqual(busy['worker']['lwp'], fixture.pid)
                    self.assertEqual(busy['queue_identity']['mach_name'], 12340)
                    if mode == 18:
                        self.assertEqual(busy['queue_identity']['label_pointer'], 0x1000)
                        self.assertIn('error', busy['queue_identity']['reads'][-1])
                    else:
                        self.assertEqual(busy['queue_identity']['label'], 'com.apple.baseboard.sqlite.database')
                        main = busy['connection']['databases'][0]
                        self.assertIn('shared', main)
                        if mode in (16, 19):
                            self.assertEqual(main['shared'], 0 if mode == 16 else 0x1000)
                            self.assertNotIn('pager', main)
                            self.assertIn('btree_bytes', main)
                        elif mode == 20:
                            self.assertEqual(main['pager'], 0)
                            self.assertIn('shared_db', main)
                            self.assertIn('shared_bytes', main)
                        elif mode == 21:
                            self.assertEqual(main['file_pointer'], 0)
                            self.assertIn('pager_bytes', main)
                            self.assertEqual(main['file']['address'], 0)
                        elif mode == 23:
                            self.assertEqual(busy['pager_candidate_indexes'], [0, 1])
                            self.assertEqual(len(busy['connection']['databases']), 2)
                            self.assertNotIn('selected_database', busy)
                        elif mode == 24:
                            self.assertIn('database enumeration incomplete; unique busy Pager join unproven',
                                          result['error'])
                            self.assertEqual(busy['pager_candidate_indexes'], [0])
                            self.assertEqual(busy['incomplete_database_indexes'], [1])
                            databases = busy['connection']['databases']
                            self.assertEqual(len(databases), 2)
                            self.assertNotIn('error', databases[0])
                            failed = databases[1]
                            self.assertIn('MemoryError', failed['error'])
                            self.assertEqual(failed['slot'], main['slot'] + 32)
                            self.assertEqual(failed['reads'][0]['size'], 32)
                            self.assertEqual(failed['reads'][0]['address'], failed['slot'])
                            self.assertIn('error', failed['reads'][0])
                            self.assertNotIn('bytes', failed['reads'][0])
                            self.assertNotIn('selected_database', busy)
                            self.assertEqual([site['name'] for site in result['arming']], ['busy'])
                            self.assertEqual(names, ['busy'])
                        else:
                            self.assertIn('pager_bytes', main)
                            self.assertIn('file', main)
                            file = main['file']
                            self.assertIn('bytes', file)
                            if mode == 22:
                                self.assertEqual(file['methods'], 0)
                            else:
                                self.assertIn('methods_bytes', file)
                            if mode == 15:
                                self.assertEqual(file['inode_address'], 0x1000)
                                self.assertEqual(file['inode_state'], 'unreadable')
                                self.assertIn('fd_identity', file)
                                self.assertIn('error', file['reads'][-1])
                            else:
                                self.assertFalse(file['layout_authenticated'])
                                self.assertNotIn('inode_address', file)
                    self.assertEqual(result['unknowns']['backend'], 'UNKNOWN')
            if mode not in (3, 5):
                self.assertEqual(fixture.wait(timeout=5), -signal.SIGSEGV)
            if mode not in (3, 4, 5):
                self.assertIn('handled=2', (directory / 'fixture.stdout').read_text())
            qualification.update(signals=result['signals'], detach_signal=result.get('detach_signal'),
                                 fixture_exit_code_before_cleanup=fixture.poll(),
                                 bounded_timeout=result['outcome'] == 'bounded-timeout')
            qualification['passed'] = True
            (directory / 'qualification.json').write_text(json.dumps(qualification, indent=2))
        finally:
            if wrapper is not None and wrapper.poll() is None:
                wrapper.send_signal(signal.SIGINT)
                try:
                    wrapper.wait(timeout=7)
                except subprocess.TimeoutExpired:
                    wrapper.kill()
                    wrapper.wait()
            if fixture.poll() is None:
                os.killpg(fixture.pid, signal.SIGKILL)
                fixture.wait()
                cleanup_signal = 'SIGKILL'
            else:
                cleanup_signal = None
            qualification_path = directory / 'qualification.json'
            if qualification_path.exists():
                qualification = json.loads(qualification_path.read_text())
                qualification.update(fixture_final_exit_code=fixture.returncode,
                                     fixture_cleanup_signal=cleanup_signal,
                                     fixture_stdout_sha256=hashlib.sha256((directory / 'fixture.stdout').read_bytes()).hexdigest(),
                                     fixture_stderr_sha256=hashlib.sha256((directory / 'fixture.stderr').read_bytes()).hexdigest())
                qualification_path.write_text(json.dumps(qualification, indent=2))


if __name__ == '__main__':
    unittest.main()
