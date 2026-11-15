import unittest
from tools.compare_simulator_bindings import ordinal_name, resolve, difference

class SimulatorBindingsTests(unittest.TestCase):
    def test_ordinals(self):
        self.assertEqual(ordinal_name(2, [{'name':'a'}, {'name':'b'}]), 'b')
        self.assertEqual(ordinal_name(-3, []), '<weak>')
        with self.assertRaises(ValueError): ordinal_name(1, [])

    def test_reexport_cycle_and_alias(self):
        images = {'a': {'exports': {}, 'dependencies': [{'name':'b','kind':'REEXPORT'}]},
                  'b': {'exports': {'s': {'reexport':False}}, 'dependencies': []}}
        self.assertEqual(resolve(images, 'a', 's'), 'b')
        images['b']['exports'] = {'t': {'reexport':True,'library':'a','alias':'s'}}
        images['b']['dependencies'] = [{'name':'a','kind':'REEXPORT'}]
        self.assertEqual(resolve(images, 'a', 's'), '<unresolved>')
        self.assertTrue(resolve(images, 'external', 's').startswith('<external:'))

    def test_difference_keeps_flags_and_dependency_order(self):
        self.assertFalse(difference({'address':1}, {'address':2}))
        self.assertTrue(difference({'flags':0}, {'flags':4}))
        self.assertTrue(difference(['a','b'], ['b','a']))
