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

if __name__ == '__main__':
    unittest.main()
