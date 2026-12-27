import operator

from jmespath import functions
from jmespath.compat import string_type
from numbers import Number


def _equals(x, y):
    if type(x) is bool:
        if type(y) is bool:
            return x is y
        if _is_actual_number(y) and (y == 0 or y == 1):
            return False
        return x == y
    if type(y) is bool:
        if _is_actual_number(x) and (x == 0 or x == 1):
            return False
        return x == y
    return x == y


def _is_special_number_case(x, y):
    # We need to special case comparing 0 or 1 to
    # True/False.  While normally comparing any
    # integer other than 0/1 to True/False will always
    # return False.  However 0/1 have this:
    # >>> 0 == True
    # False
    # >>> 0 == False
    # True
    # >>> 1 == True
    # True
    # >>> 1 == False
    # False
    #
    # Also need to consider that:
    # >>> 0 in [True, False]
    # True
    if type(y) is bool:
        return _is_actual_number(x) and (x == 0 or x == 1)
    if type(x) is bool:
        return _is_actual_number(y) and (y == 0 or y == 1)
    return False


def _is_comparable(x):
    # The spec doesn't officially support string types yet,
    # but enough people are relying on this behavior that
    # it's been added back.  This should eventually become
    # part of the official spec.
    tx = type(x)
    if tx is int or tx is float or tx is string_type:
        return True
    if tx is bool or x is None or tx is list or tx is dict:
        return False
    return _is_actual_number(x) or isinstance(x, string_type)


def _is_actual_number(x):
    # We need to handle python's quirkiness with booleans,
    # specifically:
    #
    # >>> isinstance(False, int)
    # True
    # >>> isinstance(True, int)
    # True
    tx = type(x)
    if tx is int or tx is float:
        return True
    if tx is bool or tx is str or x is None or tx is list or tx is dict:
        return False
    return isinstance(x, Number)


class Options(object):
    """Options to control how a JMESPath function is evaluated."""
    def __init__(self, dict_cls=None, custom_functions=None):
        #: The class to use when creating a dict.  The interpreter
        #  may create dictionaries during the evaluation of a JMESPath
        #  expression.  For example, a multi-select hash will
        #  create a dictionary.  By default we use a dict() type.
        #  You can set this value to change what dict type is used.
        #  The most common reason you would change this is if you
        #  want to set a collections.OrderedDict so that you can
        #  have predictable key ordering.
        self.dict_cls = dict_cls
        self.custom_functions = custom_functions


class _Expression(object):
    def __init__(self, expression, interpreter):
        self.expression = expression
        self.interpreter = interpreter

    def visit(self, node, *args, **kwargs):
        return self.interpreter.visit(node, *args, **kwargs)


class Visitor(object):
    def __init__(self):
        self._method_cache = {}

    def visit(self, node, *args, **kwargs):
        node_type = node['type']
        try:
            method = self._method_cache[node_type]
        except KeyError:
            method = getattr(
                self, 'visit_%s' % node_type, self.default_visit)
            self._method_cache[node_type] = method
        return method(node, *args, **kwargs)

    def default_visit(self, node, *args, **kwargs):
        raise NotImplementedError("default_visit")


