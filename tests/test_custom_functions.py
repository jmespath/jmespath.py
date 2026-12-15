import unittest

import jmespath
from jmespath import exceptions, functions


class CustomFunctions(functions.Functions):
    @functions.signature({'types': ['string', 'array', 'object', 'null']})
    def _func_length0(self, s):
        return 0 if s is None else len(s)


    @functions.signature({'types': ['number', 'array-number']})
    def _func_total(self, value):
        return sum(value) if isinstance(value, list) else value


class TestCustomFunctions(unittest.TestCase):
    def setUp(self):
        self.options = jmespath.Options(custom_functions=CustomFunctions())

    def test_null_to_nonetype(self):
        data = {
            'a': {
                'b': [1, 2, 3]
            }
        }

        self.assertEqual(jmespath.search('length0(a.b)', data, self.options), 3)
        self.assertEqual(jmespath.search('length0(a.c)', data, self.options), 0)

    def test_typed_array_and_scalar_signature(self):
        self.assertEqual(jmespath.search('total(@)', 3, self.options), 3)
        self.assertEqual(jmespath.search('total(@)', [1, 2], self.options), 3)
        self.assertEqual(jmespath.search('total(@)', [], self.options), 0)

    def test_typed_array_still_checks_element_types(self):
        with self.assertRaises(exceptions.JMESPathTypeError):
            jmespath.search('total(@)', [1, '2'], self.options)
