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
    /* Version 2 names the former reserved fields; offsets are unchanged. */
    AT(bind_turnstile,50) AT(bind_donor_tid,60) AT(bind_check,164)
    if(XSIM_SYNC_IPC_REFUSAL_VERSION!=2 || XSIM_SYNC_IPC_BIND_DONOR_NICE!=6 || XSIM_SYNC_IPC_BIND_TARGET!=7)return 99;
    if(offsetof(struct xsim_sync_ipc_bind_detail,donor_priority)!=12 || offsetof(struct xsim_sync_ipc_bind_detail,base_pri)!=28)return 98;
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
        self.assertIn('job->error=sync_backend(3,job->loop->id,0,job->loop->servicer,(uintptr_t)&detail);', deliver)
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

    def test_servicer_takes_donor_nice_before_bind(self):
        text = (ROOT / 'native/workloop.c').read_text()
        deliver = text[text.index('static void *deliver('):]
        deliver = deliver[:deliver.index('\n}\n')]
        # The donor query and the nice change precede BIND under the same lock order.
        self.assertLess(deliver.index('donated_nice(job->loop->id,nice)'), deliver.index('__linux_syscall(141,0,0,nice,0,0,0)'))
        self.assertLess(deliver.index('__linux_syscall(141,0,0,nice,0,0,0)'), deliver.index('sync_backend(3,'))
        # A refused lowering is still only the v62 EACCES rule; BIND decides.
        self.assertIn('job->error=xsim_workloop_nice_error(result);', deliver)
        donated = text[text.index('static int donated_nice('):]
        donated = donated[:donated.index('\n}\n')]
        # Never raises nice above the request and never invents a donor.
        self.assertIn('return donor<nice?donor:nice;', donated)
        self.assertIn('detail.check<=0', donated)
        self.assertNotIn('__linux_syscall', donated)

    def test_server_bind_names_check_without_changing_answers(self):
        base = ROOT / 'native/workloop_sync_ipc_backend_v64.c'
        candidate = ROOT / 'native/workloop_sync_ipc_backend_v65.c'
        linux_base = ROOT / 'native/workloop_sync_ipc_linux_v53.cpp'
        linux = ROOT / 'native/workloop_sync_ipc_linux_v65.cpp'
        patch = ROOT / 'native/patches/darlingserver-workloop-sync-ipc-bind-v65.patch'
        self.assertEqual(re.findall(r'^\+\+\+ b/(\S+)', patch.read_text(), re.M),
                         ['duct-tape/src/sync-ipc-backend.c', 'src/sync-ipc-linux.cpp'])
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            target = Path(tmp) / 'duct-tape/src/sync-ipc-backend.c'
            target.parent.mkdir(parents=True)
            target.write_bytes(base.read_bytes())
            (Path(tmp) / 'src').mkdir()
            (Path(tmp) / 'src/sync-ipc-linux.cpp').write_bytes(linux_base.read_bytes())
            subprocess.run(['git', 'apply', '--unsafe-paths', '--directory', '', str(patch)], cwd=tmp, check=True)
            self.assertEqual(target.read_bytes(), candidate.read_bytes())
            self.assertEqual((Path(tmp) / 'src/sync-ipc-linux.cpp').read_bytes(), linux.read_bytes())
        text = candidate.read_text()
        bind = text[text.index('    if(op==BIND) {'):text.index('/* Validate and retain')]
        # Every v64 refusal still answers 45 and still binds only after all checks.
        self.assertEqual(bind.count('error=45;'), 3)  # owner, loop-level, per-note
        self.assertIn('loop->queue.kqwl_turnstile->ts_priority>current->base_pri', bind)
        self.assertIn('donation && donation->ts_priority>current->base_pri', bind)
        self.assertLess(bind.rindex('goto bind_out;'), bind.index('bind_thread(loop,current);'))
        self.assertIn('(void)copyout(&detail,output,sizeof(detail));', bind)
        donation = text[text.index('    if(op==DONATION) {'):text.index('    if(op==DESTROY) {')]
        # The donor query is read-only.
        for mutation in ('bind_thread', 'release_loop', 'free(', 'filt_wl', 'setpriority', 'ipc_port_adjust'):
            self.assertNotIn(mutation, donation)
        cpp = linux.read_text()
        self.assertIn('return values[3]>values[1] ? 6 : 0;', cpp)
        self.assertIn('return dtape_sync_ipc_linux_check(owner_context,donor_context,values)?45:0;', cpp)
        self.assertNotIn('setpriority', cpp)

    def test_server_attach_relinks_a_workloop_linked_reply(self):
        base = ROOT / 'native/workloop_sync_ipc_backend_v65.c'
        candidate = ROOT / 'native/workloop_sync_ipc_backend_v67.c'
        patch = ROOT / 'native/patches/darlingserver-workloop-sync-ipc-relink-v67.patch'
        self.assertEqual(re.findall(r'^\+\+\+ b/(\S+)', patch.read_text(), re.M), ['duct-tape/src/sync-ipc-backend.c'])
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            target = Path(tmp) / 'duct-tape/src/sync-ipc-backend.c'
            target.parent.mkdir(parents=True)
            target.write_bytes(base.read_bytes())
            subprocess.run(['git', 'apply', '--unsafe-paths', '--directory', '', str(patch)], cwd=tmp, check=True)
            self.assertEqual(target.read_bytes(), candidate.read_bytes())
        text = candidate.read_text()
        helper = text[text.index('static bool attachable_link('):]
        helper = helper[:helper.index('\n}\n')]
        # Exactly the two measured states; PORT, STASH and RCV_THREAD stay 45.
        self.assertEqual(re.findall(r'PORT_SYNC_LINK_\w+', helper),
                         ['PORT_SYNC_LINK_NO_LINKAGE', 'PORT_SYNC_LINK_WORKLOOP_KNOTE'])
        attach = text[text.index('/* Validate and retain'):]
        self.assertNotIn('!=PORT_SYNC_LINK_NO_LINKAGE', attach)
        self.assertEqual(attach.count('!attachable_link(port)'), 2)  # first check and revalidation
        self.assertIn('if(port->ip_sync_link_state==PORT_SYNC_LINK_ANY){error=2;', attach)
        # Liveness, donor policy and the revalidated link state all precede the one XNU relink call.
        adjust = attach.index('ipc_port_adjust_special_reply_port_locked(')
        self.assertEqual(attach.count('ipc_port_adjust_special_reply_port_locked('), 1)
        self.assertLess(attach.rindex('target_live(supplied,task)'), adjust)
        self.assertLess(attach.rindex('dtape_sync_ipc_linux_policy('), adjust)
        self.assertLess(attach.rindex('!attachable_link(port)'), adjust)
        self.assertIn('IPC_PORT_ADJUST_SR_LINK_WORKLOOP', attach[adjust:adjust + 120])
        # The old knote is never touched here; only its own detach can neuter it.
        self.assertNotIn('ip_sync_inheritor_knote', attach)
        probe = (ROOT / 'native/workloop_sync_ipc_probe.c').read_text()
        for mode in ('--relinked-reply-handoff', '--relinked-reply-priority-refusal'):
            self.assertIn(mode, probe)

if __name__ == '__main__':
    unittest.main()
