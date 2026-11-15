import unittest
from tools.replay_xsim_inventory import canonical, TREE


class CanonicalTests(unittest.TestCase):
    def test_fixed_overlay_namespace_alias(self):
        alias='/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay'
        self.assertEqual(canonical(alias+'/usr/lib/a',{}, {},68),str(TREE/'overlay/usr/lib/a'))
    def test_lower_layer(self):
        self.assertEqual(canonical('/usr/lib/a',dict(mnt=4,dev=68),{4:dict(internal=True)},68),'/usr/libexec/darling/usr/lib/a')