class TreeInterpreter(Visitor):
    COMPARATOR_FUNC = {
        'eq': _equals,
        'ne': lambda x, y: not _equals(x, y),
        'lt': operator.lt,
        'gt': operator.gt,
        'lte': operator.le,
        'gte': operator.ge
    }
    _EQUALITY_OPS = ('eq', 'ne')
    MAP_TYPE = dict

    def __init__(self, options=None):
        super(TreeInterpreter, self).__init__()
        self._dict_cls = self.MAP_TYPE
        if options is None:
            options = Options()
        self._options = options
        if options.dict_cls is not None:
            self._dict_cls = self._options.dict_cls
        if options.custom_functions is not None:
            self._functions = self._options.custom_functions
        else:
            self._functions = functions.Functions()

    def _get_method(self, node_type):
        try:
            return self._method_cache[node_type]
        except KeyError:
            method = getattr(
                self, 'visit_%s' % node_type, self.default_visit)
            self._method_cache[node_type] = method
            return method

    def _visit(self, node, value):
        node_type = node['type']
        try:
            method = self._method_cache[node_type]
        except KeyError:
            method = getattr(
                self, 'visit_%s' % node_type, self.default_visit)
            self._method_cache[node_type] = method
        return method(node, value)

    def default_visit(self, node, *args, **kwargs):
        raise NotImplementedError(node['type'])

    def visit_subexpression(self, node, value):
        result = value
        cache = self._method_cache
        for child in node['children']:
            node_type = child['type']
            try:
                method = cache[node_type]
            except KeyError:
                method = self._get_method(node_type)
            result = method(child, result)
        return result

    def visit_field(self, node, value):
        if type(value) is dict:
            return value.get(node['value'])
        try:
            return value.get(node['value'])
        except AttributeError:
            return None

    def visit_comparator(self, node, value):
        op = node['value']
        children = node['children']
        left = self._visit(children[0], value)
        right = self._visit(children[1], value)
        if op == 'eq':
            return _equals(left, right)
        if op == 'ne':
            return not _equals(left, right)
        # Ordering operators are only valid for numbers (and strings).
        # Evaluating any other type with a comparison operator
        # will yield a None value.
        t_left = type(left)
        t_right = type(right)
        if (t_left is int or t_left is float) and (t_right is int or t_right is float):
            return self.COMPARATOR_FUNC[op](left, right)
        if t_left is string_type and t_right is string_type:
            return self.COMPARATOR_FUNC[op](left, right)
        if not (_is_comparable(left) and _is_comparable(right)):
            return None
        return self.COMPARATOR_FUNC[op](left, right)

    def visit_current(self, node, value):
        return value

    def visit_expref(self, node, value):
        return _Expression(node['children'][0], self)

    def visit_function_expression(self, node, value):
        visit = self._visit
        resolved_args = [visit(child, value) for child in node['children']]
        return self._functions.call_function(node['value'], resolved_args)

    def visit_filter_projection(self, node, value):
        children = node['children']
        base = self._visit(children[0], value)
        if not isinstance(base, list):
            return None
        rhs_node = children[1]
        comparator_node = children[2]
        comp_visit = self._get_method(comparator_node['type'])
        rhs_visit = self._get_method(rhs_node['type'])
        collected = []
        append = collected.append
        is_true = self._is_true
        for element in base:
            matched = comp_visit(comparator_node, element)
            if matched is True or (
                matched is not False and matched is not None and is_true(matched)
            ):
                current = rhs_visit(rhs_node, element)
                if current is not None:
                    append(current)
        return collected

    def visit_flatten(self, node, value):
        base = self._visit(node['children'][0], value)
        if not isinstance(base, list):
            # Can't flatten the object if it's not a list.
            return None
        merged_list = []
        extend = merged_list.extend
        append = merged_list.append
        for element in base:
            if isinstance(element, list):
                extend(element)
            else:
                append(element)
        return merged_list

    def visit_identity(self, node, value):
        return value

    def visit_index(self, node, value):
        # Even though we can index strings, we don't
        # want to support that.
        if not isinstance(value, list):
            return None
        try:
            return value[node['value']]
        except IndexError:
            return None

    def visit_index_expression(self, node, value):
        result = value
        visit = self._visit
        for child in node['children']:
            result = visit(child, result)
        return result

    def visit_slice(self, node, value):
        if not isinstance(value, list):
            return None
        s = slice(*node['children'])
        return value[s]

    def visit_key_val_pair(self, node, value):
        return self._visit(node['children'][0], value)

    def visit_literal(self, node, value):
        return node['value']

    def visit_multi_select_dict(self, node, value):
        if value is None:
            return None
        collected = self._dict_cls()
        visit = self._visit
        for child in node['children']:
            if child['type'] == 'key_val_pair':
                collected[child['value']] = visit(child['children'][0], value)
            else:
                collected[child['value']] = visit(child, value)
        return collected

    def visit_multi_select_list(self, node, value):
        if value is None:
            return None
        visit = self._visit
        return [visit(child, value) for child in node['children']]

    def visit_or_expression(self, node, value):
        children = node['children']
        matched = self._visit(children[0], value)
        if self._is_false(matched):
            matched = self._visit(children[1], value)
        return matched

    def visit_and_expression(self, node, value):
        children = node['children']
        matched = self._visit(children[0], value)
        if matched is False or matched is None or (
            matched is not True and self._is_false(matched)
        ):
            return matched
        return self._visit(children[1], value)

    def visit_not_expression(self, node, value):
        original_result = self._visit(node['children'][0], value)
        if _is_actual_number(original_result) and original_result == 0:
            # Special case for 0, !0 should be false, not true.
            # 0 is not a special cased integer in jmespath.
            return False
        return not original_result

    def visit_pipe(self, node, value):
        result = value
        visit = self._visit
        for child in node['children']:
            result = visit(child, result)
        return result

    def visit_projection(self, node, value):
        children = node['children']
        base = self._visit(children[0], value)
        if not isinstance(base, list):
            return None
        rhs_node = children[1]
        rhs_visit = self._get_method(rhs_node['type'])
        collected = []
        append = collected.append
        for element in base:
            current = rhs_visit(rhs_node, element)
            if current is not None:
                append(current)
        return collected

    def visit_value_projection(self, node, value):
        children = node['children']
        base = self._visit(children[0], value)
        try:
            base = base.values()
        except AttributeError:
            return None
        rhs_node = children[1]
        rhs_visit = self._get_method(rhs_node['type'])
        collected = []
        append = collected.append
        for element in base:
            current = rhs_visit(rhs_node, element)
            if current is not None:
                append(current)
        return collected

    def _is_false(self, value):
        # This looks weird, but we're explicitly using equality checks
        # because the truth/false values are different between
        # python and jmespath.
        if value:
            return False
        return (value is False or value is None or
                value == '' or value == [] or value == {})

    def _is_true(self, value):
        if value:
            return True
        return not (value is False or value is None or
                    value == '' or value == [] or value == {})


class GraphvizVisitor(Visitor):
    def __init__(self):
        super(GraphvizVisitor, self).__init__()
        self._lines = []
        self._count = 1

    def visit(self, node, *args, **kwargs):
        self._lines.append('digraph AST {')
        current = '%s%s' % (node['type'], self._count)
        self._count += 1
        self._visit(node, current)
        self._lines.append('}')
        return '\n'.join(self._lines)

    def _visit(self, node, current):
        self._lines.append('%s [label="%s(%s)"]' % (
            current, node['type'], node.get('value', '')))
        for child in node.get('children', []):
            child_name = '%s%s' % (child['type'], self._count)
            self._count += 1
            self._lines.append('  %s -> %s' % (current, child_name))
            self._visit(child, child_name)
