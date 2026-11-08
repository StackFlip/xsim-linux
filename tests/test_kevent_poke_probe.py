import tempfile
import unittest
from pathlib import Path
from tools.build_watchports_probe import build

class KeventPokeProbeTests(unittest.TestCase):
    def test_host_and_simulator_probe_link(self):
        runtime=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'probe'
            build(runtime,output,Path('tools/kevent_poke_probe.c').resolve(),'poke')
            self.assertTrue((output/'poke').is_file())
            self.assertTrue((output/'poke_sim').is_file())

    def test_runner_pins_owner_and_reuses_provider_prefix(self):
        from tools import run_kevent_poke_probe as runner
        self.assertEqual(runner.DOCKER[-1], 'xsim-native')
        self.assertEqual(runner.PREFIX, runner.PROVIDER.parent/'prefix')
        self.assertNotIn('display-systemstatus', str(runner.PREFIX))
