"""Qualify selected lifecycle intervals before observing original processes."""
import struct
from types import SimpleNamespace
import unittest

from tools.lifecycle_process_capture import LifecycleProcessCapture
import test_bootstrap_port_observer as bootstrap_fixture


class LifecycleProcessObserverTests(unittest.TestCase):
    def fixture(self):
        self.reads, self.data = [], {}
        self.origin, self.worker = (1, 2, 0), (1, 3, 0)
        self.lower, self.stack, self.heap = 0x2000, 0x1ed8, 0x5000
        self.byref, self.forwarded = 0x6000, 0x6100
        self.captures = [0x333, 0x444, 0x555, 0x666]
        self.put(0x7000, b'_executeLifecycleEventForIdentity:sync:withBlock:\0')
        self.put(0x7100, b'_lifecycleQueue_addProcessWithInstance:properties:\0')
        self.put(0x7200, b'taskNameForPID:\0')
        self.put(0x7300, b'auditToken\0')
        self.put(0x7400, b'mach-task-name\0')
        self.put(0x1f20, struct.pack('<Q', self.captures[3]))
        self.set_byref(self.byref, self.byref)
        self.set_block(self.stack, self.byref)

        def memory(address, size):
            self.reads.append((address, size))
            for base, raw in self.data.items():
                if base <= address and address + size <= base + len(raw):
                    return raw[address-base:address-base+size]
            raise ValueError('fixture unreadable address '+hex(address))

        entry = dict(arguments=dict(receiver=0x333, identifier=0x444, flag=1),
                     identity_receiver=0x555, identity_result=0x777, properties_slot=0x1f20)
        self.scope = dict(id=9, frame=0x3000, selected=True, callback_active=True,
                          fresh_audit_token=[1, 2, 3, 4, 5, 77, 88, 99],
                          lower_frames={self.lower: entry})
        metadata = dict(target_namespace_pid=77, requestor_namespace_pid=88,
                        block_invoke=dict(image_suffix='/fixture', file_offset=0x100),
                        add_return=dict(image_suffix='/fixture', file_offset=0x200),
                        task_return=dict(image_suffix='/fixture', file_offset=0x300))
        self.capture = LifecycleProcessCapture(metadata, memory,
            lambda: '8000-9000 r-xp 00000000 00:00 1 /fixture',
            SimpleNamespace(checkins={self.origin: {0x3000: self.scope}}))
        self.regs = dict(rbp=self.lower, rsp=0x1e00, rdi=0x333, rsi=0x7000,
                         rdx=0x777, rcx=1, r8=self.stack, rax=0)
        return self.capture

    def put(self, address, raw):
        self.data[address] = raw

    def set_byref(self, address, forwarding, result=0):
        raw = bytearray(48)
        struct.pack_into('<Q', raw, 8, forwarding)
        struct.pack_into('<I', raw, 20, 48)
        struct.pack_into('<Q', raw, 40, result)
        self.put(address, bytes(raw))

    def set_block(self, address, byref, captures=None, invoke=0x8100):
        self.put(address, struct.pack('<9Q', 0, 0, invoke, 0,
                                      *(captures or self.captures), byref))

    def begin(self):
        result = self.capture.capture('lifecycle-call', self.regs, self.origin)
        self.assertIsNotNone(result)
        self.assertNotIn('refused', result)
        return result

    def copied_worker(self):
        self.begin()
        self.set_byref(self.byref, self.forwarded)
        self.set_byref(self.forwarded, self.forwarded, 0x999)
        self.set_block(self.heap, self.forwarded)
        regs = dict(self.regs, rdi=self.heap, rsp=0x4008)
        result = self.capture.capture('block-entry', regs, self.worker)
        self.assertIsNotNone(result)
        self.assertNotIn('refused', result)
        return result, dict(regs, rbp=0x4000)

    def add_task(self):
        _, regs = self.copied_worker()
        regs.update(rdi=0x333, rsi=0x7100, rdx=0x555, rcx=0x666)
        self.assertIsNotNone(self.capture.capture('add-call', regs, self.worker))
        self.put(0x3e08, struct.pack('<Q', 0x8200))
        regs['rsp'] = 0x3e08
        self.assertIsNotNone(self.capture.capture('add-entry', regs, self.worker))
        regs.update(rbp=0x3e00, rdi=0x888, rsi=0x7200, rdx=77)
        self.assertIsNotNone(self.capture.capture('task-call', regs, self.worker))
        self.put(0x3c08, struct.pack('<Q', 0x8300))
        regs['rsp'] = 0x3c08
        self.assertIsNotNone(self.capture.capture('task-entry', regs, self.worker))
        return dict(regs, rbp=0x3c00)

    def test_copied_worker_requires_capture_tuple_invoke_and_live_forwarding(self):
        self.fixture()
        result, _ = self.copied_worker()
        self.assertTrue(result['copied_block'])
        self.assertEqual(result['execution_thread'], list(self.worker))
        self.assertEqual(result['origin_thread'], list(self.origin))
        self.assertEqual(result['block']['byref']['address'], self.forwarded)
        for index in range(4):
            with self.subTest(capture=index):
                different = list(self.captures)
                different[index] += 1
                self.set_block(self.heap, self.forwarded, different)
                self.assertIsNone(self.capture.capture('block-entry',
                    dict(self.regs, rdi=self.heap), self.worker))
        self.set_block(self.heap, self.forwarded, invoke=0x8101)
        result = self.capture.capture('block-entry', dict(self.regs, rdi=self.heap), self.worker)
        self.assertIn('invoke', result['refused'])
        self.set_byref(0x6200, 0x6200)
        self.set_block(self.heap, 0x6200)
        self.assertIsNone(self.capture.capture('block-entry', dict(self.regs, rdi=self.heap), self.worker))

    def test_forwarding_cycle_unreadable_and_wrong_extent_refuse(self):
        for kind in ('cycle', 'unreadable', 'extent'):
            with self.subTest(kind=kind):
                self.fixture()
                if kind == 'cycle':
                    self.set_byref(self.byref, self.forwarded)
                    self.set_byref(self.forwarded, self.byref)
                elif kind == 'unreadable':
                    del self.data[self.byref]
                else:
                    raw = bytearray(self.data[self.byref])
                    struct.pack_into('<I', raw, 20, 40)
                    self.put(self.byref, bytes(raw))
                result = self.capture.capture('lifecycle-call', self.regs, self.origin)
                self.assertIn('refused', result)
                self.assertEqual(self.capture.summary()['scopes_begun'], 0)

    def test_repeated_refusals_share_record_limit(self):
        self.fixture()
        self.capture.metadata['maximum_records'] = 2
        del self.data[self.byref]
        for _ in range(2):
            self.assertIn('refused', self.capture.capture('lifecycle-call', self.regs, self.origin))
        self.assertIsNone(self.capture.capture('lifecycle-call', self.regs, self.origin))
        self.assertEqual(self.capture.summary()['records_emitted'], 2)
        self.assertEqual(self.capture.summary()['counts']['record-limit'], 1)

    def test_origin_requires_selected_scope_exact_identity_selector_and_stack_block(self):
        self.fixture()
        for changed in (dict(rdi=0x334), dict(rdx=0), dict(rdx=0x778),
                        dict(rcx=0), dict(rsi=0x7100)):
            with self.subTest(changed=changed):
                self.assertIsNone(self.capture.capture('lifecycle-call', dict(self.regs, **changed), self.origin))
        self.set_block(self.heap, self.byref)
        self.assertIsNone(self.capture.capture('lifecycle-call', dict(self.regs, r8=self.heap), self.origin))
        for field in ('selected', 'callback_active'):
            self.scope[field] = False
            self.assertIsNone(self.capture.capture('lifecycle-call', self.regs, self.origin))
            self.scope[field] = True
        self.scope['fresh_audit_token'][5] = 78
        self.assertIsNone(self.capture.capture('lifecycle-call', self.regs, self.origin))
        self.assertEqual(self.capture.summary()['scopes_begun'], 0)

    def test_closed_interval_rejects_late_worker_without_memory_reads(self):
        self.fixture()
        _, regs = self.copied_worker()
        result = self.capture.capture('lifecycle-result', self.regs, self.origin)
        self.assertTrue(result['interval_closed'])
        self.assertEqual(result['forwarded_result']['result'], 0x999)
        reads = list(self.reads)
        for action in ('block-entry', 'add-call', 'block-cache-result'):
            self.assertIsNone(self.capture.capture(action, regs, self.worker))
        self.assertEqual(self.reads, reads)
        self.assertEqual(self.capture.summary()['remaining_intervals'], 0)

    def test_public_task_name_and_audit_slots_require_actual_port_and_flavor(self):
        self.fixture()
        regs = self.add_task()
        self.capture.capture('precheck-call', dict(regs, rdi=77), self.worker)
        self.capture.capture('precheck-result', dict(regs, rax=0x101), self.worker)
        regs.update(rdi=0x888, rsi=77, rsp=0x3a08)
        self.assertIsNotNone(self.capture.capture('task-init-entry', regs, self.worker))
        regs.update(rbp=0x3a00, rdi=0x123, rdx=0x39dc)
        self.put(0x39dc, struct.pack('<I', 0))
        for changed in (dict(rsi=78), dict(rdx=0x39d8)):
            self.assertIsNone(self.capture.capture('task-mach-call', dict(regs, **changed), self.worker))
        result = self.capture.capture('task-mach-call', regs, self.worker)
        self.assertEqual(result['output_before']['bytes'], '00000000')
        self.put(0x39dc, struct.pack('<I', 0x1234))
        result = self.capture.capture('task-mach-result', dict(regs, rax=0), self.worker)
        self.assertEqual(result['actual_name_port'], 0x1234)
        self.put(0x39b0, bytes(32))
        self.put(0x39d8, struct.pack('<I', 8))
        regs.update(rdi=0x1234, rsi=15, rdx=0x39b0, rcx=0x39d8)
        for changed in (dict(rdi=0x1235), dict(rsi=14), dict(rdx=0x39b8), dict(rcx=0x39d0)):
            self.assertIsNone(self.capture.capture('task-audit-call', dict(regs, **changed), self.worker))
        self.put(0x39d8, struct.pack('<I', 7))
        self.assertIsNone(self.capture.capture('task-audit-call', regs, self.worker))
        self.put(0x39d8, struct.pack('<I', 8))
        self.assertIsNotNone(self.capture.capture('task-audit-call', regs, self.worker))
        actual = [1, 2, 3, 4, 5, 77, 88, 99]
        self.put(0x39b0, struct.pack('<8I', *actual))
        result = self.capture.capture('task-audit-result', dict(regs, rax=5), self.worker)
        self.assertEqual(result['result_signed32'], 5)
        self.assertEqual(struct.unpack('<8I', bytes.fromhex(result['output_after']['bytes'])), tuple(actual))

    def test_rendered_lifecycle_worker_task_precheck_sandbox_and_nil_with_signals(self):
        helper = bootstrap_fixture.BootstrapPortObserverTests('test_resolver_pid_properties_service_and_scoped_mach_with_signals')

        def target(binary, symbols, definitions):
            site = lambda name: dict(image_suffix=str(binary), file_offset=symbols[name]-0x400000)
            return dict(lifecycle_process=dict(target_namespace_pid=77, requestor_namespace_pid=88,
                site_actions={name: action for name, (_, action) in LIFECYCLE_DEFINITIONS.items()},
                block_invoke=site('fixture_lifecycle_invoke'), add_return=site('fixture_add_return'),
                task_return=site('fixture_task_return')))

        def check(record, output):
            values = [r['lifecycle_process_capture'] for r in record['sites'] if 'lifecycle_process_capture' in r]
            self.assertFalse([v for v in values if 'refused' in v], values)
            by_action = {v['action']: v for v in values}
            self.assertEqual(set(by_action), {action for _, action in LIFECYCLE_DEFINITIONS.values()})
            for action in by_action:
                self.assertEqual(sum(v['action'] == action for v in values), 2, action)
            self.assertEqual(record['lifecycle_process_summary']['scopes_begun'], 2)
            block = by_action['block-entry']
            self.assertTrue(block['copied_block'])
            self.assertNotEqual(block['execution_thread'], block['origin_thread'])
            self.assertEqual(by_action['precheck-result']['precheck_low_al'], 0)
            self.assertEqual(by_action['sandbox-call']['actual_checking_pid'], 88)
            self.assertEqual(by_action['sandbox-result']['signed_result'], 1)
            self.assertTrue(by_action['task-result']['task_name_is_null'])
            self.assertTrue(by_action['audit-result']['audit_is_null'])
            self.assertTrue(by_action['lifecycle-result']['interval_closed'])
            self.assertEqual(record['lifecycle_process_summary']['remaining_intervals'], 0)
            self.assertIn('lifecycle worker joined', output)

        helper.run_signal_fixture(True, True, True, True, True, True, True, True,
            source_override=LIFECYCLE_SOURCE, extra_definitions=LIFECYCLE_DEFINITIONS,
            extra_target=target, assert_capture=check)


