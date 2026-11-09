"""Compile the production server policy and exec transition with a host RPC harness."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DatalessPolicyTests(unittest.TestCase):
    def test_server_state_client_transport_and_exec(self):
        patch = (ROOT / 'native/patches/darlingserver-dataless-iopolicy.patch').read_text()
        sections = patch.split('--- a/')
        task = next(s for s in sections if s.startswith('duct-tape/src/task.c\n'))
        source = '\n'.join(line[1:] for line in task.splitlines()
                           if line.startswith(('+', ' ')) and not line.startswith('+++'))
        start = source.index('int dtape_task_ui_spawn_metadata(')
        metadata = source[start:source.index('\n}', start) + 2]
        start = source.index('int dtape_task_dataless_policy(')
        policy = source[start:source.index('\n}', start) + 2]
        start = source.index(' if (parent_task) {\n  task_lock')
        transition = source[start:source.index('\n // this is a hack', start)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            generated = path / 'server.c'
            generated.write_text((ROOT / 'tests/dataless_server_prelude.h').read_text()
                + metadata + '\n' + policy + '\n'
                + 'static void replace(dtape_task_t *task, dtape_task_t *parent_task, unsigned nsid) {\n'
                + ' memset(task,0,sizeof(*task)); task->saved_pid=nsid; task->dataless_policy=1;\n'
                + transition + '\n}\n'
                + (ROOT / 'tests/dataless_iopolicy_fixture.c').read_text())
            binary = path / 'policy'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pthread',
                            '-DXSIM_WATCHPORTS_ENABLED', '-I'+str(ROOT/'native'),
                            str(generated), str(ROOT/'native/spawnattr.c'), '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True)
