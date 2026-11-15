import unittest
from tools.inventory_xsim import descendants,collect


class InventoryTests(unittest.TestCase):
    def test_excludes_unrelated_host_processes(self):
        events=[dict(ev='ancestry',pid=2,ppid=1),dict(ev='actor',pid=3,ppid=2),dict(ev='actor',pid=4,ppid=1),
                dict(ev='open',pid=3,path='/mine'),dict(ev='open',pid=4,path='/unrelated')]
        self.assertEqual(descendants(events,[2]),{2,3})
        self.assertEqual(collect(events,descendants(events,[2])),{'/mine':{'open'}})
