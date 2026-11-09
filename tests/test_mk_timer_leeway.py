"""Focused host tests for the appended RPC and unmodified XNU timer handler."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools.build_mk_timer_leeway import BASE, WORK, ROOT, bind_client, PARENT
from tools.build_filesystem_identity import protocol_table


class MkTimerLeewayTests(unittest.TestCase):
    def test_append_preserves_protocol_and_generates_xnu_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            old=protocol_table(BASE/'source/darlingserver/scripts/generate-rpc-wrappers.py',p/'old')
            # Prepare source from the committed patch, independently of the build.
            source=p/'source';(source/'scripts').mkdir(parents=True)
            original=BASE/'source/darlingserver/scripts/generate-rpc-wrappers.py'
            (source/'scripts'/original.name).write_bytes(original.read_bytes())
            subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(source),'-i',str(ROOT/'native/patches/darlingserver-mk-timer-arm-leeway.patch')],check=True,capture_output=True)
            new=protocol_table(source/'scripts'/original.name,p/'new')
            self.assertEqual({k:v for k,v in new.items() if k in old},old)
            self.assertEqual(set(new)-set(old), {'mk_timer_arm_leeway'})
            self.assertEqual(new['mk_timer_arm_leeway'],old['filesystem_identity']+1)
            header=(p/'new/rpc.internal.h').read_text()
            self.assertIn('Thread::syscallReturn(dtape_mk_timer_arm_leeway(_body.name, _body.expire_time, _body.mk_leeway, _body.mk_timer_flags))',header)
            self.assertIn('return mk_timer_arm_leeway_trap(&args);',header)

    def test_production_timer_flags3_expiry_and_lifecycle(self):
        source=(BASE/'source/darlingserver/duct-tape/xnu/osfmk/kern/mk_timer.c').read_text()
        source='\n'.join(line for line in source.splitlines() if not line.startswith('#include'))
        header=(WORK/'protocol/rpc.internal.h').read_text()
        start=header.index('\tint dtape_mk_timer_arm_leeway(uint32_t name',header.index('#define DSERVER_DTAPE_DEFS'))
        route=header[start:].split('\n\n',1)[0].replace(' \\\n','\n')
        # This is the final appended wrapper, no subsequent functions.
        route=route.replace('\\','').strip()
        rpc=(WORK/'protocol/rpc.c').read_text()
        rpc=rpc[rpc.index('int dserver_rpc_explicit_mk_timer_arm_leeway('):]
        entry=(ROOT/'native/mk_timer_arm_leeway.c').read_text()
        fixture=(ROOT/'tests/fixtures/mk_timer_host.c').read_text().replace('/* PRODUCTION_TIMER */',source).replace('/* GENERATED_ROUTE */',route).replace('/* GENERATED_CLIENT */',rpc+'\n'+entry)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'fixture.c').write_text(fixture)
            c=subprocess.run(['clang-18','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-sign-compare','-Wno-unused-variable','-Wno-unused-function','-fsanitize=undefined','-pthread','-I'+str(WORK/'protocol'),'-I'+str(WORK/'source/darlingserver/include'),str(p/'fixture.c'),'-o',str(p/'fixture')],capture_output=True,text=True)
            self.assertEqual(c.returncode,0,c.stderr)
            r=subprocess.run([str(p/'fixture')],capture_output=True,text=True,timeout=10)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertIn('expiry size=48',r.stdout)
            print(r.stdout,end='')

    def test_client_binding_changes_only_headers_and_linkedit(self):
        with tempfile.TemporaryDirectory() as tmp:
            metadata=bind_client(PARENT/'libsystem_kernel.dylib',Path(tmp)/'client')
            self.assertEqual(metadata['address'],0x9b798)
            self.assertEqual(metadata['target'],'_xsim_mk_timer_arm_leeway')


if __name__=='__main__':unittest.main()