# This is a host-only synthetic ABI fixture. Its constants are fixture data,
# and are never used as answers for an original Apple process.
LIFECYCLE_EXTRA = r'''
#include <stdlib.h>
typedef struct { uint64_t isa,forwarding; uint32_t flags,size; uint64_t keep,dispose,result; } LifecycleByref;
typedef struct { uint64_t isa,flags,invoke,descriptor,captures[4],byref; } LifecycleBlock;
static const char lifecycle_selector[]="_executeLifecycleEventForIdentity:sync:withBlock:";
static const char lifecycle_add_selector[]="_lifecycleQueue_addProcessWithInstance:properties:";
static const char lifecycle_task_selector[]="taskNameForPID:";
static const char lifecycle_audit_selector[]="auditToken";
static const char lifecycle_sandbox_operation[]="mach-task-name";
extern void fixture_lifecycle_invoke(LifecycleBlock *);
extern void fixture_lifecycle_add(void *,const char *,uint64_t,uint64_t);
extern uint64_t fixture_lifecycle_task(void *,const char *,int);
extern int fixture_lifecycle_permission(void);
static LifecycleBlock *lifecycle_copy;
static void fixture_prepare_lifecycle(LifecycleBlock *block,uint64_t manager,uint64_t identifier,uint64_t handle,uint64_t properties) {
    LifecycleByref *original=calloc(1,sizeof(*original)),*forwarded=calloc(1,sizeof(*forwarded));
    original->size=forwarded->size=48;
    original->forwarding=(uint64_t)forwarded; forwarded->forwarding=(uint64_t)forwarded;
    *block=(LifecycleBlock){0,0,(uint64_t)fixture_lifecycle_invoke,0,{manager,identifier,handle,properties},(uint64_t)original};
    lifecycle_copy=malloc(sizeof(*block)); *lifecycle_copy=*block;
    lifecycle_copy->byref=(uint64_t)forwarded;
}
static void *fixture_lifecycle_worker(void *block) { fixture_lifecycle_invoke(block); return 0; }
static void fixture_execute_lifecycle(void *manager,const char *selector,void *identity,int sync,LifecycleBlock *block) {
    pthread_t worker; pthread_create(&worker,0,fixture_lifecycle_worker,lifecycle_copy); pthread_join(worker,0);
    printf("lifecycle worker joined\n"); fflush(stdout);
}
__asm__(
".text\n.global fixture_lifecycle_invoke\nfixture_lifecycle_invoke:\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\nsub $8,%rsp\nmov %rdi,%rbx\n"
"mov 32(%rbx),%rdi\nlea lifecycle_add_selector(%rip),%rsi\nmov 48(%rbx),%rdx\nmov 56(%rbx),%rcx\n"
".global fixture_add_call\nfixture_add_call:\nnop\ncall fixture_lifecycle_add\n"
".global fixture_add_return\nfixture_add_return:\nnop\n"
"add $8,%rsp\npop %rbx\nleave\nret\n"
".global fixture_lifecycle_add\nfixture_lifecycle_add:\npush %rbp\nmov %rsp,%rbp\n"
"mov $0x123,%edi\nlea lifecycle_task_selector(%rip),%rsi\nmov $77,%edx\n"
".global fixture_task_call\nfixture_task_call:\nnop\ncall fixture_lifecycle_task\n"
".global fixture_task_return\nfixture_task_return:\nnop\nmov %rax,%rdi\nlea lifecycle_audit_selector(%rip),%rsi\n"
".global fixture_audit_call\nfixture_audit_call:\nnop\nxor %eax,%eax\n"
".global fixture_audit_result\nfixture_audit_result:\nnop\n"
".global fixture_lifecycle_nil\nfixture_lifecycle_nil:\nnop\nleave\nret\n"
".global fixture_lifecycle_task\nfixture_lifecycle_task:\npush %rbp\nmov %rsp,%rbp\nmov $77,%edi\n"
".global fixture_precheck_call\nfixture_precheck_call:\nnop\ncall fixture_lifecycle_permission\n"
".global fixture_precheck_result\nfixture_precheck_result:\nnop\n"
".global fixture_precheck_denied\nfixture_precheck_denied:\nnop\nxor %eax,%eax\nleave\nret\n"
".global fixture_lifecycle_permission\nfixture_lifecycle_permission:\npush %rbp\nmov %rsp,%rbp\n"
"mov $88,%edi\nlea lifecycle_sandbox_operation(%rip),%rsi\nmov $0,%edx\n"
".global fixture_sandbox_call\nfixture_sandbox_call:\nnop\nmov $1,%eax\n"
".global fixture_sandbox_result\nfixture_sandbox_result:\nnop\nxor %eax,%eax\nleave\nret\n");
'''

