"""The sync-IPC refusal record keeps its observer layout and classifies refusals."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]

class WorkloopSyncIpcRefusalTests(unittest.TestCase):
    def test_layout_gate_mask_and_fatal_answers(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            source = Path(tmp) / 'fixture.c'
            binary = Path(tmp) / 'fixture'
            source.write_text(r'''
#include <stddef.h>
#include "workloop_sync_ipc_refusal.h"
#define AT(field,offset) if(offsetof(struct xsim_sync_ipc_refusal,field)!=offset)return __LINE__;
int main(void) {
    AT(magic,0) AT(count,8) AT(branch,16) AT(error,20) AT(gate,24) AT(current,28)
    AT(loop_id,32) AT(ident,40) AT(flags,48) AT(fflags,52) AT(xflags,56) AT(owner,64)
    AT(servicer,68) AT(active,72) AT(sched_priority,76) AT(validation,80) AT(backend,84)
    AT(port_state,88) AT(inspect_error,96) AT(pid,100) AT(inspect,104) AT(current_tid,136)
    AT(current_priority,140) AT(current_policy,144) AT(servicer_tid,148)
    AT(servicer_priority,152) AT(servicer_policy,156) AT(base_nice,160) AT(realtime_sec,168)
    if(xsim_sync_ipc_gate(0,1,7,0))return 100;
    if(xsim_sync_ipc_gate(5,1,7,0)!=XSIM_SYNC_IPC_GATE_OWNER)return 101;
    if(xsim_sync_ipc_gate(0,0,7,0)!=XSIM_SYNC_IPC_GATE_INACTIVE)return 102;
    if(xsim_sync_ipc_gate(0,1,0,0)!=XSIM_SYNC_IPC_GATE_NO_SERVICER)return 103;
    if(xsim_sync_ipc_gate(0,1,7,47)!=XSIM_SYNC_IPC_GATE_SCHED_PRIORITY)return 104;
    if(xsim_sync_ipc_gate(5,0,0,47)!=15)return 105;
    /* libdispatch accepts 0 and ENOENT; every other answer traps. */
    if(xsim_sync_ipc_fatal(0) || xsim_sync_ipc_fatal(2))return 106;
    if(!xsim_sync_ipc_fatal(45) || !xsim_sync_ipc_fatal(22) || !xsim_sync_ipc_fatal(5) || !xsim_sync_ipc_fatal(12))return 107;
    return 0;
}
''')
            subprocess.run(['cc','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(source),'-o',str(binary)],check=True)
            result = subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_recording_never_replaces_an_answer(self):
        text = (ROOT / 'native/workloop.c').read_text()
        body = text[text.index('static void record_refusal('):]
        body = body[:body.index('\n}\n')]
        # The record function is void and only stores diagnostics.
        self.assertNotIn('return ', body)
        change = text[text.index('static int workloop_change('):]
        change = change[:change.index('\n}\n')]
        self.assertIn('if(xsim_sync_ipc_fatal(error))record_refusal(loop,event,&trace,error);\n        return error;', change)
        self.assertEqual(len(re.findall(r'record_refusal\(loop,event,&trace,45\);return 45;', change)), 1)

    def test_unbound_loop_attaches_and_next_servicer_binds(self):
        text = (ROOT / 'native/workloop.c').read_text()
        change = text[text.index('static int sync_ipc_change('):]
        change = change[:change.index('\n}\n')]
        # XNU ipc_pset.c:611-668 attaches without a thread; only an owner
        # inheritor or a fixed scheduling priority still has no backend.
        self.assertIn('if(loop->owner || loop->sched_priority)return 45;', change)
        self.assertNotIn('!loop->active', change)
        self.assertNotIn('!loop->servicer', change)
        self.assertIn('sync_backend(1,loop->id,(uint32_t)event->ident,loop->servicer,0)', change)
        deliver = text[text.index('static void *deliver('):]
        deliver = deliver[:deliver.index('\n}\n')]
        self.assertIn('job->error=sync_backend(3,job->loop->id,0,job->loop->servicer,0);', deliver)
        self.assertIn('.branch=XSIM_SYNC_IPC_BRANCH_BIND', deliver)
        # A servicer that has unbound clears itself under the state lock.
        done = deliver[deliver.index('done:'):]
        self.assertLess(done.index('sync_backend(4,'), done.index('job->loop->servicer=0;'))
        self.assertLess(done.index('job->loop->servicer=0;'), done.index('unlock();'))
        header = (ROOT / 'native/workloop_sync_ipc_refusal.h').read_text()
        self.assertIn('XSIM_SYNC_IPC_BRANCH_BIND=8,', header)

    def test_server_unbound_attach_patch(self):
        base = ROOT / 'native/workloop_sync_ipc_backend_v53.c'
        candidate = ROOT / 'native/workloop_sync_ipc_backend_v64.c'
        patch = ROOT / 'native/patches/darlingserver-workloop-sync-ipc-unbound-v64.patch'
        self.assertEqual(re.findall(r'^\+\+\+ b/(\S+)', patch.read_text(), re.M), ['duct-tape/src/sync-ipc-backend.c'])
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            target = Path(tmp) / 'duct-tape/src/sync-ipc-backend.c'
            target.parent.mkdir(parents=True)
            target.write_bytes(base.read_bytes())
            subprocess.run(['git', 'apply', '--unsafe-paths', '--directory', '', str(patch)], cwd=tmp, check=True)
            self.assertEqual(target.read_bytes(), candidate.read_bytes())
        text = candidate.read_text()
        self.assertIn('bool unbound=op==ATTACH && !servicer;', text)
        # Every check that needs the supplied servicer is skipped only when unbound.
        self.assertEqual(text.count('supplied->base_pri'), 2)
        self.assertEqual(text.count('if(!unbound && ((donation && donation->ts_priority>supplied->base_pri)'), 1)
        self.assertEqual(text.count('(!unbound &&\n                ((donation && donation->ts_priority>supplied->base_pri)'), 1)
        self.assertIn('if(!unbound && target_live(supplied,task))error=45;', text)
        # An existing bound owner other than the (null) supplied thread still refuses.
        self.assertIn('if(loop && loop->queue.kqwl_owner && loop->queue.kqwl_owner!=supplied){', text)
        # BIND keeps every v53 check.
        bind = text[text.index('    if(op==BIND) {'):text.index('/* Validate and retain')]
        self.assertIn('current->base_pri', bind)
        self.assertIn('dtape_sync_ipc_linux_policy', bind)

if __name__ == '__main__':
    unittest.main()
