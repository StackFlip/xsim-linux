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
        # XNU ipc_pset.c:611-668 attaches without a thread and inherits through
        # kqwl_owner ?: servicer (kern_event.c:2048-2054); only a fixed
        # scheduling priority still has no backend.
        self.assertIn('if(loop->sched_priority)return 45;', change)
        self.assertNotIn('!loop->active', change)
        self.assertNotIn('!loop->servicer', change)
        self.assertIn('uint32_t inheritor=loop->owner?loop->owner:loop->servicer;', change)
        self.assertIn('sync_backend(1,loop->id,(uint32_t)event->ident,inheritor,0)', change)
        wl_change = text[text.index('static int workloop_change('):]
        wl_change = wl_change[:wl_change.index('\n}\n')]
        self.assertGreaterEqual(wl_change.count('sync_backend(9,loop->id,0,'), 2)
        deliver = text[text.index('static void *deliver('):]
        deliver = deliver[:deliver.index('\n}\n')]
        self.assertIn('job->error=sync_backend(3,job->loop->id,0,job->loop->servicer,(uintptr_t)&detail);', deliver)
        self.assertIn('.branch=XSIM_SYNC_IPC_BRANCH_BIND', deliver)
        # A servicer unbinds only if no external owner holds the loop, and clears itself under state_lock.
        done = deliver[deliver.index('done:'):]
        self.assertIn('if(!job->loop->owner)', done)
        self.assertLess(done.index('sync_backend(4,'), done.index('job->loop->servicer=0;'))
        self.assertLess(done.index('job->loop->servicer=0;'), done.index('unlock();'))
        header = (ROOT / 'native/workloop_sync_ipc_refusal.h').read_text()
        self.assertIn('XSIM_SYNC_IPC_BRANCH_BIND=8,', header)

    def test_external_owner_updates_sync_ipc_inheritor(self):
        c_fixture = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include "workloop.h"

int *__error(void) { return &errno; }
uint32_t mach_task_self_ = 1;
int __linux_syscall(int n, long a, long b, long c, long d, long e, long f)
{
    long r = syscall(n, a, b, c, d, e, f);
    return r == -1 ? -errno : (int)r;
}
enum { SEMS = 128 };
static struct { int used; unsigned count; pthread_mutex_t m; pthread_cond_t c; } sems[SEMS];
static pthread_mutex_t sem_table = PTHREAD_MUTEX_INITIALIZER;
int semaphore_create(uint32_t t, uint32_t *out, int p, int v)
{
    (void)t; (void)p;
    pthread_mutex_lock(&sem_table);
    for (int i = 1; i < SEMS; i++) if (!sems[i].used) {
        pthread_condattr_t a; pthread_condattr_init(&a); pthread_condattr_setclock(&a, CLOCK_MONOTONIC);
        pthread_mutex_init(&sems[i].m, 0); pthread_cond_init(&sems[i].c, &a);
        sems[i].used = 1; sems[i].count = (unsigned)v; *out = (uint32_t)i;
        pthread_mutex_unlock(&sem_table); return 0;
    }
    pthread_mutex_unlock(&sem_table); return 12;
}
int semaphore_destroy(uint32_t t, uint32_t s)
{
    (void)t;
    if (!s || s >= SEMS || !sems[s].used) return 15;
    pthread_mutex_lock(&sem_table);
    sems[s].used = 0; pthread_mutex_destroy(&sems[s].m); pthread_cond_destroy(&sems[s].c);
    pthread_mutex_unlock(&sem_table); return 0;
}
int semaphore_signal(uint32_t s)
{
    if (!s || s >= SEMS || !sems[s].used) return 15;
    pthread_mutex_lock(&sems[s].m); sems[s].count++; pthread_cond_signal(&sems[s].c);
    pthread_mutex_unlock(&sems[s].m); return 0;
}
int semaphore_wait(uint32_t s)
{
    if (!s || s >= SEMS || !sems[s].used) return 15;
    pthread_mutex_lock(&sems[s].m);
    while (!sems[s].count) pthread_cond_wait(&sems[s].c, &sems[s].m);
    sems[s].count--; pthread_mutex_unlock(&sems[s].m); return 0;
}
int semaphore_timedwait(uint32_t s, uint64_t wait)
{
    (void)s;
    struct timespec dl; clock_gettime(CLOCK_MONOTONIC, &dl);
    dl.tv_sec += (uint32_t)wait; dl.tv_nsec += (long)(wait >> 32);
    while (dl.tv_nsec >= 1000000000L) { dl.tv_sec++; dl.tv_nsec -= 1000000000L; }
    pthread_mutex_lock(&sems[s].m);
    while (!sems[s].count)
        if (pthread_cond_timedwait(&sems[s].c, &sems[s].m, &dl) == ETIMEDOUT && !sems[s].count) {
            pthread_mutex_unlock(&sems[s].m); return 49;
        }
    sems[s].count--; pthread_mutex_unlock(&sems[s].m); return 0;
}
static uint32_t mock_self_mach = 0x1003U;
uint32_t pthread_mach_thread_np(pthread_t t) { (void)t; return mock_self_mach; }
void _pthread_setspecific_static(unsigned long k, const void *v) { (void)k; (void)v; }
unsigned int _pthread_qos_class_decode(unsigned long p, int *rel, unsigned long *fl)
{
    if (rel) *rel = (signed char)(p & 0xff);
    if (fl) *fl = p & ~0xffffUL;
    return (unsigned int)((p >> 8) & 0xff);
}
unsigned long _pthread_qos_class_encode(unsigned int q, int r, unsigned long f)
{ return f | ((unsigned long)q << 8) | (unsigned long)(unsigned char)r; }
int thread_info(uint32_t t, int flv, int *info, unsigned int *cnt)
{
    (void)flv; (void)info; (void)cnt;
    return (t == 0x1003U || t == 0x2003U) ? 0 : 1;
}
void _simple_dprintf(int fd, const char *fmt, ...) { (void)fd; (void)fmt; }
int xsim_workqueue_pthread_create(void *th, void *(*fn)(void *), void *arg) { return pthread_create(th, 0, fn, arg); }
void xsim_kqueue_spawn_prepare(void) {}
void xsim_kqueue_spawn_parent(void) {}
void xsim_kqueue_spawn_child(void) {}
void *dlsym(void *h, const char *n) { (void)h; (void)n; return 0; }

