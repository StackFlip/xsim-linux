import unittest
from tools.reduce_server_perf import reduce

class ReduceServerPerfTests(unittest.TestCase):
    def test_scope_time_and_leaf_not_inclusive_double_count(self):
        def sample(pid, time):
            return f'server {pid}/{pid} {time}: cpu-clock: \n  abc hash (/server)\n  def caller (/server)\n\n'
        r=reduce(sample(1,10)+sample(2,10)+sample(1,20),{1},9,11)
        self.assertEqual(r['samples'],1)
        self.assertEqual(r['leaf'][0]['function'],'hash')
        self.assertEqual(len(r['inclusive']),2)
        self.assertEqual(r['callers'][0]['caller'],'caller')
