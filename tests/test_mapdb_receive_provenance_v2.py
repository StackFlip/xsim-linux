"""Offline candidate checks. Synthetic C states do not qualify real Mach hooks.

Build from the frozen archive plus the assigned patch, never a shared derived
source tree. XSIM_MAPDB_RECEIVE_PATCH can point at an integrated patch location.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tarfile
import tempfile
import unittest

DATA = Path('/mnt/DATA/xsim-linux-cache')
PREP = DATA / 'native-mapdb-routing-contract-20261024-r2/owner-prep'
PROVIDER = DATA / 'native-mapdb-mach-correlation-20261024-r1-provider'
PATCH = Path(os.environ.get('XSIM_MAPDB_RECEIVE_PATCH', str(
    Path(__file__).resolve().parents[1] / 'native/patches/darlingserver-mapdb-receive-provenance-v2.patch')))

C_FIXTURE = r'''
#include <stdint.h>
#include <assert.h>
#include <string.h>
#include "xsim-mach-correlation.h"
struct ipc_space { void *is_task; };
typedef struct ipc_space *ipc_space_t;
struct ipc_port {
    uint32_t active, name, kotype;
    union { ipc_space_t receiver; struct ipc_port *destination; } data;
};
typedef struct ipc_port *ipc_port_t;
#define ip_receiver_name name
#define ip_receiver data.receiver
#define ip_destination data.destination
static ipc_space_t ipc_space_kernel=(ipc_space_t)(uintptr_t)0x101;
static ipc_space_t ipc_space_reply=(ipc_space_t)(uintptr_t)0x102;
static struct ipc_port port;
static struct ipc_space space;
static int port_locked;
static int ip_active(ipc_port_t p) { assert(port_locked); return p->active; }
static uint32_t ip_kotype(ipc_port_t p) { assert(port_locked); return p->kotype; }
#include "xsim-mapdb-receive-state.inc"
void *synthetic_port(void) { return &port; }
void synthetic_observe(int index) {
    memset(&port,0,sizeof(port)); port.active=1; port.kotype=9;
    switch(index) {
    case 0: port.active=0; port.name=77; port.ip_receiver=(ipc_space_t)(uintptr_t)0xbad; break;
    case 1: break;
    case 2: port.ip_destination=(ipc_port_t)(uintptr_t)0x777; break;
    case 3: port.name=1; port.ip_receiver=ipc_space_kernel; break;
    case 4: port.name=1; port.ip_receiver=ipc_space_reply; break;
    case 5: port.name=0x4e0b; space.is_task=(void*)(uintptr_t)0x123; port.ip_receiver=&space; break;
    case 6: port.name=0x4e0b; break;
    case 7: port.name=0x4e0b; space.is_task=0; port.ip_receiver=&space; break;
    default: assert(0);
    }
    struct ipc_port before=port;
    port_locked=1;
    xsim_mc_receive_observe(&port,"synthetic-control");
    port_locked=0;
    assert(memcmp(&before,&port,sizeof(port))==0);
}
'''
CPP_FIXTURE = r'''
#include "xsim-mach-correlation.h"
#include <cerrno>
#include <cstring>
#include <unistd.h>
extern "C" void *synthetic_port(void);
extern "C" void synthetic_observe(int);
int main(int argc,char **argv) {
    errno=73;
    // These must neither allocate port tokens nor become earlier provenance.
    synthetic_observe(5);
    xsim_mc_packet p{}; p.kmsg=1234; p.thread=5678;
    p.actor=101; p.actor_task=201; p.audit[5]=51; p.audit[7]=8;
    xsim_mc_bind_task(101,201);
    xsim_mc_process(101,501,51,3,51,8);
    uint32_t words[75]{};
    words[0]=0x131513; words[1]=300; words[2]=0x4e0b;
    words[3]=0x450f; words[4]=0x5303; words[5]=0x40000000;
    const char selector[]="getServerStoreNonBlockingWithCompletionHandler:";
    memcpy((char*)words+60,selector,sizeof(selector));
    xsim_mc_mapdb_copy(&p,words,(char*)words+24,300);
    p.destination=(uintptr_t)synthetic_port(); p.reply_object=4567;
    xsim_mc_mapdb_route(&p);
    if(argc>1 && !strcmp(argv[1],"deadline")) sleep(2);
    for(int i=0;i<8;++i) synthetic_observe(i);
    xsim_mc_port_retired(synthetic_port());
    synthetic_observe(5); // A retired address cannot reactivate observation.
    return errno==73?0:2;
}
'''


class MapdbReceiveProvenanceV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='receive-provenance-', dir=PREP)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name)
        source = cls.path / 'source'
        source.mkdir()
        cls.patch = PATCH.read_text()
        with tarfile.open(PROVIDER / 'qualified-source.tar') as archive:
            # Only regular changed source members, plus the standalone sink.
            names = [line[6:] for line in cls.patch.splitlines() if line.startswith('--- a/')]
            names += ['source/darlingserver/src/mach-correlation-recorder.cpp']
            for name in names:
                try:
                    member = archive.getmember(name)
                except KeyError:
                    continue  # New helper files are created by the patch.
                if not member.isfile():
                    raise AssertionError(name)
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', str(PATCH)], cwd=source, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        cls.source = source / 'source/darlingserver'
        cls.src = cls.source / 'src'
        cfile = cls.path / 'fixture.c'
        cfile.write_text(C_FIXTURE)
        cppfile = cls.path / 'fixture.cpp'
        cppfile.write_text(CPP_FIXTURE)
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(cls.src),
                        '-I', str(cls.source / 'duct-tape/src'), '-c', str(cfile), '-o', str(cls.path / 'bridge.o')], check=True)
        cls.program = cls.path / 'fixture'
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-pthread', '-I', str(cls.src),
                        str(cppfile), str(cls.src / 'mach-correlation-recorder.cpp'), str(cls.path / 'bridge.o'),
                        '-o', str(cls.program)], check=True)

    def run_fixture(self, label, selector='mapdb-v1', limit='128', seconds='60', enabled=True, args=()):
        target = self.path / label
        env = {key: value for key, value in os.environ.items() if not key.startswith('XSIM_MACH_CORRELATION_')}
        if enabled:
            env.update(XSIM_MACH_CORRELATION_PATH=str(target),
                       XSIM_MACH_CORRELATION_LIMIT=limit, XSIM_MACH_CORRELATION_SECONDS=seconds)
            if selector is not None:
                env['XSIM_MACH_CORRELATION_SELECTOR'] = selector
        subprocess.run([str(self.program), *args], env=env, check=True)
        if not target.exists():
            return [], None
        rows = list(map(json.loads, target.read_text().splitlines()))
        state = struct.unpack('<8Q', Path(str(target) + '.state').read_bytes())
        self.assertEqual(state[3], len(rows))
        return rows, state

    def test_discriminates_union_without_dereferencing_transit_or_inactive_pointer(self):
        rows, state = self.run_fixture('states')
        observations = [r for r in rows if r['stage'] == 'receive-state']
        self.assertEqual([r['receive_kind'] for r in observations],
                         ['inactive', 'limbo', 'in-transit', 'kernel-space', 'reply-space',
                          'named-user-space', 'named-null-space', 'named-user-space'])
        self.assertEqual(observations[0]['receive_name_raw'], 77)
        self.assertIsNone(observations[0]['receive_space'])
        self.assertIsNone(observations[0]['receive_destination_raw'])
        self.assertEqual(observations[2]['receive_destination_raw'], 0x777)
        self.assertIsNone(observations[2]['receive_space'])
        self.assertEqual(observations[3]['receive_space'], 0x101)
        self.assertEqual(observations[4]['receive_space'], 0x102)
        self.assertEqual(observations[5]['receive_space_task_raw'], 0x123)
        self.assertIsNone(observations[7]['receive_space_task_raw'])
        for row in observations:
            self.assertEqual(row['owner_identity'], 'UNKNOWN')
            self.assertNotIn('receiver_process', row)
            self.assertNotIn('message', row)
        self.assertEqual(state[4:6], (0, 3))

    def test_activation_and_retirement_do_not_create_lifetime_tokens(self):
        rows, _ = self.run_fixture('activation')
        stages = [r['stage'] for r in rows]
        self.assertEqual(stages.count('receive-state'), 8)
        self.assertLess(stages.index('copied-user-header'), stages.index('receive-state'))
        self.assertEqual(stages[-1], 'port-retired')
        port = next(r for r in rows if r['stage'] == 'port-retired')
        self.assertEqual({r['port_token'] for r in rows if r['stage'] == 'receive-state'}, {port['port_token']})

    def test_disabled_and_unselected_legacy_modes_add_no_observations(self):
        self.assertEqual(self.run_fixture('disabled', enabled=False), ([], None))
        rows, state = self.run_fixture('legacy', selector=None)
        self.assertIsNotNone(state)
        self.assertTrue(rows)
        self.assertFalse(any(r['stage'] == 'receive-state' for r in rows))

    def test_existing_limit_and_deadline_still_censor_honestly(self):
        rows, state = self.run_fixture('limit', limit='4')
        self.assertEqual(len(rows), 4)
        self.assertGreater(state[4], 0)
        self.assertEqual(state[5], 1)
        rows, state = self.run_fixture('deadline', seconds='1', args=('deadline',))
        self.assertFalse(any(r['stage'] == 'receive-state' for r in rows))
        self.assertGreater(state[4], 0)
        self.assertEqual(state[5], 2)

    def test_original_selector_and_packet_bytes_remain_exact(self):
        rows, _ = self.run_fixture('wire')
        begin = next(r for r in rows if r['stage'] == 'copied-user-header')
        raw = bytes.fromhex(begin['wire_hex'])
        self.assertEqual(struct.unpack('<6I', raw[:24]), (0x131513, 300, 0x4e0b, 0x450f, 0x5303, 0x40000000))
        self.assertIn(b'getServerStoreNonBlockingWithCompletionHandler:\0', raw[24:])
        self.assertEqual(len(raw), 300)

    def test_patch_does_not_edit_schema_or_lifecycle_formatter(self):
        self.assertNotIn('mapdb_mach_correlation_oracle', self.patch)
        self.assertNotIn('state[1]', self.patch)
        original_include = (self.src / 'xsim-mapdb-recorder.inc').read_text()
        restored = original_include.removesuffix('\n#include "xsim-mapdb-receive-recorder.inc"\n')
        with tarfile.open(PROVIDER / 'qualified-source.tar') as archive:
            frozen = archive.extractfile('source/darlingserver/src/xsim-mapdb-recorder.inc').read()
        self.assertEqual(hashlib.sha256(restored.encode()).digest(), hashlib.sha256(frozen).digest())


if __name__ == '__main__':
    unittest.main()