struct kev { uint64_t ident; int16_t filter; uint16_t flags; uint32_t fflags; int64_t data; uint64_t udata, ext[2]; };
int xsim_kqueue_impl(void) { int p[2]; if (pipe(p)) return -1; close(p[1]); return p[0]; }
int xsim_kqueue_close(int fd) { return close(fd); }
void xsim_kqueue_closed_fd(int fd) { (void)fd; }
int xsim_kevent64_impl(int fd, const struct kev *ch, int nc, struct kev *ev, int ne, unsigned fl, const void *to)
{ (void)fd; (void)ch; (void)nc; (void)ev; (void)ne; (void)fl; (void)to; return 0; }

int xsim_workloop_sync_ipc_rpc(uint32_t name, int *error, uint64_t *state)
{ (void)name; *error = 45; *state = 0x10400040000ULL; return 0; }

struct backend_call { uint32_t op; uint64_t id; uint32_t name; uint32_t servicer; };
static struct backend_call calls[32];
static int ncalls;
static int fail_next_update_inheritor;

int xsim_workloop_sync_ipc_backend_rpc(uint32_t op, uint64_t id, uint32_t name, uint32_t servicer, uint64_t out)
{
    (void)out;
    if (op == 6 || op == 8) return 0;
    if (ncalls < 32) calls[ncalls++] = (struct backend_call){op, id, name, servicer};
    if (op == 9 && fail_next_update_inheritor) {
        fail_next_update_inheritor = 0;
        return 45;
    }
    return 0;
}

static void cb(uint64_t *id, void **ev, int *cnt) { (void)id; (void)ev; *cnt = 0; }

#define ASSERT(cond) do { if (!(cond)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #cond); return 1; } } while (0)

