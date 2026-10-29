"""Qualify the exact CA observer on synthetic signals, messages and exports."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, signal_status
from test_startup_trap_observer import stop_fixture
from tools.cadisplay_service_observer import CADisplayServiceCapture, render

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
static volatile sig_atomic_t handled;
uint32_t packet[32], reply[32], object;
uint64_t extent=6;
int wire_error;
static void handler(int s) { handled++; }
void fill_reply(void *p) {
  uint32_t *v=p;
  for(int i=0;i<16;i++)v[i]=0;
  v[0]=0x80001200;v[1]=56;v[3]=7003;v[5]=0x9db6;
  v[6]=1;v[9]=0x110000;v[11]=1;v[12]=6;
}
int exchange(void *p) { fill_reply(p); return wire_error; }
int export_entry(unsigned task,uint64_t *size,uint64_t addr,unsigned prot,unsigned *port,unsigned parent) {
  return task==259 && *size==6 && addr==0x12345000 && prot==0x500003 && !*port && !parent ? 46 : 99;
}
void client_chain(void), server_chain(void *,void *);
__asm__(
".text\n.global client_chain\nclient_chain:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r14\n"
"mov $9003,%eax\nmov $1,%r14d\nlea packet(%rip),%rbx\n"
".global server_port_return\nserver_port_return:\nnop\n"
"lea packet(%rip),%rdi\nmov $3,%esi\nmov $36,%edx\nmov $64,%ecx\nmov $7003,%r8d\nxor %r9d,%r9d\n"
".global state_request\nstate_request:\ncall exchange\n"
".global state_reply\nstate_reply:\nnop\nxor %eax,%eax\n"
".global stateControl_return\nstateControl_return:\nnop\npop %r14\npop %rbx\nleave\nret\n"
".global server_chain\nserver_chain:\n.global state_handler\nstate_handler:\n"
"push %rbp\nmov %rsp,%rbp\npush %rbx\nsub $8,%rsp\nmov %rsi,%rbx\n"
"mov $259,%edi\nlea extent(%rip),%rsi\nmov $0x12345000,%edx\nmov $0x500003,%ecx\nlea object(%rip),%r8\nxor %r9d,%r9d\n"
".global memory_entry_call\nmemory_entry_call:\ncall export_entry\n"
".global memory_entry_return\nmemory_entry_return:\nnop\nmov %rbx,%rdi\ncall fill_reply\n"
".global state_handler_reply\nstate_handler_reply:\nnop\nadd $8,%rsp\npop %rbx\nleave\nret\n");
int main(int argc,char **argv) {
  alarm(25); struct rlimit no_core={0,0};setrlimit(RLIMIT_CORE,&no_core);
  prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
  signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
  FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
  while(access(argv[2],F_OK))usleep(10000);
  raise(SIGRTMIN+1);asm volatile("int3");
  packet[0]=0x1513;packet[1]=argv[3][0]=='s'?36:0;packet[2]=9003;packet[3]=7003;packet[5]=0x9d52;packet[8]=1;
  if(argv[3][0]=='s')server_chain(packet,reply);
  else {wire_error=argv[3][0]=='e' ? 5:0;client_chain();}
  printf("handled=%d extent=%lu object=%u\n",handled,extent,object);fflush(stdout);
  *(volatile int*)0=1;
}
'''


class CADisplayServiceObserverTests(unittest.TestCase):
    def test_client_request_reply_nil_and_signals(self):
        self.qualify('client')

    def test_client_transport_error_does_not_decode_reply(self):
        self.qualify('error')

    def test_server_request_export_refusal_reply_and_fault(self):
        self.qualify('server')

    def qualify(self, mode):
        role = 'server' if mode == 'server' else 'client'
        prefix = observer_prefix()
        expected_signal_status = signal_status(signal.SIGSEGV)
        parent = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT/'.cache/large'))
        parent.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(dir=parent, prefix='cadisplay-'+mode+'-'))
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large', prefix='cadisplay-fixture-') as tmp:
            d=Path(tmp).resolve();source=d/'signals.c';binary=d/'signals';source.write_text(SOURCE)
            built=subprocess.run(['gcc','-static','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(line.split())==3}
            names=('state_handler','memory_entry_call','memory_entry_return','state_handler_reply') if role=='server' else ('server_port_return','state_request','state_reply','stateControl_return')
            sites={name:symbols[name] for name in names};script=d/'observe.gdb'
            digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            render(script,role,str(binary),digest,binary,sites,text_vm=0x400000,fat_offset=0)
            ready,go=d/'ready',d/'go'
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                # Keep the complete census and selected identity even if an
                # assertion fails. Cardinality must remain exactly one.
                identity_code=r'''import json,pathlib,sys,os
rows=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  argv=(p/'cmdline').read_bytes().split(b'\0')
  if argv[0].decode()!=sys.argv[1]:continue
  s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split();rows.append(dict(pid=int(p.name),starttime=f[19],ppid=int(f[1]),argv=[v.decode() for v in argv if v],status=(p/'status').read_text(),exe=os.readlink(p/'exe'),maps=(p/'maps').read_text()))
 except OSError:pass
print(json.dumps(dict(ready_pid=int(sys.argv[2]),candidates=rows),indent=2))'''
                census=subprocess.run(prefix+['python3','-B','-c',identity_code,str(binary),ready.read_text()],capture_output=True,text=True,timeout=10)
                (saved/'identity.stdout').write_text(census.stdout);(saved/'identity.stderr').write_text(census.stderr)
                self.assertEqual(census.returncode,0,census.stderr)
                identity=json.loads(census.stdout)
                self.assertEqual(len(identity['candidates']),1,identity)
                self.assertEqual(identity['candidates'][0]['pid'],int(ready.read_text()))
                cmd=prefix+['gdb','-q','-nx','-batch','-p',ready.read_text(),'-ex','shell touch '+str(go),'-x',str(script)]
                started=time.monotonic();observed=subprocess.run(cmd,capture_output=True,text=True,timeout=20)
                for p in (source,script):shutil.copyfile(p,saved/p.name)
                (saved/'gdb.stdout').write_text(observed.stdout);(saved/'gdb.stderr').write_text(observed.stderr)
                (saved/'command.json').write_text(json.dumps(dict(command=cmd,exit_code=observed.returncode,elapsed_seconds=time.monotonic()-started,fixture_sha256=digest),indent=2)+'\n')
                self.assertEqual(observed.returncode,0,observed.stdout+observed.stderr)
                result=json.loads(next(l.removeprefix('XSIM_LOGGER_RESULT ') for l in observed.stdout.splitlines() if l.startswith('XSIM_LOGGER_RESULT ')))
                self.assertEqual(result['armed_breakpoint_count'],4)
                self.assertEqual(result['diagnostic_identity']['inferior']['pid'],int(ready.read_text()))
                self.assertEqual(result['diagnostic_identity']['inferior']['starttime'],identity['candidates'][0]['starttime'])
                self.assertEqual(len(result['mapped_site_validations']),4)
                self.assertEqual(len(result['trap_observations']),1)
                rows=[r['cadisplay_service'] for r in result['sites']]
                self.assertEqual([r['name'] for r in result['sites']],list(sites))
                if role=='client':
                    self.assertEqual(rows[0]['server_port'],9003)
                    self.assertEqual(rows[1]['request']['display_id'],1)
                    self.assertEqual(rows[2]['mach_result'],5 if mode=='error' else 0)
                    if mode=='error':self.assertNotIn('reply',rows[2])
                    else:self.assertEqual(rows[2]['reply']['length'],6)
                    self.assertEqual(rows[3]['stateControl'],0)
                    self.assertEqual(result['outcome'],'sites-observed')
                else:
                    self.assertEqual(rows[0]['request']['header']['id'],0x9d52)
                    self.assertEqual(rows[1]['size'],6);self.assertEqual(rows[1]['permission'],0x500003)
                    self.assertEqual(rows[2]['result'],46);self.assertEqual(rows[2]['object'],0)
                    self.assertEqual(rows[3]['reply']['port_descriptor'],dict(name=0,disposition=17,type=0))
                    self.assertEqual(rows[3]['reply']['length'],6)
                    self.assertTrue(rows[3]['reply_address_matches_rbx'])
                    self.assertEqual(result['signal_delivery_on_detach'],'SIGSEGV')
                out,err=process.communicate(timeout=5)
                (saved/'fixture.stdout').write_text(out);(saved/'fixture.stderr').write_text(err)
                (saved/'fixture-exit.json').write_text(json.dumps(dict(exit_code=process.returncode))+'\n')
                self.assertIn('handled=2 extent=6 object=0',out)
                self.assertEqual(process.returncode,expected_signal_status)
            finally:
                stop_fixture(process,ready,binary,prefix);process.communicate()

    def test_packet_bounds_and_unmatched_return(self):
        data=struct.pack('<6I',0x80000000,56,0,1,0,0x9db6)
        capture=CADisplayServiceCapture({},lambda address,size:data[address:address+size])
        self.assertIn('unavailable',capture.packet(0,24))
        self.assertTrue(capture.capture('state_reply',{'rax':0},(1,2,3))['unmatched_return'])
