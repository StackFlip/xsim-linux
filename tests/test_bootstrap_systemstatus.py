import unittest
from tools.inspect_bootstrap_systemstatus import owned, PREFIX


class SystemStatusOwnershipTests(unittest.TestCase):
    def test_requires_ancestry_in_exact_owned_prefix(self):
        server = dict(pid=1, ppid=0, comm='darlingserver', argv=['darlingserver', PREFIX])
        child = dict(pid=2, ppid=1, comm='mldr', argv=['systemstatusd'])
        self.assertTrue(owned(child, [server, child]))
        self.assertFalse(owned(child, [child]))
        self.assertFalse(owned(child, [dict(server, argv=['darlingserver', '/other']), child]))
        self.assertFalse(owned(child, [dict(child, ppid=2)]))
