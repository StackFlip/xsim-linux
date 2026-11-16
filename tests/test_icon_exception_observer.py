"""Qualify breakpoint removal, signal delivery and memory reads on a host fixture."""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from tools.icon_exception_observer import read_object
from tools.icon_exception_launch_observer import breakpoint_address
from observer_fixture import observer_prefix, observer_path, signal_status


class IconExceptionObserverTests(unittest.TestCase):
    def test_cfstring_storage(self):
        import struct
        raw=bytearray(512)
        def memory(p,n): return bytes(raw[p:p+n])
        struct.pack_into('<Q',raw,64,128)
        struct.pack_into('<Q',raw,160,192)
        struct.pack_into('<Q',raw,200,256)
        struct.pack_into('<Q',raw,280,320)
        raw[320:328]=b'StringX\0'
        struct.pack_into('<I',raw,72,0x78c)
        raw[80:85]=b'\x03abc\0'
        self.assertEqual(read_object(memory,64)['string_candidate'],'abc')
        struct.pack_into('<I',raw,72,0x7c8)
        struct.pack_into('<QQ',raw,80,400,3)
        raw[400:403]=b'xyz'
        self.assertEqual(read_object(memory,64)['string_candidate'],'xyz')

    def test_mapping_file_offset(self):
        self.assertEqual(breakpoint_address('100000-130000 r-xp 00004000 00:00 1 /r/libobjc.A.dylib'),0x128d5c)
        self.assertIsNone(breakpoint_address('100000-130000 r-xp 00004000 00:00 1 /r/other'))

    def test_breakpoint_and_signals_then_fault(self):
        root=Path(__file__).resolve().parents[1]
        saved=Path(tempfile.mkdtemp(prefix='icon-exception-',dir=root/'.cache/large'))
        source=saved/'fixture.c'; binary=saved/'fixture'; ready=saved/'ready'; go=saved/'go'
        source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile int handled;
static void handler(int s) {handled++;}
__attribute__((noinline)) void fixture_throw(void *obj) {asm volatile("" : : "r"(obj));}
int main(int argc,char **argv) {
prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0); signal(SIGRTMIN+1,handler); signal(SIGTRAP,handler);
FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
while(access(argv[2],F_OK)) usleep(10000);
raise(SIGRTMIN+1); asm volatile("int3"); fixture_throw(0);
printf("handled=%d\n",handled);fflush(stdout); *(volatile int *)0=1;
}
''')
        subprocess.run(['gcc','-static','-g','-O0','-no-pie','-o',str(binary),str(source)],check=True)
        nm=subprocess.check_output(['nm',str(binary)],text=True)
        addr=int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_throw')),16)
        prefix=observer_prefix()
        with (saved/'stdout').open('w') as out:
            p=subprocess.Popen(prefix+[str(binary),str(ready),str(go)],stdout=out)
        try:
            end=time.monotonic()+8
            while not ready.exists() and time.monotonic()<end: time.sleep(.02)
            pid=ready.read_text()
            stat=subprocess.check_output(prefix+['cat','/proc/'+pid+'/stat'],text=True)
            cfg=dict(starttime=stat[stat.rindex(')')+2:].split()[19],breakpoint=addr,fixture_go=str(go),output=str(saved/'capture.json'))
            argv=observer_prefix(environment={'XSIM_EXCEPTION_CONFIG':json.dumps(cfg)})+['gdb','-q','-nx','-batch','-p',pid,'-x',observer_path('tools/icon_exception_observer.py')]
            result=subprocess.run(argv,capture_output=True,text=True,timeout=25)
            (saved/'gdb.stdout').write_text(result.stdout);(saved/'gdb.stderr').write_text(result.stderr)
            self.assertEqual(result.returncode,0,result.stderr)
            data=json.loads((saved/'capture.json').read_text())
            self.assertEqual(data['outcome'],'throw',data)
            self.assertEqual(data['signals'],[5])
            self.assertIn('detached',data['detach'].lower())
            p.wait(timeout=5)
            self.assertEqual(p.returncode,signal_status(signal.SIGSEGV))
            self.assertIn('handled=2',(saved/'stdout').read_text())
            print('ICON_QUALIFICATION '+str(saved),flush=True)
        finally:
            if p.poll() is None:
                subprocess.run(prefix+['kill','-KILL',pid],check=False);p.wait(timeout=5)
