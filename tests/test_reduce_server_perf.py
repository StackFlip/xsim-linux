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

    def test_threads_separate_and_frequency(self):
        from tools.reduce_server_perf import reduce_threads
        text='server 1/1 10.2: cpu-clock: \n  abc a (/server)\n\nserver 1/2 10.3: cpu-clock: \n  abc b (/server)\n\n'
        rows=reduce_threads(text,1,10,11,1)
        self.assertEqual(rows['1']['leaf'][0]['function'],'a')
        self.assertEqual(rows['2']['inclusive'][0]['estimated_cpu_seconds'],1)
        self.assertEqual(rows['1']['seconds_at_90_percent'],1)

    def test_task_cpu_clips_phase_and_rejects_reuse(self):
        from tools.reduce_server_perf import task_cpu
        def row(time,ticks,start=2):
            return dict(unix=time,hz=100,processes=[dict(pid=1,start_ticks=2,argv='/usr/bin/darlingserver',tasks=[dict(pid=1,start_ticks=start,utime=ticks,stime=0)])])
        r=task_cpu([row(10,0),row(11,100),row(12,200,3)],10.5,12)
        self.assertEqual(r['cpu_seconds']['1'],.5)
        self.assertEqual(r['seconds_at_90_percent']['1'],.5)
