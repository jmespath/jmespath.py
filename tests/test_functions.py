#!/usr/bin/env python
from tests import unittest
from datetime import datetime, timedelta
import json

import jmespath
from jmespath import exceptions


class TestFunctions(unittest.TestCase):

    def test_can_max_datetimes(self):
        # This is python specific behavior, but JMESPath does not specify what
        # you should do with language specific types.  We're going to add the
        # ability that ``to_string`` will always default to str()'ing values it
        # doesn't understand.
        data = [datetime.now(), datetime.now() + timedelta(seconds=1)]
        result = jmespath.search('max([*].to_string(@))', data)
        self.assertEqual(json.loads(result), str(data[-1]))

    def test_type_error_messages(self):
        with self.assertRaises(exceptions.JMESPathTypeError) as e:
            jmespath.search('length(@)', 2)
        exception = e.exception
        # 1. Function name should be in error message
        self.assertIn('length()', str(exception))
        # 2. Mention it's an invalid type
        self.assertIn('invalid type for value: 2', str(exception))
        # 3. Mention the valid types:
        self.assertIn("expected one of: ['string', 'array', 'object']",
                      str(exception))
        # 4. Mention the actual type.
        self.assertIn('received: "number"', str(exception))

    def test_singular_in_error_message(self):
        with self.assertRaises(exceptions.ArityError) as e:
            jmespath.search('length(@, @)', [0, 1])
        exception = e.exception
        self.assertEqual(
            str(exception),
            'Expected 1 argument for function length(), received 2')

    def test_error_message_is_pluralized(self):
        with self.assertRaises(exceptions.ArityError) as e:
            jmespath.search('sort_by(@)', [0, 1])
        exception = e.exception
        self.assertEqual(
            str(exception),
            'Expected 2 arguments for function sort_by(), received 1')

    def test_variadic_is_pluralized(self):
        with self.assertRaises(exceptions.VariadictArityError) as e:
            jmespath.search('not_null()', 'foo')
        exception = e.exception
        self.assertEqual(
            str(exception),
            'Expected at least 1 argument for function not_null(), received 0')

    def test_to_number_rejects_non_json_numbers(self):
        # int() and float() accept all of these, the JSON number grammar
        # does not, and the spec says a string that isn't a valid JSON
        # number converts to null.
        for value in ['NaN', 'nan', 'Infinity', '-Infinity', 'inf',
                      '1_000', ' 42 ', '+5', '05', '\u0661\u0662']:
            self.assertIsNone(jmespath.search('to_number(@)', value), value)

    def test_to_number_still_parses_json_numbers(self):
        self.assertEqual(jmespath.search('to_number(@)', '4'), 4)
        self.assertEqual(jmespath.search('to_number(@)', '-1.5'), -1.5)
        self.assertEqual(jmespath.search('to_number(@)', '1e21'), 1e21)

    def test_to_number_of_expref_is_null(self):
        self.assertIsNone(jmespath.search('to_number(&foo)', {}))

    def test_nan_string_does_not_pass_a_numeric_bound(self):
        # A NaN is not null and type() calls it a number, but every
        # ordering comparison against it is false.
        data = {'items': [{'amount': '10'}, {'amount': '5000'},
                          {'amount': 'NaN'}]}
        self.assertEqual(
            jmespath.search('items[?to_number(amount) != null && '
                            '!(to_number(amount) > `1000`)].amount', data),
            ['10'])
