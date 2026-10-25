"""Carrier history controls. Recorder API fixtures are synthetic, never Mach input."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tarfile
import tempfile
import unittest

from tools import mapdb_carrier_lifetime as carrier

ROOT = Path(__file__).resolve().parents[1]
FROZEN = Path('/mnt/DATA/xsim-linux-cache/native-mapdb-receive-route-20261025-r3/provider')
FIXTURE = r'''
#include "xsim-mach-correlation.h"
#include <cstring>
#include <cerrno>
#include <unistd.h>
int main(int argc,char **argv) {
    errno=73;
    xsim_mc_packet p{};p.kmsg=700;p.actor=1;p.actor_task=100;p.thread=111;
    p.audit[5]=11;p.audit[7]=21;p.id=0x700001;
    xsim_mc_bind_task(1,100);xsim_mc_process(1,getpid(),11,1,11,21);
    const char *mode=argc>1?argv[1]:"normal";
    if(!strcmp(mode,"deadline"))sleep(2);
    xsim_mc_receive_record(1000,"move-receive-before-clear",1,17,5,3000,100,0,0);
    xsim_mc_receive_record(1000,"transit-after-link",1,0,2,0,0,2000,0);
    xsim_mc_receive_record(2000,"carrier-destination",1,19,5,3000,100,0,0);
    xsim_mc_packet owner=p;owner.receiver=1;owner.receiver_task=100;
    memcpy(owner.receiver_audit,p.audit,sizeof(p.audit));
    xsim_mc_receive_identity_record(&owner,2000,3000,19);
    xsim_mc_carrier_record(&p,1000,2000,"user-port-receive");
    xsim_mc_emit("enqueued",&p,0);
    uint32_t wire[75]{};wire[0]=0x131513;wire[1]=300;wire[2]=17;wire[3]=21;wire[5]=0x40000000;
    const char selector[]="getServerStoreNonBlockingWithCompletionHandler:";
    memcpy((char*)wire+60,selector,sizeof(selector));
    p.kmsg=800;p.id=0x40000000;p.bits=0x131513;p.size=300;
    xsim_mc_mapdb_copy(&p,wire,(char*)wire+24,300);
    p.destination=1000;p.reply_object=4000;
    xsim_mc_mapdb_route(&p);xsim_mc_emit("translated-destination",&p,0);
    xsim_mc_receive_record(1000,"translation-after-route",1,0,2,0,0,2000,0);
    if(!strcmp(mode,"history")){
        xsim_mc_port_retired((void*)1000);p.destination=0;
        xsim_mc_emit("removed-from-queue",&p,0);
    }
    xsim_mc_retire((void*)800);xsim_mc_retire((void*)700);
    if(strcmp(mode,"history"))xsim_mc_port_retired((void*)1000);
    xsim_mc_port_retired((void*)2000);xsim_mc_port_retired((void*)4000);
    if(!strcmp(mode,"reuse")){
        xsim_mc_receive_record(1000,"move-receive-before-clear",1,33,5,3000,100,0,0);
        p.kmsg=700;xsim_mc_carrier_record(&p,1000,2000,"kernel-port-receive");
        xsim_mc_retire((void*)700);xsim_mc_port_retired((void*)1000);xsim_mc_port_retired((void*)2000);
    }
    if(!strcmp(mode,"overflow"))for(unsigned i=0;i<16385;i++)
        xsim_mc_receive_record(10000+i,"move-receive-before-clear",1,17,5,3000,100,0,0);
    return errno==73?0:9;
}
'''


class CarrierLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        digest = hashlib.sha256((FROZEN / 'snapshot.json').read_bytes()).hexdigest()
        if digest != '47d95c8cf6634d464c14d063b9e5527be0e76d8038f8fdbd9716d3c9fee219ff':
            raise AssertionError('frozen r3 drift')
        source = cls.root / 'source'
        source.mkdir()
        manifest = json.loads((FROZEN / 'snapshot.json').read_text())['files']
        archive = FROZEN / 'qualified-source.tar'
        if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest['qualified-source.tar']:
            raise AssertionError('r3 source archive drift')
        names = ['mach-correlation-recorder.cpp', 'xsim-mach-correlation.h',
                 'xsim-mapdb-recorder.inc', 'xsim-mapdb-receive-recorder.inc']
        with tarfile.open(archive) as t:
            for name in names:
                (source / name).write_bytes(t.extractfile('source/darlingserver/src/' + name).read())
        # Apply the exact production src/ hunks, leaving unrelated kernel inputs out.
        patch = (ROOT / 'native/patches/darlingserver-mapdb-carrier-lifetime.patch').read_text()
        chunks = patch.split('--- a/')
        selected = ''.join('--- a/' + c.replace('src/', '', 2) for c in chunks[1:] if c.startswith('src/'))
        r = subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source)],
                           input=selected, text=True, capture_output=True)
        if r.returncode or 'offset' in r.stdout or 'fuzz' in r.stdout:
            raise AssertionError(r.stdout + r.stderr)
        (cls.root / 'fixture.cpp').write_text(FIXTURE)
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-pthread',
                        '-I', str(source), str(cls.root / 'fixture.cpp'),
                        str(source / 'mach-correlation-recorder.cpp'), '-o', str(cls.root / 'fixture')],
                       check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def capture(self, mode='normal', limit=65536, seconds=30):
        path = self.root / (self.id().split('.')[-1] + '.jsonl')
        env = dict(os.environ, XSIM_MACH_CORRELATION_PATH=str(path),
                   XSIM_MACH_CORRELATION_SELECTOR='mapdb-v1',
                   XSIM_MACH_CORRELATION_LIMIT=str(limit), XSIM_MACH_CORRELATION_SECONDS=str(seconds))
        # Production sinks deliberately allow DATA only. Use a small owned DATA directory.
        with tempfile.TemporaryDirectory(prefix='carrier-test-', dir='/mnt/DATA/xsim-linux-cache') as tmp:
            path = Path(tmp) / path.name
            env['XSIM_MACH_CORRELATION_PATH'] = str(path)
            subprocess.run([str(self.root / 'fixture'), mode], env=env, check=True, capture_output=True)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            state = struct.unpack('<8Q', Path(str(path) + '.state').read_bytes())
        return rows, state

    def check(self, rows, state, image=False, wrong_birth=False):
        request = next(r for r in rows if r['stage'] == 'copied-user-header')
        selection = {k: request[k] for k in ('message', 'actor_process', 'actor_task', 'actor_epoch', 'audit', 'wire_hex')}
        ep = next(r for r in rows if r['stage'] == 'process-epoch')
        selection.update(server_namespace_pid=ep['server_namespace_pid'], start_ticks=ep['start_ticks'])
        hashes = dict(trace_sha256='a', state_sha256='b')
        closure = dict(hashes, authenticated_shutdown=True, quiescent=True)
        for i, r in enumerate(rows):
            r['ns'] = state[6] + i + 1
        state = list(state)
        state[3] = len(rows)
        images = []
        if image:
            owner = next(r for r in rows if r['stage'] == 'receive-owner')
            images = [dict(pid=ep['server_namespace_pid'], start_ticks=int(ep['start_ticks']) + int(wrong_birth),
                           observed_monotonic_ns=owner['ns'],
                           original_image_proofs=[dict(same_device_inode=True, path='synthetic-only', sha256='synthetic')])]
        return carrier.analyze(rows, state, selection, closure, hashes, images)

    def test_real_recorder_preselection_carrier_admission(self):
        rows, state = self.capture()
        value = self.check(rows, state)
        self.assertFalse(value['failures'], value)
        self.assertIsNotNone(value['carrier'])
        self.assertEqual(value['destination_owner'], 'UNKNOWN')
        self.assertFalse(value['runtime_clear'])
        self.assertEqual(state[4], 0)

    def test_retirement_allows_new_port_and_kmsg_lifetimes(self):
        rows, state = self.capture('reuse')
        events = [r for r in rows if r['stage'] == 'receive-carrier']
        self.assertEqual(events[0]['kmsg_address'], events[1]['kmsg_address'])
        self.assertNotEqual(events[0]['message'], events[1]['message'])
        self.assertNotEqual(events[0]['carried_token'], events[1]['carried_token'])
        self.assertFalse(self.check(rows, state)['failures'])

    def test_historical_retired_reference_is_never_active(self):
        rows, state = self.capture('history')
        self.assertFalse(self.check(rows, state)['failures'])
        row = next(r for r in rows if r['stage'] == 'removed-from-queue')
        self.assertEqual(row['destination_reference_kind'], 'HISTORICAL')
        row['destination_reference_kind'] = 'ACTIVE'
        self.assertTrue(self.check(rows, state)['failures'])

    def test_missing_prehistory_is_unknown(self):
        rows, state = self.capture()
        rows = [r for r in rows if r['stage'] != 'receive-carrier' and r.get('message') != 1]
        value = self.check(rows, state)
        self.assertIsNone(value['carrier'])
        self.assertIn('receive carrier prehistory missing', value['unknown'])

    def test_record_bound_censors(self):
        rows, state = self.capture(limit=5)
        self.assertEqual(len(rows), 5)
        self.assertEqual(state[5], 1)
        self.assertGreater(state[4], 0)

    def test_deadline_censors(self):
        rows, state = self.capture('deadline', seconds=1)
        self.assertEqual(state[5], 2)
        self.assertGreater(state[4], 0)

    def test_finite_history_table_exhaustion_censors(self):
        rows, state = self.capture('overflow')
        self.assertEqual(state[5], 5)
        self.assertGreater(state[4], 0)

    def test_retired_carrier_cannot_become_current(self):
        rows, state = self.capture()
        retirement = next(r for r in rows if r['stage'] == 'retire' and r['message'] == 1)
        rows.remove(retirement)
        at = next(i for i, r in enumerate(rows) if r['stage'] == 'copied-user-header')
        rows.insert(at, retirement)
        value = self.check(rows, state)
        self.assertIsNone(value['carrier'])
        self.assertTrue(any('historical carrier' in s for s in value['unknown']))

    def test_port_reuse_without_retirement_is_rejected(self):
        rows, state = self.capture('reuse')
        retirement = next(r for r in rows if r['stage'] == 'port-retired' and r['port_object'] == 1000)
        rows.remove(retirement)
        self.assertTrue(self.check(rows, state)['failures'])

    def test_kmsg_reuse_without_retirement_is_rejected(self):
        rows, state = self.capture('reuse')
        rows.remove(next(r for r in rows if r['stage'] == 'retire' and r['message'] == 1))
        self.assertTrue(self.check(rows, state)['failures'])

    def test_named_owner_requires_complete_birth_task_epoch_and_audit(self):
        rows, state = self.capture()
        self.assertIsInstance(self.check(rows, state, image=True)['destination_owner'], dict)
        self.assertEqual(self.check(rows, state, image=True, wrong_birth=True)['destination_owner'], 'UNKNOWN')
        owner = next(r for r in rows if r['stage'] == 'receive-owner')
        owner['audit'][7] += 1
        self.assertEqual(self.check(rows, state, image=True)['destination_owner'], 'UNKNOWN')

    def test_censored_capture_cannot_name_carrier_or_owner(self):
        rows, state = self.capture()
        state = list(state)
        state[4] = 1
        value = self.check(rows, state, image=True)
        self.assertIsNone(value['carrier'])
        self.assertEqual(value['destination_owner'], 'UNKNOWN')

    def test_task_retirement_prevents_owner_attribution(self):
        rows, state = self.capture()
        at = next(i for i, r in enumerate(rows) if r['stage'] == 'copied-user-header')
        rows.insert(at, dict(stage='task-retired', task=100, process=1, epoch=1))
        self.assertEqual(self.check(rows, state, image=True)['destination_owner'], 'UNKNOWN')