LIFECYCLE_SOURCE = bootstrap_fixture.RESOLVER_SOURCE.replace('int main(', LIFECYCLE_EXTRA+'\nint main(')
LIFECYCLE_SOURCE = LIFECYCLE_SOURCE.replace(r'sub $0xb8,%rsp', r'sub $0x158,%rsp').replace(
    r'add $0xb8,%rsp', r'add $0x158,%rsp')
LIFECYCLE_SOURCE = LIFECYCLE_SOURCE.replace(r'mov %rax,%r15\njmp 4f\n', r'''mov %rax,%r15\n"
"lea -0x128(%rbp),%rdi\nmov %r12,%rsi\nmov %r13,%rdx\nmov %r14,%rcx\nmov -0xe0(%rbp),%r8\n"
"call fixture_prepare_lifecycle\nmov %r12,%rdi\nlea lifecycle_selector(%rip),%rsi\nmov %r15,%rdx\nmov $1,%ecx\nlea -0x128(%rbp),%r8\n"
".global fixture_lifecycle_call\nfixture_lifecycle_call:\nnop\ncall fixture_execute_lifecycle\n"
".global fixture_lifecycle_result\nfixture_lifecycle_result:\nnop\njmp 4f\n''')

LIFECYCLE_DEFINITIONS = {
    'lifecycle_call': ('fixture_lifecycle_call', 'lifecycle-call'),
    'lifecycle_result': ('fixture_lifecycle_result', 'lifecycle-result'),
    'lifecycle_block': ('fixture_lifecycle_invoke', 'block-entry'),
    'lifecycle_add_call': ('fixture_add_call', 'add-call'),
    'lifecycle_add_result': ('fixture_add_return', 'add-result'),
    'lifecycle_add_entry': ('fixture_lifecycle_add', 'add-entry'),
    'lifecycle_task_call': ('fixture_task_call', 'task-call'),
    'lifecycle_task_result': ('fixture_task_return', 'task-result'),
    'lifecycle_task_entry': ('fixture_lifecycle_task', 'task-entry'),
    'lifecycle_precheck_call': ('fixture_precheck_call', 'precheck-call'),
    'lifecycle_precheck_result': ('fixture_precheck_result', 'precheck-result'),
    'lifecycle_precheck_denied': ('fixture_precheck_denied', 'precheck-denied'),
    'lifecycle_sandbox_call': ('fixture_sandbox_call', 'sandbox-call'),
    'lifecycle_sandbox_result': ('fixture_sandbox_result', 'sandbox-result'),
    'lifecycle_audit_call': ('fixture_audit_call', 'audit-call'),
    'lifecycle_audit_result': ('fixture_audit_result', 'audit-result'),
    'lifecycle_nil': ('fixture_lifecycle_nil', 'nil-branch'),
}
