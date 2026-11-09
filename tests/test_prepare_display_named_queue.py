import unittest
from pathlib import Path
from tools import prepare_display_named_queue as task

class NamedQueuePreparationTests(unittest.TestCase):
    def test_receiving_report_uses_one_frozen_provider_and_new_prefix(self):
        old=task.base.PREFIX
        report=dict(prefix=str(old),files={'darlingserver':dict(snapshot='old',sha256='old',installed_path='/usr/bin/darlingserver')})
        updated=task.update_report(report,Path('/capture'),Path('/new-prefix'),{'files':{'darlingserver':'hash'}})
        self.assertEqual(updated['prefix'],'/new-prefix')
        self.assertEqual(updated['files']['darlingserver']['snapshot'],str(task.PROVIDER/'darlingserver'))
        self.assertEqual(updated['files']['darlingserver']['sha256'],'hash')
        self.assertEqual(report['prefix'],str(old))