int main(void)
{
    ASSERT(xsim_workloop_setup(cb, 0) == 0);
    const uint64_t WL = 0x55aaULL;
    struct xsim_kevent_qos out[2];
    struct xsim_workloop_snapshot snap;

    /* 1. ATTACH while owner=0, servicer=0 sends op=1, servicer=0 */
    struct xsim_kevent_qos ev1 = {.ident = 0x111U, .filter = -17, .flags = 1 | 8, .fflags = 0x80000000U};
    long r = xsim_sys_kevent_id(WL, &ev1, 1, out, 2, 0, 0, 0x400 | 1 | 2);
    ASSERT(r == 0);
    ASSERT(ncalls == 1 && calls[0].op == 1 && calls[0].name == 0x111U && calls[0].servicer == 0);

    /* 2. DISCOVER_OWNER discovering external owner O=0x1003 sends op=9, servicer=0x1003 and returns 0 */
    uint64_t owner_word = 0x1003ULL;
    struct xsim_kevent_qos ev2 = {
        .ident = WL + 1, .filter = -17, .flags = 1 | 8, .fflags = 0x88,
        .ext = {0, (uintptr_t)&owner_word, ~3ULL, owner_word}
    };
    r = xsim_sys_kevent_id(WL, &ev2, 1, out, 2, 0, 0, 0x400 | 1 | 2);
    ASSERT(r == 0);
    ASSERT(ncalls == 2 && calls[1].op == 9 && calls[1].id == WL && calls[1].servicer == 0x1003U);
    ASSERT(xsim_workloop_inspect(WL, &snap) == 0 && snap.owner == 0x1003U);
    unsigned int notes_before = snap.notes;

    /* 3. Second ATTACH while owner=0x1003 sends op=1, servicer=0x1003 */
    struct xsim_kevent_qos ev3 = {.ident = 0x222U, .filter = -17, .flags = 1 | 8, .fflags = 0x80000000U};
    r = xsim_sys_kevent_id(WL, &ev3, 1, out, 2, 0, 0, 0x400 | 1 | 2);
    ASSERT(r == 0);
    ASSERT(ncalls == 3 && calls[2].op == 1 && calls[2].name == 0x222U && calls[2].servicer == 0x1003U);
    ASSERT(xsim_workloop_inspect(WL, &snap) == 0);
    unsigned int notes_after_attach = snap.notes;

    /* 4. END_OWNER by O=0x1003 sends op=9, servicer=0 and clears loop->owner */
    mock_self_mach = 0x1003U;
    struct xsim_kevent_qos ev4 = {.ident = WL + 1, .filter = -17, .flags = 8, .fflags = 0x28};
    r = xsim_sys_kevent_id(WL, &ev4, 1, out, 2, 0, 0, 0x400 | 1 | 2);
    ASSERT(r == 0);
    ASSERT(ncalls == 4 && calls[3].op == 9 && calls[3].id == WL && calls[3].servicer == 0);
    ASSERT(xsim_workloop_inspect(WL, &snap) == 0 && snap.owner == 0 && snap.notes == notes_after_attach);

    /* 5. If op=9 fails with 45, DISCOVER_OWNER returns receipt data=45 and does NOT mutate loop->owner or leak a note */
    fail_next_update_inheritor = 1;
    uint64_t owner_word2 = 0x2003ULL;
    struct xsim_kevent_qos ev5 = {
        .ident = WL + 99, .filter = -17, .flags = 1 | 8, .fflags = 0x88,
        .ext = {0, (uintptr_t)&owner_word2, ~3ULL, owner_word2}
    };
    r = xsim_sys_kevent_id(WL, &ev5, 1, out, 2, 0, 0, 0x400 | 1 | 2);
    ASSERT(r == 1 && (out[0].flags & 0x4000) && out[0].data == 45);
    ASSERT(ncalls == 5 && calls[4].op == 9 && calls[4].servicer == 0x2003U);
    ASSERT(xsim_workloop_inspect(WL, &snap) == 0 && snap.owner == 0 && snap.notes == notes_after_attach && notes_after_attach == notes_before + 1);

    (void)xsim_workloop_destroy(WL);
    return 0;
}
'''
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            tmp_path = Path(tmp)
            flags = ['-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-I', str(ROOT / 'native')]
            (tmp_path / 'fixture.c').write_text(c_fixture)
            for cmd in (
                ['clang-19', '-std=c11', '-ffreestanding', *flags, '-DXSIM_SYNC_IPC_VALIDATION',
                 '-DXSIM_SYNC_IPC_BACKEND', '-c', str(ROOT / 'native/workloop.c'),
                 '-o', str(tmp_path / 'workloop.o')],
                ['clang-19', '-std=gnu11', *flags, '-c', str(tmp_path / 'fixture.c'),
                 '-o', str(tmp_path / 'fixture.o')],
                ['clang-19', str(tmp_path / 'fixture.o'), str(tmp_path / 'workloop.o'), '-lpthread',
                 '-o', str(tmp_path / 'fixture')],
            ):
                comp = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(comp.returncode, 0, comp.stdout + comp.stderr)
            res = subprocess.run([str(tmp_path / 'fixture')], capture_output=True, text=True, timeout=20)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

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
