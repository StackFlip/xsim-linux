"""Compile production timer diagnostics with controlled host backends."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools.build_startup_timer_diagnostic import diagnostic_sources, BASE, MK, MQ, ROOT
from tools.build_mk_timer_leeway import WORK

class StartupTimerDiagnosticTests(unittest.TestCase):
    def compile_run(self, source, extras=()):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'test.c').write_text(source)
            r=subprocess.run(['clang-18','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-variable','-Wno-unused-function','-Wno-sign-compare','-fsanitize=undefined','-pthread',*extras,str(p/'test.c'),'-o',str(p/'test')],text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr)
            r=subprocess.run([str(p/'test')],text=True,capture_output=True,timeout=15)
            self.assertEqual(r.returncode,0,r.stderr)
            return r.stdout

    def test_production_post_preserves_queue_and_direct_delivery(self):
        code=diagnostic_sources(BASE/'source')[MQ]
        code=code[code.index('void\nipc_mqueue_post('):]
        code=code[:code.index('\n}\n')+3]
        fixture=(ROOT/'tests/fixtures/timer_post_host.c').read_text().replace('/* PRODUCTION_POST */',code)
        output=self.compile_run(fixture)
        self.assertIn('enqueue port=',output)
        self.assertIn('enqueue-peek port=',output)
        self.assertIn('handoff port=',output)
        self.assertIn('set_id=42 thread=8135',output)
        self.assertIn('timer/non-timer queued/direct/port-set/peek behavior preserved',output)

    def test_production_expiration_preserves_message_and_deadline(self):
        code=diagnostic_sources(BASE/'source')[MK]
        code='\n'.join(l for l in code.splitlines() if not l.startswith('#include'))
        fixture=(ROOT/'tests/fixtures/mk_timer_host.c').read_text()
        fixture=fixture.replace('#define _GNU_SOURCE','#define _GNU_SOURCE\n#include <stdarg.h>\nstatic void dtape_log_warning(const char *fmt,...) {va_list ap;va_start(ap,fmt);vprintf(fmt,ap);va_end(ap);puts("");}\n',1)
        # The shared harness has its stdio include below this insertion.
        fixture=fixture.replace('#include <stdarg.h>','#include <stdarg.h>\n#include <stdio.h>',1)
        fixture=fixture.replace('uint64_t deadline;} thread_call_data_t;', 'union {uint64_t deadline;uint64_t tc_soft_deadline;};} thread_call_data_t;')
        fixture=fixture.replace('typedef int kern_return_t, boolean_t,', 'typedef int mach_msg_return_t, kern_return_t, boolean_t,')
        header=(WORK/'protocol/rpc.internal.h').read_text()
        start=header.index('\tint dtape_mk_timer_arm_leeway(uint32_t name',header.index('#define DSERVER_DTAPE_DEFS'))
        route=header[start:].split('\n\n',1)[0].replace(' \\\n','\n').replace('\\','').strip()
        rpc=(WORK/'protocol/rpc.c').read_text();rpc=rpc[rpc.index('int dserver_rpc_explicit_mk_timer_arm_leeway('):]
        fixture=fixture.replace('/* PRODUCTION_TIMER */',code).replace('/* GENERATED_ROUTE */',route).replace('/* GENERATED_CLIENT */',rpc+'\n'+(ROOT/'native/mk_timer_arm_leeway.c').read_text())
        output=self.compile_run(fixture,('-I'+str(WORK/'protocol'),'-I'+str(WORK/'source/darlingserver/include'),'-Wno-missing-braces'))
        self.assertIn('XSIM_TIMER expire port=',output)
        self.assertIn('deadline=',output)
        self.assertIn('result=0',output)
        self.assertIn('expiry size=48',output)

if __name__=='__main__': unittest.main()
