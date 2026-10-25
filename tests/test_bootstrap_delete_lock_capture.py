"""Rule-10 qualification of the r39 hardware fcntl entry/return observer."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from tools.observe_logger_reader import render_script
ROOT = Path(__file__).resolve().parents[1]


def capture_statement_sql(script):
    """Read the original sqlite3_sql field at the already observed step site.

    Original SQLite VM 0x19303 loads Vdbe+0x140. No inferior function is called.
    """
    text = script.read_text()
    needle = "item[capture] = dict(address=address, bytes=memory(address, 80).hex() if address else None)"
    assert text.count(needle) == 1
    text = text.replace(needle, needle + "\n                        if register == 'r14' and self.name == 'step-result' and address:\n                            item['statement_db'] = word(address)\n                            item['statement_sql_pointer'] = word(address + 0x140)\n                            item['statement_sql'] = string(item['statement_sql_pointer'])")
    script.write_text(text)


def capture_main_thread(script):
    """Read the main stack at final stop, then restore the signal's thread."""
    text = script.read_text()
    needle = "            globals_sample('final')"
    assert text.count(needle) == 1
    text = text.replace(needle, needle + "\n            saved_thread = gdb.selected_thread()\n            try:\n                main_thread = next(t for t in gdb.selected_inferior().threads() if t.ptid[1] == gdb.selected_inferior().pid)\n                main_thread.switch()\n                state['final_main_thread'] = list(main_thread.ptid)\n                state['final_main_frame_chain'] = frames()\n                state['final_main_registers'] = capture('info registers')\n                state['final_main_maps'] = maps()\n            finally:\n                saved_thread.switch()")
    script.write_text(text)


def extend(script, spec):
    data = script.read_text().replace("sys.path.insert(0, '/workspace')", "sys.path.insert(0, '/workspace')\nsys.path.insert(0, %r)" % str(ROOT))
    data = data.replace('    count = armed()', '    count = armed()\n    from tools.bootstrap_delete_lock_capture import install\n    install(globals(), %r)' % spec)
    script.write_text(data)


class DeleteLockObserverTests(unittest.TestCase):
    def test_signals_lock_return_and_fault(self):
        gdb = os.environ.get('XSIM_BUSY_GDB', 'gdb')
        if not shutil.which(gdb):
            self.skipTest(f'host debugger unavailable: {gdb}')
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large', prefix='r39-observer-') as tmp:
            d=Path(tmp).resolve(); src=d/'fixture.c'; binary=d/'fixture'; ready=d/'ready'; go=d/'go'; script=d/'observer.gdb'
            src.write_text(r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdint.h>
struct lock { int64_t start,length; int32_t pid; int16_t type,whence; int64_t sec,nsec; };
static volatile int signals;
static void handler(int s){signals++;}
__attribute__((noinline)) long lock_call(int fd,int cmd,struct lock *arg){__asm__ volatile("":::"memory");return -22;}
__attribute__((noinline)) void step_call(void){__asm__ volatile("":::"memory");}
static struct { char prefix[0x140]; const char *sql; } statement = { .sql = "DELETE FROM synthetic;" };
int main(int c,char **v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
FILE *f=fopen(v[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(v[2],F_OK))usleep(10000);
raise(SIGRTMIN+1);__asm__ volatile("int3");int fd=open(v[3],O_CREAT|O_RDWR,0600);struct lock a={120,1,0,3,0,0,1000000};
printf("result=%ld signals=%d\n",lock_call(fd,93,&a),signals);fflush(stdout);
*(uintptr_t*)statement.prefix=0x12345678;register void *stmt __asm__("r14")=&statement;__asm__ volatile(""::"r"(stmt));step_call();
__asm__ volatile("movl $1,0");return 0;}
''')
            subprocess.run(['cc','-g','-O0','-no-pie',str(src),'-o',str(binary)],check=True)
            render_script(script,{'step-result': [['sym', 'step_call'], ['raw-object-r14']]}, {},dict(original_path=str(binary),original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0,text_file_offset=0,fat_offset=0,preserve_sigtrap=True,selected_thread_only=True,hardware_breakpoints=True))
            extend(script,['sym','lock_call'])
            capture_statement_sql(script)
            capture_main_thread(script)
            p=subprocess.Popen([str(binary),str(ready),str(go),str(d/'applicationState.db-shm')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                until=time.monotonic()+10
                while not ready.exists() and time.monotonic()<until:time.sleep(.01)
                result=subprocess.run([gdb,'-q','-nx','-batch','-p',ready.read_text(),'-ex','shell touch '+str(go),'-x',str(script)],capture_output=True,text=True,timeout=30)
                out,err=p.communicate(timeout=10)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                record=json.loads(next(x.removeprefix('XSIM_LOGGER_RESULT ') for x in result.stdout.splitlines() if x.startswith('XSIM_LOGGER_RESULT ')))
                self.assertEqual(record['outcome'],'fault-observed',result.stdout)
                self.assertEqual(record['signal'],'SIGSEGV')
                self.assertTrue(record['trap_observations'])
                self.assertIn('signals=2',out)
                self.assertEqual(len(record['lock_calls']),1)
                call=record['lock_calls'][0]
                self.assertEqual((call['cmd'],call['start'],call['length'],call['type'],call['timeout'],call['result']),(93,120,1,3,[0,1000000],-22))
                self.assertNotIn('lock_errors',record)
                step = next(x for x in record['sites'] if x['name'] == 'step-result')
                self.assertEqual(step['statement_sql'], 'DELETE FROM synthetic;')
                self.assertEqual(step['statement_db'], 0x12345678)
                self.assertEqual(record['final_main_thread'][1], int(ready.read_text()))
                self.assertIn('detached',record['detach'])
            finally:
                if p.poll() is None:p.kill();p.wait()
                p.stdout.close()
                p.stderr.close()
