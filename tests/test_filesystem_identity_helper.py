"""First-send staging executes before synthetic transport and ordinary faults."""
import unittest
from tests import test_filesystem_identity_bootstrap as bootstrap

class HelperLaunchTests(unittest.TestCase):
    def test_launch_before_first_send_signal_and_fault(self):
        bootstrap.BootstrapObserverTests.qualify(self,timed=False,launched=True)

    def test_owned_launch_boundary_follows_child_before_send(self):
        bootstrap.BootstrapObserverTests.qualify(self,timed=False,launched='attach')
