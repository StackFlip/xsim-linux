"""Mandatory offline qualification for corrected helper auth and launch reads."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import importlib.util
import unittest
import struct
from unittest.mock import patch
import sys

W = Path(os.environ.get('XSIM_R54_CORRECTION_SOURCE', str(Path(__file__).resolve().parents[1] / '.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/attempt-2-codex-correction'))).resolve()
sys.path.insert(0, str(W))
import helper_auth
import launch_observer
import controller
BASE = Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT', '/mnt/DATA/xsim-linux-cache/r54-helper-auth-fixtures'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def start_ticks(pid):
    raw = Path('/proc', str(pid), 'stat').read_text()
    return raw[raw.rindex(')') + 2:].split()[19]


class AuthenticationFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BASE.mkdir(parents=True, exist_ok=True)
        cls.root = Path(tempfile.mkdtemp(dir=BASE, prefix='build-'))
        cls.loader = cls.root / 'loader'
        cls.helper = cls.root / 'helper'
        cls.copied = cls.root / 'copied-helper'
        cls.launch = cls.root / 'liblaunch_sim.so'
        commands = [
            ['cc', '-fPIE', '-pie', '-g', '-O0', '-o', str(cls.loader), str(Path(__file__).with_name('bootstrap_helper_authentication_fixture.c')), '-ldl'],
            ['cc', '-fPIE', '-pie', '-g', '-O0', '-o', str(cls.helper), str(W / 'helper_fixture.c')],
            ['cc', '-shared', '-fPIC', '-g', '-O0', '-o', str(cls.launch), str(W / 'launch_fixture.S')],
        ]
        builds = []
        for command in commands:
            started = time.time()
            result = subprocess.run(command, capture_output=True, text=True)
            builds.append(dict(command=command, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr, elapsed_seconds=time.time()-started))
            (cls.root / 'builds.json').write_text(json.dumps(builds, indent=2))
            if result.returncode:
                raise RuntimeError(result.stderr)
        os.link(cls.helper, cls.copied)
        symbols = {}
        for line in subprocess.check_output(['nm', str(cls.launch)], text=True).splitlines():
            fields = line.split()
            if len(fields) == 3:
                symbols[fields[2]] = int(fields[0], 16)
        cls.symbols = symbols

    def start(self, mode, library=None, helper=None):
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix=mode + '-'))
        ready, go = directory / 'ready', directory / 'go'
        child = subprocess.Popen([str(self.loader), str(ready), str(go), str(helper or self.helper),
                                  str(library or self.launch), mode, str(self.copied)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists(), child.stderr.read() if child.poll() is not None else 'loader not ready')
        return child, directory

    def auth(self, child, directory, **changes):
        values = dict(
            helper_path=self.helper, helper_sha256=sha(self.helper),
            mldr_path=self.loader, mldr_sha256=sha(self.loader),
            liblaunch_suffix='/liblaunch_sim.so', liblaunch_sha256=sha(self.launch),
            liblaunch_canonical=self.launch,
            expected_argv0=str(self.loader), expected_argv1=str(directory / 'ready'),
            return_vms=tuple(self.symbols[name] for name in
                             ('fixture_lookup', 'fixture_stdout', 'fixture_stderr', 'fixture_bridge')))
        values.update(changes)
        return helper_auth.authenticate_helper(child.pid, values.pop('expected_start', start_ticks(child.pid)), **values)

    def stop(self, child, directory):
        if child.poll() is None:
            child.kill()
        out, err = child.communicate()
        (directory / 'loader.stdout').write_text(out)
        (directory / 'loader.stderr').write_text(err)
        (directory / 'terminal.json').write_text(json.dumps(dict(returncode=child.returncode)) + '\n')

class HelperAuthenticationTests(AuthenticationFixture):
    def test_wrong_hashes_and_stale_lifetime_refuse(self):
        cases = [
            ('helper-hash', {}, dict(helper_sha256='0' * 64)),
            ('loader-hash', {}, dict(mldr_sha256='0' * 64)),
            ('launch-hash', {}, dict(liblaunch_sha256='0' * 64)),
            ('wrong-helper', {}, dict(helper_path=self.copied)),
            ('stale', {}, dict(expected_start='1')),
        ]
        for name, start_changes, auth_changes in cases:
            with self.subTest(case=name):
                child, directory = self.start('default')
                try:
                    with self.assertRaises(ValueError):
                        self.auth(child, directory, **auth_changes)
                finally:
                    self.stop(child, directory)

    def test_ambiguous_and_copied_inode_images_refuse(self):
        for mode in ('ambiguous', 'copied'):
            with self.subTest(mode=mode):
                child, directory = self.start(mode)
                try:
                    with self.assertRaisesRegex(ValueError, 'helper executable mapping is missing or ambiguous: 2' if mode == 'ambiguous' else 'helper backing device/inode has copied-inode'):
                        self.auth(child, directory)
                finally:
                    self.stop(child, directory)

    def test_controller_authentication_uses_default_metadata_with_nonzero_slides(self):
        child, directory = self.start('default')
        try:
            proof = controller.authenticate_trigger(
                dict(pid=child.pid, start=start_ticks(child.pid)), self.helper, self.loader,
                sha(self.loader), self.launch, sha(self.launch), str(self.loader),
                str(directory / 'ready'), return_vms=tuple(self.symbols[name] for name in
                ('fixture_lookup', 'fixture_stdout', 'fixture_stderr', 'fixture_bridge')))
            self.assertNotEqual(proof['loader_layout']['slide'], 0)
            self.assertNotEqual(proof['helper_layout']['slide'], 0)
            self.assertNotEqual(proof['liblaunch_sim']['slide'], 0)
            self.assertEqual(proof['helper_mapping']['vm_address'], 0)
        finally:
            self.stop(child, directory)

    def test_default_original_return_vms_use_metadata_universal_slice(self):
        # Entirely synthetic Mach-O header, with a nonstandard slice offset.
        image = bytearray(0xa000)
        struct.pack_into('>II', image, 0, 0xcafebabe, 1)
        struct.pack_into('>IIIII', image, 8, 0x01000007, 3, 0x8000, 0x2000, 12)
        struct.pack_into('<8I', image, 0x8000, 0xfeedfacf, 0x01000007, 3, 6, 1, 72, 0, 0)
        struct.pack_into('<II16sQQQQIIII', image, 0x8020, 0x19, 72, b'__TEXT', 0, 0x2000, 0, 0x2000, 5, 5, 0, 0)
        library = self.root / 'liblaunch_sim.macho'
        library.write_bytes(image)
        helper = self.root / 'thin-helper.macho'
        thin = bytearray(4096)
        struct.pack_into('<8I', thin, 0, 0xfeedfacf, 0x01000007, 3, 2, 1, 72, 0, 0)
        struct.pack_into('<II16sQQQQIIII', thin, 32, 0x19, 72, b'__TEXT', 0x100000000, 4096, 0, 4096, 5, 5, 0, 0)
        helper.write_bytes(thin)
        child, directory = self.start('macho', library, helper)
        try:
            proof = controller.authenticate_trigger(
                dict(pid=child.pid, start=start_ticks(child.pid)), helper, self.loader,
                sha(self.loader), library, sha(library), str(self.loader), str(directory / 'ready'))
            self.assertEqual(proof['helper_mapping']['vm_address'], 0x100000000)
            self.assertNotEqual(proof['helper_layout']['slide'], 0)
            launch = proof['liblaunch_sim']
            self.assertEqual(launch['layout']['slice_offset'], 0x8000)
            self.assertNotEqual(launch['slide'], 0)
            self.assertEqual(set(launch['return_sites']), {'0xe0b', '0xf16', '0xf2b', '0xfbe', '0x108b', '0x110c'})
            for vm, site in launch['return_sites'].items():
                self.assertEqual(site['address'], launch['slide'] + int(vm, 16))
                self.assertEqual(site['file_offset'], 0x8000 + int(vm, 16))
        finally:
            self.stop(child, directory)

    def test_mid_authentication_identity_lifetime_and_namespace_changes_refuse(self):
        for change in ('identity', 'lifetime', 'pid', 'mnt'):
            with self.subTest(change=change):
                child, directory = self.start('default')
                original = helper_auth.process_identity
                namespaces = helper_auth._namespace_links
                identities = 0
                namespace_calls = 0
                def identity(pid, ticks):
                    nonlocal identities
                    identities += 1
                    value = original(pid, ticks)
                    if identities == 2:
                        if change == 'lifetime':
                            raise ValueError('PID/start ticks mismatch')
                        if change == 'identity':
                            value['ppid'] += 1
                    return value
                def namespace(pid, proc_root):
                    nonlocal namespace_calls
                    namespace_calls += 1
                    value = namespaces(pid, proc_root)
                    if namespace_calls == 2 and change in ('pid', 'mnt'):
                        value[change] = 'changed-during-authentication'
                    return value
                try:
                    with patch.object(helper_auth, 'process_identity', identity), patch.object(helper_auth, '_namespace_links', namespace):
                        with self.assertRaisesRegex(ValueError, 'changed during authentication|PID/start ticks mismatch'):
                            self.auth(child, directory)
                    self.assertEqual(identities, 2)
                finally:
                    self.stop(child, directory)

    def test_controller_command_recorder_executes_only_synthetic_command(self):
        spec = importlib.util.spec_from_file_location('r54_recorder', W.parent / 'rec.py')
        recorder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(recorder)
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix='recorder-'))
        recorder.E = directory
        result = recorder.run('synthetic-only', [sys.executable, '-c', "print('synthetic recorder qualification')"])
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(Path(result['stdout']).read_text(), 'synthetic recorder qualification\n')
        self.assertGreater(result['elapsed_seconds'], 0)

    def test_controller_mapped_image_dependency_executes_live_byte_proof(self):
        spec = importlib.util.spec_from_file_location('r54_controller_mapped', W.parent / 'mapped_image.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        child, directory = self.start('default')
        try:
            proof = self.auth(child, directory)
            site = next(iter(proof['liblaunch_sim']['return_sites'].values()))
            fd = os.open('/proc/%d/mem' % child.pid, os.O_RDONLY)
            try:
                result = module.checked_image_site(child.pid, Path('/proc/%d/maps' % child.pid).read_text(),
                    str(self.launch), site['address'], sha(self.launch), lambda a,n: os.pread(fd,n,a))
            finally:
                os.close(fd)
            self.assertEqual(result['file_offset'], site['file_offset'])
        finally:
            self.stop(child, directory)
