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

    def test_contains_string_subject_non_string_search(self):
        # GH-406: contains() with a string subject and a non-string
        # search argument must return False instead of raising TypeError.
        self.assertFalse(jmespath.search('contains(a, `123`)', {'a': 'foobar'}))
        self.assertFalse(jmespath.search('contains(a, `null`)', {'a': 'foobar'}))
        self.assertFalse(jmespath.search('contains(a, `true`)', {'a': 'foobar'}))
        self.assertFalse(jmespath.search('contains(a, `[1]`)', {'a': 'foobar'}))
        # String search against a string subject still works.
        self.assertTrue(jmespath.search("contains(a, 'bar')", {'a': 'foobar'}))
        self.assertFalse(jmespath.search("contains(a, 'baz')", {'a': 'foobar'}))

    def test_contains_does_not_conflate_bool_and_int(self):
        # GH-406: JMESPath equality does not treat true == 1 or false == 0,
        # so contains() must not report a bool as present in a number list
        # (or vice versa) even though Python's `in` operator does.
        self.assertFalse(jmespath.search('contains(`[true]`, `1`)', {}))
        self.assertFalse(jmespath.search('contains(`[false]`, `0`)', {}))
        self.assertFalse(jmespath.search('contains(`[1]`, `true`)', {}))
        self.assertFalse(jmespath.search('contains(`[0]`, `false`)', {}))
        # Same-type comparisons still work.
        self.assertTrue(jmespath.search('contains(`[true]`, `true`)', {}))
        self.assertTrue(jmespath.search('contains(`[1]`, `1`)', {}))
        self.assertFalse(jmespath.search('contains(`[1]`, `2`)', {}))
