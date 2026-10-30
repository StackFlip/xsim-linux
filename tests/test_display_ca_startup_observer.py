"""Rule-10 qualification of the display CA sites on a synthetic host program."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DisplayCAStartupObserverTests(unittest.TestCase):
    def test_checkin_success_failure_signals_fault_and_detach(self):
        from tools.observe_display_ca_startup import SITES
        from tools.observe_logger_reader import render_script
        self.assertIsNotNone(shutil.which('gcc'))
        # Explicit selection permits the owner to run the exact fixture in its
        # live container, independently of whether the host has gdb installed.
        container = os.environ.get('XSIM_DISPLAY_CA_TEST_CONTAINER') or os.environ.get('XSIM_OBSERVER_TEST_CONTAINER')
        prefix = ['docker', 'exec', '--user', 'root', container] if container else []
        if not prefix and not shutil.which('gdb'):
            prefix = ['docker', 'exec', '--user', 'root', 'xsim-display']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='display-ca-observer-') as tmp:
            directory = Path(tmp).resolve()
            source, binary = directory / 'fixture.c', directory / 'fixture'
            ready, go, script = directory / 'ready', directory / 'go', directory / 'observer.gdb'
            ordinary = [name for name in SITES if name not in ('ca_checkin_entry', 'ca_checkin_result')]
            markers = ''.join('__asm__(".text\\n.globl fixture_%s\\nfixture_%s:\\nmov $%d, %%eax\\n.globl marker_%s\\nmarker_%s:\\nnop\\nret\\n");\nint fixture_%s(void);\n' % (name, name, i + 1, name, name, name)
                              for i, name in enumerate(ordinary))
            source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int value) { handled++; }
__asm__(".text\n.globl fixture_checkin\nfixture_checkin:\n"
        ".globl marker_ca_checkin_entry\nmarker_ca_checkin_entry:\nnop\n"
        "test %ecx,%ecx\njz 1f\nmovl $0,(%rdx)\nmov $1102,%eax\njmp 2f\n"
        "1: movl $1799,(%rdx)\nxor %eax,%eax\n"
        "2: .globl marker_ca_checkin_result\nmarker_ca_checkin_result:\nnop\nret\n");
int fixture_checkin(unsigned, const char *, unsigned *, unsigned);
''' + markers + r'''
int main(int argc,char **argv) {
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
    signal(SIGRTMIN+1,handler); signal(SIGUSR1,handler);
    FILE *f=fopen(argv[1],"w"); fprintf(f,"%d",getpid()); fclose(f);
    while(access(argv[2],F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGUSR1); __asm__ volatile("int3");
    puts("survived-int3");
    unsigned port=0;
    fixture_checkin(84,"com.example.synthetic.render",&port,1);
    fixture_checkin(84,"com.example.synthetic.render",&port,0);
''' + ''.join('fixture_%s();\n' % name for name in ordinary) + r'''
    printf("handled=%d\n",handled); fflush(stdout);
    if(argc>3) raise(SIGINT);
    *(volatile int *)0=1;
}
''')
            built = subprocess.run(['gcc', '-static', '-g', '-O0', '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            target = dict(original_path=str(binary), original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          text_vm=0, text_file_offset=0, fat_offset=0)
            fixture_sites = {name: [['sym', 'marker_' + name], row[1]] for name, row in SITES.items()}
            render_script(script, fixture_sites, {}, target)
            for bounded in (False, True):
                ready.unlink(missing_ok=True)
                go.unlink(missing_ok=True)
                process = subprocess.Popen(prefix + [str(binary), str(ready), str(go)] + (['interrupt'] if bounded else []),
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    deadline = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertTrue(ready.exists(), 'fixture did not start')
                    observed = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                                                       '-ex', 'shell touch ' + str(go), '-x', str(script)],
                                              capture_output=True, text=True, timeout=30)
                    self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                    records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in observed.stdout.splitlines()
                               if line.startswith('XSIM_LOGGER_RESULT ')]
                    self.assertEqual(len(records), 1, observed.stdout)
                    result = records[0]
                    self.assertEqual(result['outcome'], 'stall-observed' if bounded else 'fault-observed', observed.stdout)
                    self.assertEqual(result['signal'], 'SIGINT' if bounded else 'SIGSEGV')
                    self.assertNotIn('arm_errors', result)
                    self.assertIn('detached', result['detach'].lower())
                    self.assertEqual(set(row['name'] for row in result['sites']), set(SITES))
                    returns = [row['server_lookup'] for row in result['sites'] if row['name'] == 'ca_checkin_result']
                    self.assertEqual([row['result'] for row in returns], [1102, 0])
                    self.assertEqual([row['service_port'] for row in returns], [0, 1799])
                    self.assertTrue(all(row['bootstrap_port'] == 84 and row['service_name'] == 'com.example.synthetic.render' for row in returns))
                    for i, name in enumerate(ordinary):
                        event = next(row for row in result['sites'] if row['name'] == name)
                        self.assertEqual(event['registers']['rax'], i + 1)
                    out, error = process.communicate(timeout=10)
                    self.assertIn('survived-int3', out)
                    self.assertIn('handled=2', out)
                    if os.environ.get('XSIM_DISPLAY_CA_TEST_TRACE'):
                        print(observed.stdout + observed.stderr + out + error)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()


if __name__ == '__main__':
    unittest.main()

class TransformerCaptureTests(unittest.TestCase):
    def test_composed_producer_predicates_signals_fault_refusals_and_detach(self):
        for mode in ('infinite','height','birth','image','detach'):
            with self.subTest(mode=mode):self.capture_transformer(mode)

    def capture_transformer(self,mode):
        import signal,struct
        from tools.observe_display_ca_startup import transformer_config
        from tools.observe_display_container_error import render
        c=transformer_config();s=c['stages'];order=list(s)
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='transformer-fixture-') as tmp:
            d=Path(tmp).resolve();a=['.text','.global capture','capture:','push %rbp','mov %rsp,%rbp','sub $4096,%rsp']
            regs=['rbx','r12','r13','r14','r15']
            a+=['mov %%%s,-%d(%%rbp)'%(r,1000+8*i) for i,r in enumerate(regs)]
            a+=['lea data(%rip),%rax','mov %rax,-0xb8(%rbp)','lea data(%rip),%r10','mov %r10,176(%rax)','mov %r10,184(%rax)']
            # Own synthetic program establishes native and logical CGRect values.
            for target,label in [('-0x1a0(%rbp)','native'),('-0x180(%rbp)','logical'),('-0x58(%rbp)','logical')]:
                a+=['lea '+target+',%r10','movups '+label+'(%rip),%xmm0','movups %xmm0,(%r10)','movups '+label+'+16(%rip),%xmm0','movups %xmm0,16(%r10)']
            a+=['movsd width(%rip),%xmm0','movsd %xmm0,-0x28(%rbp)','movsd height(%rip),%xmm0','movsd %xmm0,-0x30(%rbp)','movsd epsilon(%rip),%xmm0','movsd %xmm0,-0x38(%rbp)','movq $0,-0x100(%rbp)']
            for n in order:
                a+=['begin_'+n+':','lea data(%rip),%rax','lea data(%rip),%rbx','lea data(%rip),%r12','lea data(%rip),%r14','lea data(%rip),%r15','lea data(%rip),%rdi','lea text(%rip),%rsi','lea text(%rip),%rdx']
                if n=='producer_entry':a+=['lea data(%rip),%rdx']
                if n=='scale_request':a+=['mov $0,%rdi']
                if n=='scale_result':a+=['pxor %xmm0,%xmm0']
                if n=='transformer_entry':a+=['lea data(%rip),%rdx']
                if n=='modes_batch':a+=['mov $0,%eax']
                if n=='scale_test':a+=['mov $1,%eax']
                if n=='bounds_predicate':a+=['movsd maximum(%rip),%xmm0','movsd width(%rip),%xmm2','movsd epsilon(%rip),%xmm3']
                pairs={'width_upper':('maximum','width'),'width_lower':('width','epsilon'),'height_upper':('maximum','height'),'height_lower':('height','epsilon')}
                if n in pairs:
                    x,y=pairs[n];a+=['movsd '+x+'(%rip),%xmm0','movsd '+y+'(%rip),%xmm2','ucomisd %xmm2,%xmm0']
                a+=['.global marker_'+n,'marker_'+n+': nop']
                if n in pairs:a+=['jbe begin_assertion_branch']
            a+=['mov -%d(%%rbp),%%%s'%(1000+8*i,r) for i,r in enumerate(regs)]
            a+=['leave','ret','.data','text: .asciz "fixture-selector"','maximum: .double 1.7976931348623157e308','epsilon: .double 0.000001','width: .double '+('1.0' if mode=='height' else '0x1p+1024'),'height: .double '+('0.0' if mode=='height' else '0x1p+1024'),'native: .double 0,0,1170,2532','logical: .double 0,0,'+('1,0' if mode=='height' else '0x1p+1024,0x1p+1024'),'data: .zero 40','.double 0,0,'+('1,0' if mode=='height' else '0x1p+1024,0x1p+1024'),'.zero 512']
            # GAS accepts explicit IEEE infinity bytes, not overflowing literals.
            assembly='\n'.join(a).replace('.double 0x1p+1024','.quad 0x7ff0000000000000').replace('.double 0,0,0x1p+1024,0x1p+1024','.quad 0,0,0x7ff0000000000000,0x7ff0000000000000')+'\n'
            (d/'a.S').write_text(assembly)
            (d/'a.c').write_text(r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int n;void h(int s){n++;}extern void capture(void);
int main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);fclose(fopen(v[1],"w"));while(access(v[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__("int3");capture();printf("handled=%d\n",n);fflush(stdout);if(c>3)while(1)pause();*(volatile int*)0=1;}
''')
            built=subprocess.run(['cc','-static','-g','-O0',str(d/'a.c'),str(d/'a.S'),'-o',str(d/'a')],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'a')],text=True).splitlines() if len(l.split())==3}
            c.update(image=str(d/'a'),sha256=hashlib.sha256((d/'a').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,images={},release_path=str(d/'go'))
            for n,spec in s.items():spec.pop('image',None);spec['vm']=syms['marker_'+n]
            s['assertion_branch']['finish']=False
            if mode=='birth':c['start_ticks']='-1'
            if mode=='image':c['sha256']='0'*64
            (d/'gdb').write_text(render(c));child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go')]+(['stay'] if mode=='detach' else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not(d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                debugger=subprocess.Popen(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                if mode=='detach':
                    end=time.monotonic()+5
                    while not(d/'go').exists() and time.monotonic()<end:time.sleep(.01)
                    time.sleep(.2);debugger.send_signal(signal.SIGINT)
                out,err=debugger.communicate(timeout=15)
                result=json.loads(next(l.split(' ',1)[1] for l in out.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                if mode in ('birth','image'):
                    self.assertIsNotNone(result['error']);self.assertEqual(result['events'],[])
                else:
                    self.assertIsNone(result['error'],out+err)
                    rows={e['kind']:e for e in result['events']};self.assertTrue(rows['transformer_entry']['producer_match'])
                    self.assertEqual(rows['published']['configuration'],rows['bounds_result']['configuration'])
                    self.assertEqual(rows['logical_bounds']['logical']['bytes'],rows['bounds_result']['bounds']['bytes'])
                    self.assertEqual(rows['assertion_branch']['stored_bounds']['bytes'],rows['bounds_result']['bounds']['bytes'])
                    failed='height_lower' if mode=='height' else 'width_upper';self.assertTrue(rows[failed]['flags'] & 0x41)
                    if mode!='height':self.assertNotIn('width_lower',rows)
                    self.assertEqual(result['outcome'],'bounded' if mode=='detach' else 'fault',out+err);self.assertEqual(len(result['traps']),1)
                self.assertIn('detached',result['detach'])
                if mode not in ('birth','image','detach'):
                    stdout,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(stdout,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

class MetadataBindingTests(unittest.TestCase):
    def test_dispatch_class_fields_call_scope_and_real_signal_controls(self):
        import signal
        from tools.observe_display_ca_startup import metadata_config
        from tools.observe_display_container_error import render
        for mode in ('fault','birth','image','detach'):
          with self.subTest(mode=mode), tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='metadata-fixture-') as tmp:
            d=Path(tmp).resolve()
            (d/'a.c').write_text(r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int n;void h(int s){n++;}extern void capture(void);
int main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);fclose(fopen(v[1],"w"));while(access(v[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__("int3");capture();printf("handled=%d\n",n);fflush(stdout);if(c>3)while(1)pause();*(volatile int*)0=1;}
''')
            (d/'a.S').write_text(r'''.text
.global capture
capture:
push %rbp
mov %rsp,%rbp
push %r15
lea object(%rip),%rdx
mov %rdx,%rcx
mov %rdx,%rdi
.global marker_producer_entry
marker_producer_entry: nop
lea dispatch_modes(%rip),%r15
lea object(%rip),%rdi
lea selector(%rip),%rsi
.global marker_modes_request
marker_modes_request: nop
# Same receiver and selector at the wrong saved caller must be ignored.
lea object(%rip),%rdi
lea selector(%rip),%rsi
call *%r15
lea other(%rip),%rdi
call *%r15
lea object(%rip),%rdi
lea wrong_selector(%rip),%rsi
call *%r15
lea selector(%rip),%rsi
call *%r15
.global marker_modes_result
marker_modes_result: nop
lea output(%rip),%rdi
lea object(%rip),%rsi
lea selector(%rip),%rdx
.global marker_native_bounds_request
marker_native_bounds_request: call dispatch_native
.global marker_native_bounds
marker_native_bounds: nop
pop %r15
leave
ret
dispatch_modes:
mov (%rdi),%r10
lea imp_modes(%rip),%r11
.global marker_modes_dispatch_0
marker_modes_dispatch_0: jmp *%r11
dispatch_native:
mov (%rsi),%r10
lea imp_native(%rip),%r11
.global marker_native_dispatch_0
marker_native_dispatch_0: jmp *%r11
imp_modes:
.global marker_modes_implementation
marker_modes_implementation: lea object(%rip),%rax
ret
imp_native:
.global marker_native_implementation
marker_native_implementation: pxor %xmm0,%xmm0
movups %xmm0,(%rdi)
movups %xmm0,16(%rdi)
mov %rdi,%rax
ret
.global marker_modes_dispatch_1,marker_modes_dispatch_2,marker_modes_dispatch_3
marker_modes_dispatch_1: nop
marker_modes_dispatch_2: nop
marker_modes_dispatch_3: nop
.global marker_native_dispatch_1,marker_native_dispatch_2,marker_native_dispatch_3
marker_native_dispatch_1: nop
marker_native_dispatch_2: nop
marker_native_dispatch_3: nop
ret
.data
selector: .asciz "fixture-getter"
wrong_selector: .asciz "wrong"
name: .asciz "MeasuredDisplay"
ivarname: .asciz "_bounds"
ivartype: .asciz "{CGRect}"
.align 8
object: .quad klass
.zero 248
other: .quad klass
.zero 248
klass: .quad 0,0,0,0,ro
ro: .zero 24
.quad name
.zero 16
.quad ivars
ivars: .long 32,1
.quad offset,ivarname,ivartype
.long 3,32
offset: .long 8
output: .zero 32
''')
            built=subprocess.run(['cc','-static','-g','-O0',str(d/'a.c'),str(d/'a.S'),'-o',str(d/'a')],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'a')],text=True).splitlines() if len(l.split())==3}
            c=metadata_config();s=c['stages'];keep=['producer_entry','modes_request','modes_result','native_bounds_request','native_bounds']+[p+'_'+r for p in ('modes','native') for r in ['implementation']+['dispatch_'+str(i) for i in range(4)]]
            c['stages']={n:s[n] for n in keep};s=c['stages']
            s['modes_request']['capture']['caller_return']=str(syms['marker_modes_result'])
            s['modes_result'].update(capture=dict(result='rax'),static_add=['native_bounds_request'])
            s['native_bounds'].update(capture=dict(bounds='ca_values(rax,4)'),static_add=[],once=False)
            s['native_implementation']['static_add']=['native_bounds']
            c.update(image=str(d/'a'),sha256=hashlib.sha256((d/'a').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,images={},release_path=str(d/'go'))
            for n,spec in s.items():
                spec.pop('image',None)
                if 'vm' in spec:spec['vm']=syms['marker_'+n]
            if mode=='birth':c['start_ticks']='-1'
            if mode=='image':c['sha256']='0'*64
            (d/'gdb').write_text(render(c));child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go')]+(['stay'] if mode=='detach' else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not(d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                debugger=subprocess.Popen(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                if mode=='detach':
                    end=time.monotonic()+5
                    while not(d/'go').exists() and time.monotonic()<end:time.sleep(.01)
                    time.sleep(.2);debugger.send_signal(signal.SIGINT)
                try: out,err=debugger.communicate(timeout=8)
                except subprocess.TimeoutExpired:
                    debugger.send_signal(signal.SIGINT)
                    out,err=debugger.communicate(timeout=5)
                result=json.loads(next(l.split(' ',1)[1] for l in out.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                if mode in ('birth','image'):
                    self.assertIsNotNone(result['error']);self.assertEqual(result['events'],[])
                else:
                    self.assertIsNone(result['error'],out+err)
                    rows={e['kind']:e for e in result['events']}
                    self.assertEqual(len(result['events']),9 if mode=='detach' else 10,out+err)
                    for p in ('modes','native'):
                        binding=rows[p+'_dispatch_0'];self.assertEqual(binding['imp'],syms['marker_'+p+'_implementation'])
                        meta=binding['metadata'];self.assertEqual(meta['classes'][0]['name'],'MeasuredDisplay');self.assertNotIn('unavailable',meta)
                        self.assertEqual(meta['classes'][0]['ivars'][0]['value']['bytes'],'00'*32)
                    self.assertEqual(rows['native_bounds']['bounds']['bytes'],'00'*32)
                    self.assertEqual(len(result['traps']),1);self.assertEqual(result['outcome'],'bounded' if mode=='detach' else 'fault',out+err)
                self.assertIn('detached',result['detach'])
                if mode=='fault':
                    stdout,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(stdout,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

class MetadataProducerTests(unittest.TestCase):
 def test_cpp_constructor_update_source_copy_consumer_and_signal_controls(self):
  import signal
  from tools.observe_display_ca_startup import producer_config
  from tools.observe_display_container_error import render
  for mode in ('port0','callback','rpc','birth','image','detach','late'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='cpp-producer-') as tmp:
    d=Path(tmp).resolve()
    (d/'a.c').write_text(r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
int scenario;static int n;void h(int s){n++;}extern void capture(void);
int main(int c,char**v){scenario=v[3][0]-'0';prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);fclose(fopen(v[1],"w"));while(access(v[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__("int3");capture();printf("handled=%d\n",n);fflush(stdout);if(c>4)while(1)pause();*(volatile int*)0=1;}
''')
    (d/'a.S').write_text(r'''.text
.global capture
capture:
push %rbp
mov %rsp,%rbp
push %rbx
push %r12
push %r14
push %r15
cmpl $3,scenario(%rip)
je late_producer
lea acpp(%rip),%rdi
lea text(%rip),%rsi
mov %rsi,%rdx
mov $1,%ecx
call ctor
lea acpp(%rip),%rdi
call update
lea original(%rip),%rdi
call copy
late_producer:
lea display(%rip),%rdx
lea original(%rip),%rcx
mov %rdx,%rdi
.global marker_producer_entry
marker_producer_entry: nop
pop %r15
pop %r14
pop %r12
pop %rbx
leave
ret
ctor:
.global marker_cpp_constructor
marker_cpp_constructor: nop
pxor %xmm0,%xmm0
movups %xmm0,0x108(%rdi)
ret
update:
.global marker_cpp_update
marker_cpp_update: nop
lea acpp(%rip),%r12
mov $1,%r14
xor %eax,%eax
.global marker_update_port
marker_update_port: nop
cmpl $0,scenario(%rip)
je end_update
cmpl $1,scenario(%rip)
jne rpc
lea closure(%rip),%rdi
lea buffer(%rip),%rsi
.global marker_callback_request
marker_callback_request: call *16(%rdi)
.global marker_callback_result
marker_callback_result: nop
jmp end_update
rpc:
lea buffer(%rip),%rdi
mov $3,%esi
mov $36,%edx
mov $868,%ecx
mov $55,%r8d
.global marker_metadata_rpc_request
marker_metadata_rpc_request: call reply
.global marker_metadata_rpc_result
marker_metadata_rpc_result: nop
end_update: ret
callback:
movl $6,(%rsi)
xor %eax,%eax
ret
reply:
movl $1234,32(%rdi)
mov $5,%eax
ret
copy:
.global marker_immutable_copy
marker_immutable_copy: nop
lea acpp(%rip),%r15
lea bcpp(%rip),%r14
.global marker_copy_source
marker_copy_source: movups 0x108(%r15),%xmm0
movups %xmm0,0x108(%r14)
.global marker_copy_written
marker_copy_written: nop
mov %r14,%rdx
.global marker_copy_publish
marker_copy_publish: nop
lea display(%rip),%rax
ret
.data
text: .asciz "source"
name: .asciz "CADisplay"
ivname: .asciz "_impl"
ivtype: .asciz "^v"
.align 8
original: .quad klass,acpp
.zero 240
display: .quad klass,bcpp
.zero 240
klass: .quad 0,0,0,0,ro
ro: .zero 24
.quad name
.zero 16
.quad ivars
ivars: .long 32,1
.quad offset,ivname,ivtype
.long 3,8
offset: .long 8
.align 8
acpp: .zero 680
bcpp: .zero 680
closure: .quad 0,0,callback
.zero 64
buffer: .zero 896
''')
    built=subprocess.run(['cc','-static','-g','-O0',str(d/'a.c'),str(d/'a.S'),'-o',str(d/'a')],capture_output=True,text=True);self.assertEqual(built.returncode,0,built.stderr)
    syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'a')],text=True).splitlines() if len(l.split())==3}
    c=producer_config();names=['cpp_constructor','cpp_constructed','cpp_update','update_port','callback_request','callback_result','metadata_rpc_request','metadata_rpc_result','updated','immutable_copy','copy_source','copy_written','copy_publish','producer_entry'];c['stages']={n:c['stages'][n] for n in names};s=c['stages'];s['producer_entry'].update(static_add=[],once=False)
    c.update(image=str(d/'a'),sha256=hashlib.sha256((d/'a').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,images={},release_path=str(d/'go'))
    for n,spec in s.items():
     spec.pop('image',None)
     if 'vm' in spec:spec['vm']=syms['marker_'+n]
    if mode=='late':
     tails=['late_'+str(i) for i in range(4)]
     s['producer_entry'].update(once=True,static_add=tails)
     for n,label in zip(tails,['cpp_constructor','update_port','copy_source','copy_publish']):s[n]=dict(vm=syms['marker_'+label],capture={})
    if mode=='birth':c['start_ticks']='-1'
    if mode=='image':c['sha256']='0'*64
    (d/'gdb').write_text(render(c));scenario={'callback':'1','rpc':'2','late':'3'}.get(mode,'0');child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go'),scenario]+(['stay'] if mode=='detach' else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    debugger=None
    try:
     end=time.monotonic()+5
     while not(d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
     debugger=subprocess.Popen(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
     if mode=='detach':
      end=time.monotonic()+5
      while not(d/'go').exists() and time.monotonic()<end:time.sleep(.01)
      time.sleep(.2);debugger.send_signal(signal.SIGINT)
     out,err=debugger.communicate(timeout=15);result=json.loads(next(l.split(' ',1)[1] for l in out.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     if mode in ('birth','image'):self.assertIsNotNone(result['error']);self.assertEqual(result['events'],[])
     else:
      self.assertIsNone(result['error'],out+err);rows={e['kind']:e for e in result['events']};p=rows['producer_entry'];self.assertEqual(p['copy_join'],mode!='late');self.assertEqual(p['source_join'],mode!='late');self.assertEqual(p['immutable_cpp']['bounds'],'00'*16);self.assertEqual(p['immutable_cpp']['modes'],'00'*24)
      if mode!='late':
       self.assertTrue(rows['copy_source']['source_join']);self.assertEqual(rows['cpp_constructed']['cpp']['address'],rows['cpp_update']['cpp']);self.assertEqual(rows['updated']['cpp']['address'],p['original_cpp']['address'])
      if mode=='callback':self.assertEqual(rows['callback_result']['boolean'],0);self.assertTrue(rows['callback_result']['output']['bytes'].startswith('06000000'))
      if mode=='rpc':self.assertEqual(rows['metadata_rpc_result']['result'],5);self.assertEqual(rows['metadata_rpc_result']['wire']['bytes'][64:72],'d2040000')
      self.assertEqual(result['outcome'],'bounded' if mode=='detach' else 'fault');self.assertEqual(len(result['traps']),1)
     self.assertIn('detached',result['detach'])
     if mode not in ('birth','image','detach'):
      stdout,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(stdout,'handled=2\n')
    finally:
     if debugger and debugger.poll() is None:debugger.kill();debugger.communicate()
     if child.poll() is None:child.kill()
     child.communicate()
