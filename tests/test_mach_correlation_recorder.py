"""Exercise the production diagnostic sink without any Apple process."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
FIXTURE = r'''
#include "xsim-mach-correlation.h"
#include <cerrno>
#include <cstring>
#include <unistd.h>
int main(int argc,char **argv) {
    errno=73; xsim_mc_enabled(); if(errno!=73)return 1;
    xsim_mc_packet p{};p.kmsg=1234;p.thread=5678;p.id=40231;
    p.size=0;p.bits=5395;p.remote=7427;p.local=1539;
    xsim_mc_rpc((void*)5678,0,3,36,64,1539,0,0,0);
    if(argc>1 && !strcmp(argv[1],"deadline"))sleep(2);
    for(int i=0;i<5;++i) {
        xsim_mc_emit("copied-user-header",&p,1);
        xsim_mc_emit("translated-destination",&p,0);
        xsim_mc_retire((void*)1234);
    }
    p.id=40232;xsim_mc_emit("unrelated",&p,1);xsim_mc_retire((void*)1234);
    p.id=40331;xsim_mc_emit("copied-user-header",&p,1);xsim_mc_retire((void*)1234);
    xsim_mc_rpc((void*)5678,2,0,0,0,0,0,0,0);
    xsim_mc_rpc((void*)5678,1,0,0,0,0,0,0,0x10004003);
    return errno==73?0:2;
}
'''


class MachCorrelationRecorderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='mach-correlation-test-', dir=DATA)
        cls.path = Path(cls.tmp.name)
        source = cls.path / 'fixture.cpp'
        source.write_text(FIXTURE)
        cls.program = cls.path / 'fixture'
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-pthread',
                        '-I', str(ROOT / 'native'), str(source),
                        str(ROOT / 'native/mach-correlation-recorder.cpp'), '-o', str(cls.program)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_fixture(self, name, limit='128', seconds='60', args=(), enabled=True):
        path = self.path / name
        env = dict(os.environ)
        for key in list(env):
            if key.startswith('XSIM_MACH_CORRELATION_'):
                del env[key]
        if enabled:
            env.update(XSIM_MACH_CORRELATION_PATH=str(path), XSIM_MACH_CORRELATION_LIMIT=limit,
                       XSIM_MACH_CORRELATION_SECONDS=seconds)
        subprocess.run([str(self.program), *args], env=env, check=True)
        if not path.exists():
            return [], None
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        state = struct.unpack('<8Q', path.with_name(path.name+'.state').read_bytes())
        self.assertEqual(state[0], 0x5853494d4d433031)
        self.assertEqual(state[3], len(rows))
        return rows, state

    def test_disabled_preserves_errno_and_creates_no_recorder(self):
        self.assertEqual(self.run_fixture('disabled', enabled=False), ([], None))

    def test_real_lifetime_tokens_do_not_join_reused_addresses(self):
        rows, state = self.run_fixture('lifetimes')
        starts = [r for r in rows if r['stage']=='copied-user-header']
        self.assertEqual([r['message'] for r in starts], [1,2,3,4,5,6])
        self.assertEqual({r['kmsg_address'] for r in starts}, {1234})
        self.assertFalse(any(r['stage']=='unrelated' for r in rows))
        self.assertEqual(starts[0]['options'], 3)
        self.assertEqual(starts[0]['send_size'], 36)
        self.assertEqual(starts[0]['receive_size'], 64)
        self.assertEqual(starts[0]['size'], 0)
        self.assertEqual(rows[-1]['result'], 0x10004003)
        self.assertEqual(rows[-2]['stage'], 'send-return')
        self.assertEqual(state[4:6], (0,3))

    def test_event_bound_and_dropped_count(self):
        rows, state = self.run_fixture('bounded', limit='4')
        self.assertEqual(len(rows), 4)
        self.assertGreater(state[4], 0)
        self.assertEqual(state[5], 1)

    def test_deadline_terminates_without_more_output(self):
        rows, state = self.run_fixture('deadline', seconds='1', args=('deadline',))
        self.assertEqual(rows, [])
        self.assertGreater(state[4], 0)
        self.assertEqual(state[5], 2)

    def test_invalid_bound_fails_closed(self):
        self.assertEqual(self.run_fixture('bad-limit', limit='65537'), ([],None))

    def test_existing_output_is_never_overwritten(self):
        p = self.path / 'existing'
        p.write_text('existing evidence\n')
        env = dict(os.environ, XSIM_MACH_CORRELATION_PATH=str(p))
        subprocess.run([str(self.program)], env=env, check=True)
        self.assertEqual(p.read_text(), 'existing evidence\n')


if __name__ == '__main__':
    unittest.main()
