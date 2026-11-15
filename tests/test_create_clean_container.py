import unittest
from unittest.mock import patch,Mock
import tempfile
from tools.create_clean_container import create

class ContainerCreateTests(unittest.TestCase):
    def test_reference_readonly_mount_preserved(self):
        import json
        spec=[{'Mounts':[{'Source':'/image','Destination':'/runtime-image.dmg','RW':False}]}]
        with tempfile.TemporaryDirectory() as d, patch('subprocess.check_output',return_value=json.dumps(spec).encode()),patch('subprocess.run',return_value=Mock(returncode=0,stdout='id',stderr='')) as run:
            create('clean-image',d)
            args=run.call_args.args[0]
            self.assertIn('type=bind,source=/image,target=/runtime-image.dmg,readonly',args)
            self.assertIn('xsim-clean-boot',args)

    def test_image_preserves_runtime_alias(self):
        from pathlib import Path
        text = Path('runtime/CleanBoot.Dockerfile').read_text()
        self.assertIn('ln -s ios-mount-root /ios-mount', text)

    def test_image_supplies_private_temporary_directory(self):
        from pathlib import Path
        text = Path('runtime/CleanBoot.Dockerfile').read_text()
        self.assertIn('mkdir -p /usr/libexec/darling/private/var/tmp', text)
        self.assertIn('chmod 1777 /usr/libexec/darling/private/var/tmp', text)
