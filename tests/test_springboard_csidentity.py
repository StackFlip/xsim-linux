from pathlib import Path
import json
import ast
import struct
import hashlib
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORK = Path('/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1')
RUNTIME = Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')


class SpringBoardIdentity(unittest.TestCase):
    def test_actual_mapping_crypto_replacement_and_retirement(self):
        with tempfile.TemporaryDirectory() as d:
            binary = Path(d) / 'probe'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-pthread', '-I', str(ROOT / 'native'), str(ROOT / 'tools/springboard_csidentity_probe.cpp'), '-o', str(binary)], check=True)
            env = dict(os.environ, XSIM_LSD_RUNTIME_ROOT=str(RUNTIME), XSIM_LSD_VALIDATION_DIRECTORY=d)
            result = subprocess.run([str(binary), str(RUNTIME / 'System/Library/CoreServices/SpringBoard.app/SpringBoard')], env=env, capture_output=True, text=True, timeout=65)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'identity=com.apple.springboard status=0x20000001 cdhash=783fe56d39fce56688e54a442752d4f2227f9896')
            verdict = json.loads(next(Path(d).glob('*.stdout.json')).read_text())
            self.assertEqual(verdict['verdict'], 'ACCEPT')
            self.assertEqual(verdict['checks']['codedirectory']['claimed_flags'], 0)
            self.assertEqual(result.stdout.strip().split('cdhash=')[1], verdict['checks']['codedirectory']['sha256'][:40])
            self.assertTrue(all(x['cms_authenticated'] for x in verdict['checks']['metadata_sources']))

    def test_production_hooks_and_saved_reply_preserved(self):
        patch = (ROOT / 'native/patches/darlingserver-springboard-load-validity.patch').read_text()
        with tempfile.TemporaryDirectory() as d:
            source = Path(d)
            base = Path('/mnt/DATA/xsim-linux-cache/kernel-saved-reply-capture-20261108-r2/source/darlingserver')
            for name in ('src/process.cpp', 'internal-include/darlingserver/process.hpp'):
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((base / name).read_bytes())
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', d, '-i', str(ROOT / 'native/patches/darlingserver-springboard-load-validity.patch')], check=True, capture_output=True)
            code = (source / 'src/process.cpp').read_text()
            # Every existing installd lifetime reset must retire SpringBoard too.
            for line in code.splitlines():
                if '_signedInstalldMain.reset()' in line:
                    self.assertIn('_signedSpringBoardMain.reset()', line)
            self.assertGreaterEqual(code.count('_signedSpringBoardMain.reset()'), 6)
            self.assertIn('_signedSpringBoardMain.invalidate(remoteAddress,length)', code)
            self.assertIn('_signedSpringBoardMain.prepareWritable(caller->id(),output,usersize)', code)
            self.assertIn('target->_signedSpringBoardMain.invalidate()', code)
            self.assertIn('if (error) { _signedLsdMain.reset(); _signedInstalldMain.reset(); _signedSpringBoardMain.reset(); }', code)
            # The patch cannot remove any saved-reply diagnostics or other files.
            self.assertEqual(patch.count('--- a/'), 2)
            self.assertNotIn('saved_reply', patch)

    def test_crypto_refuses_missing_or_wrong_bundle_bytes(self):
        # Run the authored verifier in the same pinned Python/crypto environment.
        capsule = WORK / 'toolchain'
        config = json.loads((capsule / 'launch-config.json').read_text())
        code = '''
import sys, datetime
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import validate_springboard_signing as v
root = Path(sys.argv[2])
bundle = root / 'System/Library/CoreServices/SpringBoard.app'
image = (bundle / 'SpringBoard').read_bytes()
cert = Path(sys.argv[3]).read_bytes()
now = datetime.datetime.fromisoformat('2026-10-20T15:52:37.504747+00:00')
parts = {1:(bundle/'Info.plist').read_bytes(),3:(bundle/'_CodeSignature/CodeResources').read_bytes()}
r = v.validate(image,cert,now,bundle_components=parts)
assert r['verdict']=='ACCEPT',r.get('error')
assert v.validate(image,cert,now)['verdict']!='ACCEPT'
for slot in (1,3):
    bad = dict(parts); bad[slot] = b'wrong metadata'
    r = v.validate(image,cert,now,bundle_components=bad)
    assert r['verdict']=='REJECT' and r['error']=='special_slot_hash_'+str(slot),r.get('error')
'''
        subprocess.run([str(capsule / 'lib/native/ld-linux-x86-64.so.2'), '--library-path', str(capsule / 'lib/native'), str(capsule / 'bin/python3.12'), '-S', '-B', '-P', '-c', code, str(capsule / 'tools'), str(RUNTIME), '/mnt/DATA/xsim-linux-cache/native-apple-software-signing-v55-inputs-r1/AppleIncRootCertificate.cer'], env=config['environment'], check=True, timeout=60)

    def test_crypto_predicates_unchanged_from_v2(self):
        def functions(path):
            return {n.name: ast.dump(n) for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef)}
        old = functions(ROOT / 'tools/validate_apple_software_signing_v2.py')
        new = functions(ROOT / 'tools/validate_springboard_signing.py')
        changed = {name for name in old if old[name] != new[name]}
        self.assertEqual(changed, {'image_components', 'validate', 'main'})

    def test_reply_pins_are_from_original_codedirectory(self):
        image = (RUNTIME / 'System/Library/CoreServices/SpringBoard.app/SpringBoard').read_bytes()
        offset, size = struct.unpack_from('>II', image, 16)
        thin = image[offset:offset+size]
        position = 32
        for _ in range(struct.unpack_from('<I', thin, 16)[0]):
            command, length = struct.unpack_from('<II', thin, position)
            if command == 29:
                at, amount = struct.unpack_from('<II', thin, position+8)
                signature = thin[at:at+amount]
            position += length
        for index in range(struct.unpack_from('>I', signature, 8)[0]):
            kind, at = struct.unpack_from('>II', signature, 12+8*index)
            if kind == 0:
                cd = signature[at:at+struct.unpack_from('>I', signature, at+4)[0]]
        identifier_offset = struct.unpack_from('>I', cd, 20)[0]
        identifier = cd[identifier_offset:cd.index(0, identifier_offset)].decode()
        self.assertEqual(identifier, 'com.apple.springboard')
        self.assertEqual(struct.unpack_from('>I', cd, 48)[0], 0)  # absent team ID
        self.assertEqual(hashlib.sha256(cd).hexdigest(), '783fe56d39fce56688e54a442752d4f2227f9896c219f953ce1dddd734e6bcfa')
        self.assertEqual(struct.unpack_from('>I', cd, 32)[0], 90368)
