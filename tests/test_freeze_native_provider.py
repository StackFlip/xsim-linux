"""The frozen snapshot must contain exactly the bytes the live acceptance run tested."""
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import unittest

from tools import freeze_native_provider as freezing


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FreezeTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        root=Path(self.directory.name)
        self.kernel=root/'kernel';self.kernel.mkdir()
        artifacts={}
        for name in freezing.KERNEL_ARTIFACTS:
            (self.kernel/name).write_bytes(name.encode());artifacts[name]={'sha256':sha(name.encode())}
        (self.kernel/'manifest.json').write_text(json.dumps({'artifacts':artifacts,'sources':{'mach_msg_aux':'s'},'headers':{'mach_msg2.h':'h'}}))
        self.server=root/'server-build';(self.server/'server').mkdir(parents=True)
        (self.server/'server/darlingserver').write_bytes(b'server')
        self.wrapper=root/'mach-aux.c';self.wrapper.write_bytes(b'wrapper')
        self.patch=root/'darlingserver-mach-aux.patch';self.patch.write_bytes(b'patch')
        (self.server/'build-provenance.json').write_text(json.dumps({'binary_sha256':sha(b'server'),
            'wrapper_sha256':{'mach-aux.c':sha(b'wrapper')},'patches_sha256':{'darlingserver-mach-aux.patch':sha(b'patch')}}))
        self.prior=root/'prior';self.prior.mkdir()
        for name in freezing.INHERITED:
            (self.prior/name).write_bytes(name.encode())
        (self.prior/'snapshot.json').write_text(json.dumps({'files':{name:sha(name.encode()) for name in freezing.INHERITED}}))
        self.probe=root/'probe';self.probe.mkdir()
        (self.probe/'mach_aux_probe_sim').write_bytes(b'probe')
        self.probe_source=freezing.ROOT/'native/mach_aux_probe.c'
        (self.probe/'manifest.json').write_text(json.dumps({'program_sha256':sha(b'probe'),'source_sha256':sha(self.probe_source.read_bytes())}))
        self.evidence=root/'evidence';self.evidence.mkdir()
        installed={'/usr/bin/darlingserver':sha(b'server'),'/usr/libexec/darling/usr/lib/dyld':sha(b'dyld')}
        installed.update({freezing.INSTALLED_PREFIX+name:sha(name.encode()) for name in freezing.KERNEL_ARTIFACTS[:4]})
        self.summary={'all_selected_passed':True,'server_restarted':False,'server_pid_before':7,
            'gates':{'mach-aux-transport':{'passed':True},'ulock':{'passed':True}},
            'provider':{'installed':installed,'overlay_files':{'libxsim_kernel.dylib':sha(b'libxsim_kernel_sim.dylib'),
                        'libsystem_sim_kernel.dylib':sha(b'libsystem_sim_kernel.dylib')},
                        'kernel_manifest_sha256':sha((self.kernel/'manifest.json').read_bytes()),'apple_image_sha256':'image',
                        'container':'xsim-native-aux','prefix':'/p','overlay':'/o'}}
        self.write_summary()
        (self.evidence/'mach-aux-transport.json').write_text(json.dumps({'program_sha256':sha(b'probe')}))
        self.output=root/'out'

    def tearDown(self):
        for path in self.output.rglob('*') if self.output.exists() else ():
            path.chmod(0o644)
        if self.output.exists():
            self.output.chmod(0o755)
        self.directory.cleanup()

    def write_summary(self):
        (self.evidence/'summary.json').write_text(json.dumps(self.summary))

    def freeze(self):
        return freezing.freeze(self.kernel,self.server,self.prior,self.probe,self.evidence,self.output,self.wrapper,self.patch,
                               ['limit'],'scope')

    def test_snapshot_lists_every_file_hash_and_is_read_only(self):
        report=self.freeze()
        record=json.loads((self.output/'snapshot.json').read_text())
        self.assertEqual(record['files']['darlingserver'],sha(b'server'))
        self.assertEqual(record['files']['mach_aux_probe.c'],sha(self.probe_source.read_bytes()))
        self.assertEqual(set(record['files']),set(freezing.KERNEL_ARTIFACTS)|set(freezing.INHERITED)|
                         {'manifest.json','darlingserver','server-provenance.json','mach_aux_probe_sim','mach-aux-probe-manifest.json',
                          'mach-aux.c','darlingserver-mach-aux.patch','mach_aux_probe.c'})
        for name,expected in record['files'].items():
            self.assertEqual(sha((self.output/name).read_bytes()),expected)
            self.assertEqual(stat.S_IMODE((self.output/name).stat().st_mode),0o444)
        self.assertIs(record['runtime_apple_files_modified'],False)
        self.assertIs(record['gui_boot_verified'],False)
        self.assertEqual(record['known_limitations'],['limit'])
        self.assertEqual(report['snapshot_sha256'],sha((self.output/'snapshot.json').read_bytes()))

    def test_failed_gate_refuses_to_freeze(self):
        self.summary['gates']['ulock']={'passed':False}
        self.write_summary()
        with self.assertRaisesRegex(ValueError,'ulock'):
            self.freeze()
        self.assertFalse(self.output.exists())

    def test_tested_provider_must_match_the_build(self):
        self.summary['provider']['installed'][freezing.INSTALLED_PREFIX+'libsystem_kernel.dylib']=sha(b'other')
        self.write_summary()
        with self.assertRaisesRegex(ValueError,'differs from the kernel build'):
            self.freeze()
        self.assertFalse(self.output.exists())

    def test_additional_server_patch_must_match_build_provenance(self):
        additional=Path(self.directory.name)/'inline-capacity.patch'
        additional.write_bytes(b'actual compiled patch')
        provenance_path=self.server/'build-provenance.json'
        provenance=json.loads(provenance_path.read_text())
        provenance['patches_sha256'][additional.name]=sha(additional.read_bytes())
        provenance_path.write_text(json.dumps(provenance))
        additional.write_bytes(b'changed after compilation')
        with self.assertRaisesRegex(ValueError,'Additional server patch changed'):
            freezing.freeze(self.kernel,self.server,self.prior,self.probe,self.evidence,self.output,self.wrapper,self.patch,
                            additional_files={additional.name:additional})
        self.assertFalse(self.output.exists())

    def test_additional_filename_cannot_escape_snapshot(self):
        with self.assertRaisesRegex(ValueError,'Invalid or duplicate additional filename'):
            freezing.freeze(self.kernel,self.server,self.prior,self.probe,self.evidence,self.output,self.wrapper,self.patch,
                            additional_files={'../outside':self.patch})
        self.assertFalse(self.output.exists())


if __name__=='__main__':
    unittest.main()
