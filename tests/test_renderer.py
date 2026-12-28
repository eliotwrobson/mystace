import collections
import typing as t

import pytest

from mystace import (
    DelimiterError,
    MissingClosingTagError,
    MustacheRenderer,
    MystaceError,
    StrayClosingTagError,
    create_mustache_tree,
    render_from_template,
)
from mystace.util import html_escape

# TODO get test cases from here https://gitlab.com/ergoithz/ustache/-/blob/master/tests.py?ref_type=heads
# and here https://github.com/michaelrccurtis/moosetash/blob/main/tests/test_context.py


def test_mini() -> None:
    n = 10
    names = {f"thing{i}": i for i in range(n)}
    template = "".join(R"{{" + name + R"}}" for name in names)

    expected = "".join(str(i) for i in range(n))

    res = render_from_template(template, names)
    assert expected == res


# Tests adapted from: https://github.com/noahmorrison/chevron/blob/main/test_spec.py


def test_unclosed_sections() -> None:
    with pytest.raises(StrayClosingTagError):
        render_from_template("{{# section }} oops {{/ wrong_section }}")

    with pytest.raises(MissingClosingTagError):
        render_from_template("{{# section }} end of file")


def test_unicode_basic() -> None:
    args = {"template": "(╯°□°）╯︵ ┻━┻"}

    result = render_from_template(**args)  # type: ignore
    expected = "(╯°□°）╯︵ ┻━┻"

    assert result == expected


def test_unicode_variable() -> None:
    args = {"template": "{{ table_flip }}", "data": {"table_flip": "(╯°□°）╯︵ ┻━┻"}}

    result = render_from_template(**args)  # type: ignore
    expected = "(╯°□°）╯︵ ┻━┻"

    assert result == expected


def test_unicode_partial() -> None:
    args = {
        "template": "{{> table_flip }}",
        "partials": {"table_flip": "(╯°□°）╯︵ ┻━┻"},
    }

    result = render_from_template(**args)  # type: ignore
    expected = "(╯°□°）╯︵ ┻━┻"

    assert result == expected


def test_missing_key_partial() -> None:
    args = {
        "template": "before, {{> with_missing_key }}, after",
        "partials": {
            "with_missing_key": "{{#missing_key}}bloop{{/missing_key}}",
        },
    }

    result = render_from_template(**args)  # type: ignore
    expected = "before, , after"

    assert result == expected


def test_listed_data() -> None:
    args = {"template": "{{# . }}({{ . }}){{/ . }}", "data": [1, 2, 3, 4, 5]}

    result = render_from_template(**args)  # type: ignore
    expected = "(1)(2)(3)(4)(5)"

    assert result == expected


def test_recursion() -> None:
    args = {
        "template": "{{# 1.2 }}{{# data }}{{.}}{{/ data }}{{/ 1.2 }}",
        "data": {"1": {"2": [{"data": ["1", "2", "3"]}]}},
    }

    result = render_from_template(**args)  # type: ignore
    expected = "123"

    assert result == expected


def test_unicode_inside_list() -> None:
    args = {"template": "{{#list}}{{.}}{{/list}}", "data": {"list": ["☠"]}}

    result = render_from_template(**args)  # type: ignore
    expected = "☠"

    assert result == expected


def test_falsy() -> None:
    # https://github.com/noahmorrison/chevron/blob/main/test_spec.py#L178
    args = {
        "template": "{{null}}{{false}}{{list}}{{dict}}{{zero}}",
        "data": {"null": None, "false": False, "list": [], "dict": {}, "zero": 0},
    }

    result = render_from_template(**args)  # type: ignore
    expected = "False0"

    assert result == expected


# TODO https://github.com/eliotwrobson/mystace/issues/3
# def test_complex():
#     class Complex:
#         def __init__(self):
#             self.attr = 42

#     args = {
#         "template": "{{comp.attr}} {{int.attr}}",
#         "data": {"comp": Complex(), "int": 1},
#     }

#     result = render(**args)
#     expected = "42 "

#     assert result == expected


# https://github.com/noahmorrison/chevron/issues/17
def test_inverted_coercion() -> None:
    args = {
        "template": "{{#object}}{{^child}}{{.}}{{/child}}{{/object}}",
        "data": {"object": ["foo", "bar", {"child": True}, "baz"]},
    }

    result = render_from_template(**args)  # type: ignore
    expected = "foobarbaz"

    assert result == expected


def test_closing_tag_only() -> None:
    # NOTE the expected output differs from the original test case
    # https://github.com/noahmorrison/chevron/blob/main/test_spec.py#L225
    args = {"template": "{{ foo } bar", "data": {"foo": "xx"}}

    with pytest.raises(MystaceError):
        render_from_template(**args)  # type: ignore
    # expected = "{{ foo } bar"

    # assert res == expected


# TODO check the original test case, since I'm not 1000% sure how I change this before.
@pytest.mark.xfail
def test_current_line_rest() -> None:
    # NOTE the expected output differs from the original test case
    # https://github.com/noahmorrison/chevron/blob/main/test_spec.py#L233
    args = {"template": "first line\nsecond line\n {{ foo } bar", "data": {"foo": "xx"}}

    res = render_from_template(**args)  # type: ignore
    expected = "first line\nsecond line\n {{ foo } bar"

    assert res == expected


def test_no_opening_tag() -> None:
    args = {
        "template": "oops, no opening tag {{/ closing_tag }}",
        "data": {"foo": "xx"},
    }

    with pytest.raises(StrayClosingTagError):
        render_from_template(**args)  # type: ignore


# https://github.com/noahmorrison/chevron/issues/17
# def test_callable_1():
#     args_passed = {}

#     def first(content, render):
#         args_passed["content"] = content
#         args_passed["render"] = render

#         return "not implemented"

#     args = {
#         "template": "{{{postcode}}} {{#first}} {{{city}}} || {{{town}}} "
#         "|| {{{village}}} || {{{state}}} {{/first}}",
#         "data": {
#             "postcode": "1234",
#             "city": "Mustache City",
#             "state": "Nowhere",
#             "first": first,
#         },
#     }

#     result = render(**args)
#     expected = "1234 not implemented"
#     template_content = (
#         " {{& city }} || {{& town }} || {{& village }} " "|| {{& state }} "
#     )

#     assert result == expected
#     assert args_passed["content"] == template_content


# def test_callable_2():

#     def first(content, render):
#         result = render(content)
#         result = [x.strip() for x in result.split(" || ") if x.strip()]
#         return result[0]

#     args = {
#         "template": "{{{postcode}}} {{#first}} {{{city}}} || {{{town}}} "
#         "|| {{{village}}} || {{{state}}} {{/first}}",
#         "data": {
#             "postcode": "1234",
#             "town": "Mustache Town",
#             "state": "Nowhere",
#             "first": first,
#         },
#     }

#     result = render(**args)
#     expected = "1234 Mustache Town"

#     assert result == expected


# def test_callable_3():
#     """Test generating some data within the function"""

#     def first(content, render):
#         result = render(content, {"city": "Injected City"})
#         result = [x.strip() for x in result.split(" || ") if x.strip()]
#         return result[0]

#     args = {
#         "template": "{{{postcode}}} {{#first}} {{{city}}} || {{{town}}} "
#         "|| {{{village}}} || {{{state}}} {{/first}}",
#         "data": {
#             "postcode": "1234",
#             "town": "Mustache Town",
#             "state": "Nowhere",
#             "first": first,
#         },
#     }

#     result = render(**args)
#     expected = "1234 Injected City"

#     assert result == expected


# def test_callable_4():
#     """Test render of partial inside lambda"""

#     def function(content, render):
#         return render(content)

#     args = {
#         "template": "{{#function}}{{>partial}}{{!comment}}{{/function}}",
#         "partials": {
#             "partial": "partial content",
#         },
#         "data": {
#             "function": function,
#         },
#     }

#     result = render(**args)
#     expected = "partial content"

#     assert result == expected


# https://github.com/noahmorrison/chevron/issues/39
def test_nest_loops_with_same_key() -> None:
    args = {"template": "A{{#x}}B{{#x}}{{.}}{{/x}}C{{/x}}D", "data": {"x": ["z", "x"]}}

    result = render_from_template(**args)  # type: ignore
    expected = "ABzxCBzxCD"

    assert result == expected


# https://github.com/noahmorrison/chevron/issues/49
def test_partial_indentation() -> None:
    args = {"template": "\t{{> count }}", "partials": {"count": "\tone\n\ttwo"}}

    result = render_from_template(**args)  # type: ignore
    expected = "\t\tone\n\t\ttwo"

    assert result == expected


# https://github.com/noahmorrison/chevron/issues/52
# TODO implement this and feed in lambdas test cases.
def test_indexed() -> None:
    args = {
        "template": "count {{count.0}}, {{count.1}}, {{count.100}}, {{nope.0}}",
        "data": {
            "count": [5, 4, 3, 2, 1],
        },
    }

    result = render_from_template(**args)  # type: ignore
    expected = "count 5, 4, , "

    assert result == expected


def test_iterator_scope_indentation() -> None:
    args = {
        "data": {
            "thing": ["foo", "bar", "baz"],
        },
        "template": "{{> count }}",
        "partials": {
            "count": "    {{> iter_scope }}",
            "iter_scope": "foobar\n{{#thing}}\n {{.}}\n{{/thing}}",
        },
    }

    result = render_from_template(**args)  # type: ignore
    expected = "    foobar\n     foo\n     bar\n     baz\n"

    assert result == expected


def test_partial_section_indentation() -> None:
    template = "<ul>\n  {{>items}}\n</ul>\n"
    partials = {"items": "{{#items}}\n<li>\n  {{.}}\n</li>\n{{/items}}\n"}
    data = {"items": ["a", "b"]}

    expected = "<ul>\n  <li>\n    a\n  </li>\n  <li>\n    b\n  </li>\n</ul>\n"
    assert render_from_template(template, data, partials) == expected


def test_partial_not_standalone_is_not_indented() -> None:
    partials = {"partial": "one\ntwo"}

    result = render_from_template("list: {{>partial}}", {}, partials)
    assert result == "list: one\ntwo"

    result = render_from_template("  {{>partial}} end", {}, partials)
    assert result == "  one\ntwo end"


def test_partial_indentation_does_not_apply_to_data() -> None:
    result = render_from_template(
        "  {{>partial}}\n", {"content": "a\nb"}, {"partial": "{{content}}\nc\n"}
    )
    assert result == "  a\nb\n  c\n"


def test_partial_at_different_indentations() -> None:
    renderer = MustacheRenderer.from_template(
        "{{>p}}\n  {{>p}}\n    {{>p}}\n", {"p": "a\nb\n"}
    )
    expected = "a\nb\n  a\n  b\n    a\n    b\n"

    assert renderer.render({}) == expected
    assert renderer.render({}) == expected


def test_changing_partials_after_creating_renderer() -> None:
    partials = {"p": create_mustache_tree("old")}
    renderer = MustacheRenderer(create_mustache_tree("{{>p}}"), partials)
    assert renderer.render({}) == "old"

    partials["p"] = create_mustache_tree("new")
    assert renderer.render({}) == "new"


def test_render_from_template_with_different_partials() -> None:
    # Templates are cached between calls, but the partials must not be tied to them
    assert render_from_template("{{>p}}", {}, {"p": "one"}) == "one"
    assert render_from_template("{{>p}}", {}, {"p": "two"}) == "two"
    assert render_from_template("{{>p}}", {}) == ""


def test_deep_recursion() -> None:
    depth = 5_000
    data: dict = {"child": None}
    for _ in range(depth):
        data = {"child": data}

    partials = {"node": "x{{#child}}{{>node}}{{/child}}"}
    assert render_from_template("{{>node}}", data, partials) == "x" * (depth + 1)

    template = "{{#a}}" * depth + "x" + "{{/a}}" * depth
    assert render_from_template(template, {"a": True}) == "x"


def test_inline_whitespace_between_standalone_tags() -> None:
    template = "{{#a}}\n  {{/a}}"
    assert render_from_template(template, {"a": True}) == ""


def test_tab_indentation_after_same_partial_inline() -> None:
    result = render_from_template("xx{{>p}}\n\t\t{{>p}}\n", {}, {"p": "a\nb\n"})
    assert result == "xxa\nb\n\n\t\ta\n\t\tb\n"


# Required tests added to the spec after v1.4.1, which is the version in test_specs
@pytest.mark.parametrize(
    "template,data,expected",
    [
        ("{{a.b}}", {"a.b": "c"}, ""),
        ("{{a.b}}", {"a.b": "c", "a": {"b": "d"}}, "d"),
        (
            "{{template}}: {{planet}}",
            {"template": "{{planet}}", "planet": "Earth"},
            "{{planet}}: Earth",
        ),
    ],
)
def test_newer_spec_cases(template: str, data: dict, expected: str) -> None:
    assert render_from_template(template, data) == expected


def test_tuple_section() -> None:
    data = {"items": (1, 2), "empty": ()}
    template = "{{#items}}({{.}}){{/items}}{{^empty}}none{{/empty}} {{items.1}}"
    assert render_from_template(template, data) == "(1)(2)none 2"


def test_none_in_list_does_not_hide_outer_context() -> None:
    data = {"items": [None, 1], "x": "X"}
    assert render_from_template("{{#items}}{{x}}{{/items}}", data) == "XX"


@pytest.mark.parametrize(
    "template,error_type,message",
    [
        ("a\nb {{foo", MystaceError, 'Tag not closed: "{{foo" (line 2, column 3)'),
        ("{{", MystaceError, 'Tag not closed: "{{" (line 1, column 1)'),
        (
            "a\n{{{foo}}\nb",
            MystaceError,
            'Tag not closed: "{{{foo}}" (line 2, column 1)',
        ),
        (
            "a\n {{= | =}}",
            DelimiterError,
            "Delimiter tag must contain exactly 2 delimiters, got 1 (line 2, column 2)",
        ),
        (
            "a\n{{/foo}}",
            StrayClosingTagError,
            'Opening tag for "foo" not found (line 2, column 1)',
        ),
        (
            "{{/}}",
            StrayClosingTagError,
            'Opening tag for "" not found (line 1, column 1)',
        ),
        (
            "{{! c }}\n{{#a}}\n  {{x}}{{/b}}",
            StrayClosingTagError,
            (
                'Closing tag "b" (line 3, column 8) does not match '
                'section "a" (line 2, column 1)'
            ),
        ),
        (
            "{{#a}}{{/a}}\n{{=<% %>=}}<%^b%><%#c%><%/c%>",
            MissingClosingTagError,
            'Missing closing tag for "b" (line 2, column 12)',
        ),
    ],
)
def test_error_messages(
    template: str, error_type: type[MystaceError], message: str
) -> None:
    for render in (
        render_from_template,
        lambda *args: MustacheRenderer.from_template(args[0], *args[2:]),
    ):
        with pytest.raises(MystaceError) as exc_info:
            render(template, {})
        assert exc_info.type is error_type
        assert str(exc_info.value) == message

        # Errors in partials say which partial they're from
        with pytest.raises(MystaceError) as exc_info:
            render("{{>p}}", {}, {"p": template})
        assert exc_info.type is error_type
        assert str(exc_info.value) == f'In partial "p": {message}'


# https://github.com/noahmorrison/chevron/pull/73
@pytest.mark.xfail
def test_namedtuple_data() -> None:
    NT = collections.namedtuple("NT", ["foo", "bar"])
    args = {"template": "{{foo}} {{bar}}", "data": NT("hello", "world")}

    result = render_from_template(**args)  # type: ignore
    expected = "hello world"

    assert result == expected


@pytest.mark.xfail
def test_get_key_not_in_dunder_dict_returns_attribute() -> None:
    class C:
        foo = "bar"

    instance = C()
    assert "foo" not in instance.__dict__

    args = {"template": "{{foo}}", "data": instance}
    result = render_from_template(**args)  # type: ignore
    expected = "bar"

    assert result == expected


# https://github.com/noahmorrison/chevron/pull/94
# TODO try to add this attribute later.
# def test_keep():
#     args = {
#         "template": "{{ first }} {{ second }} {{ third }}",
#         "data": {
#             "first": "1st",
#             "third": "3rd",
#         },
#     }

#     result = render(**args)
#     expected = "1st  3rd"
#     assert result == expected

#     args["keep"] = True

#     result = render(**args)
#     expected = "1st {{ second }} 3rd"
#     assert result == expected

#     args["template"] = "{{first}} {{second}} {{third}}"
#     result = render(**args)
#     expected = "1st {{ second }} 3rd"
#     assert result == expected

#     args["template"] = "{{   first    }} {{    second    }} {{    third   }}"
#     result = render(**args)
#     expected = "1st {{ second }} 3rd"
#     assert result == expected


# https://github.com/noahmorrison/chevron/pull/94
# def test_keep_from_partials():
#     args = {
#         "template": "{{ first }} {{> with_missing_key }} {{ third }}",
#         "data": {
#             "first": "1st",
#             "third": "3rd",
#         },
#         "partials": {
#             "with_missing_key": "{{missing_key}}",
#         },
#     }

#     result = render(**args)
#     expected = "1st  3rd"
#     assert result == expected

#     args["keep"] = True

#     result = render(**args)
#     expected = "1st {{ missing_key }} 3rd"
#     assert result == expected


# Tests below from
# https://github.com/sakhezech/combustache/blob/main/tests/custom/test_bad_template.py
def test_left_delimiter_eof() -> None:
    template = "{{"
    data: dict = {}

    with pytest.raises(MystaceError):
        render_from_template(template, data)
    # assert template == render_from_template(template, data)


def test_no_content_tag() -> None:
    # NOTE output differs from original test case.
    template = "{{}}"
    data: dict = {"": "stuff"}

    assert render_from_template(template, data) == "stuff"


def test_bad_delimiter() -> None:
    template = "{{= a a a =}}"
    data: dict = {}

    # Raises MystaceError because delimiter handling isn't fully implemented
    with pytest.raises(MystaceError):
        render_from_template(template, data)


def test_section_not_closed() -> None:
    template = "{{#section}} hello"
    data: dict = {}

    with pytest.raises(MissingClosingTagError):
        render_from_template(template, data)


def test_stray_closing_tag() -> None:
    template = "{{/closing}} hello"
    data: dict = {}

    with pytest.raises(StrayClosingTagError):
        render_from_template(template, data)


# Tests below from:
# https://github.com/sakhezech/combustache/blob/main/tests/custom/test_opts.py
def test_stringify():
    template = "This statement is {{bool}}."
    data = {"bool": True}
    expected = "This statement is true."

    def lowercase_bool(val):
        if val is None:
            return ""
        if isinstance(val, bool):
            return str(val).lower()
        return str(val)

    out = render_from_template(template, data, stringify=lowercase_bool)
    assert out == expected


def test_html_escape() -> None:
    template = "This object is {{object}}."
    data = {"object": {"string": "value & son"}}
    expected = "This object is {&quot;string&quot;: &quot;value &amp; son&quot;}."

    def custom_html_escape(s: str) -> str:
        s = s.replace("&", "&amp;")
        s = s.replace("'", "&quot;")
        return s

    out = render_from_template(template, data, html_escape_fn=custom_html_escape)
    assert out == expected


# See also:
# https://github.com/noahmorrison/chevron/issues/125
def test_escape():
    template = "I am escaping quotes: {{quotes}}"
    data = {"quotes": "\" \" ' '"}
    expected = r"I am escaping quotes: \" \" \' \'"

    def escape_quotes(string: str) -> str:
        return string.replace("'", r"\'").replace('"', r"\"")

    out = render_from_template(template, data, html_escape_fn=escape_quotes)
    assert out == expected


@pytest.mark.parametrize("tag", ["{{%s}}", "{{{%s}}}", "{{&%s}}"])
@pytest.mark.parametrize(
    "value,expected",
    [
        ([], ""),
        ({}, ""),
        ((), ""),
        (None, ""),
        ("", ""),
        (0, "0"),
        (0.0, "0.0"),
        (False, "False"),
        ([0], "[0]"),
        ([[]], "[[]]"),
        ({1: []}, "{1: []}"),
        ((0,), "(0,)"),
        ("[]", "[]"),
    ],
)
def test_empty_values(tag: str, value: t.Any, expected: str) -> None:
    missing: list[str] = []
    for key, data in [("x", {"x": value}), ("a.x", {"a": {"x": value}}), (".", value)]:
        result = render_from_template(tag % key, data, on_missing_key=missing.append)
        assert result == expected
    assert missing == []


def test_empty_collections_with_custom_stringify() -> None:
    data: dict = {"list": [], "dict": {}, "tuple": ()}
    template = "{{list}}{{dict}}{{tuple}}"
    assert render_from_template(template, data, stringify=repr) == "[]{}()"


def test_empty_collections_in_sections() -> None:
    # Falsy items are still iterated over
    data = {"items": [[], {}, 0, None, 1], "empty": []}
    template = "{{#items}}({{.}}){{/items}}{{#empty}}a{{/empty}}{{^empty}}b{{/empty}}"
    assert render_from_template(template, data) == "()()(0)()(1)b"


@pytest.mark.parametrize(
    "value,expected",
    [
        (True, "<text>"),
        ({"a": 1}, "<text>"),
        ([1, 0, None], "<texttexttext>"),
        ((1, 2), "<texttext>"),
        ([], "<>"),
        (False, "<>"),
        (None, "<>"),
    ],
)
def test_section_with_only_text(value: t.Any, expected: str) -> None:
    assert render_from_template("<{{#x}}text{{/x}}>", {"x": value}) == expected


def test_nested_sections_restore_context() -> None:
    template = (
        "{{#a}}[{{x}}{{#b}}({{x}}{{^c}}-{{/c}}{{#c}}{{x}}{{>p}},{{/c}}{{x}}){{/b}}"
        "{{^b}}none{{/b}}{{x}}]{{/a}}{{x}}"
    )
    data = {
        "x": 0,
        "a": [
            {"x": 1, "b": {"x": 2, "c": [{"x": 3}, {}, {"x": 4}]}},
            {"x": 5, "b": [{"x": 6}, 7]},
            {"b": []},
        ],
    }
    partials = {"p": "{{#x}}<{{.}}>{{/x}}"}
    expected = "[1(23<3>,2<2>,4<4>,2)1][5(6-6)(5-5)5][0none0]0"
    assert render_from_template(template, data, partials) == expected


@pytest.mark.parametrize("value,expected", [(5, "5!"), ("<", "&lt;!"), (True, "True!")])
def test_custom_functions_are_always_called(value: t.Any, expected: str) -> None:
    # The default functions are skipped for some values, but custom ones never are
    result = render_from_template(
        "{{x}}", {"x": value}, html_escape_fn=lambda s: html_escape(s) + "!"
    )
    assert result == expected

    result = render_from_template("{{{x}}}", {"x": value}, stringify=lambda _: "a")
    assert result == "a"


def test_value_without_bool() -> None:
    # For example, NumPy arrays
    class NoBool:
        def __bool__(self) -> bool:
            raise ValueError

        def __str__(self) -> str:
            return "value"

    assert render_from_template("{{x}}", {"x": NoBool()}) == "value"


@pytest.mark.parametrize(
    "template,data,expected",
    [
        ("{{x}}{{{y}}}{{&z}}", {}, ["x", "y", "z"]),
        ("{{#x}}a{{y}}{{/x}}{{^z}}b{{/z}}", {}, ["x", "z"]),
        # Existing keys aren't missing, even if they're falsy
        ("{{a}}{{#a}}{{/a}}{{^a}}{{/a}}{{.}}", {"a": None}, []),
        ("{{a}}{{b}}{{c}}{{d}}", {"a": "", "b": 0, "c": [], "d": False}, []),
        ("{{a.b}}{{l.0}}{{t.0}}", {"a": {"b": None}, "l": [None], "t": (None,)}, []),
        # Dotted keys
        ("{{a.b}}{{a.b.c}}{{x.y}}", {"a": {}}, ["a.b", "a.b.c", "x.y"]),
        ("{{a.b}}{{b.c}}", {"a": None, "b": 1}, ["a.b", "b.c"]),
        ("{{l.1}}{{l.x}}{{t.1}}", {"l": [1], "t": (1,)}, ["l.1", "l.x", "t.1"]),
        # Outer contexts are searched, and each use in a list is reported
        ("{{#l}}{{x}}{{y}}{{/l}}", {"l": [{}, {"y": 1}, 2], "x": None}, ["y", "y"]),
        ("{{#l}}{{.}}{{/l}}", {"l": [None]}, []),
        ("{{>p}}", {}, ["in_partial"]),
    ],
)
def test_on_missing_key(template: str, data: dict, expected: list[str]) -> None:
    partials = {"p": "{{in_partial}}"}
    renderer = MustacheRenderer.from_template(template, partials)

    missing: list[str] = []
    result = renderer.render(data, on_missing_key=missing.append)
    assert missing == expected
    assert result == renderer.render(data)

    missing = []
    result = render_from_template(
        template, data, partials, on_missing_key=missing.append
    )
    assert missing == expected
    assert result == renderer.render(data)


def test_on_missing_key_raises() -> None:
    def raise_error(key: str) -> None:
        raise KeyError(key)

    with pytest.raises(KeyError, match="foo.bar"):
        render_from_template("{{foo.bar}}", {}, on_missing_key=raise_error)


# TODO support replacing missing data with a default value
@pytest.mark.xfail
def test_missing_data():
    template = "Location: {{location}}."
    data = {}
    expected = "Location: UNKNOWN."

    out = render_from_template(template, data, missing_data=lambda: "UNKNOWN")  # ty: ignore[unknown-argument]
    assert out == expected

    def raise_if_missing():
        raise ValueError("MISSING DATA")

    with pytest.raises(ValueError):
        out = render_from_template(template, data, missing_data=raise_if_missing)  # ty: ignore[unknown-argument]

    # None is not missing data
    data = {"location": None}
    expected = "Location: ."
    out = render_from_template(template, data, missing_data=lambda: "UNKNOWN")  # ty: ignore[unknown-argument]
    assert out == expected


@pytest.mark.xfail
def test_missing_partial():
    template = "{{>cool_partial}}"
    data = {"part_of_partial": 321}
    partials = {}
    expected = "(Partial failed to load!)"

    out = render_from_template(
        template,
        data,
        partials,
        missing_data=lambda: "(Partial failed to load!)",  # ty: ignore[unknown-argument]
    )
    assert out == expected


@pytest.mark.xfail
def test_missing_section():
    template = "List of your repos:{{#repos}}\n[{{name}}](url) - {{desc}}{{/repos}}"
    data = {"repos": []}
    expected = "List of your repos:"
    out = render_from_template(
        template,
        data,
        missing_data=lambda: " you have no repos :(",  # ty: ignore[unknown-argument]
    )
    assert out == expected
    data = {"repos": None}

    out = render_from_template(
        template,
        data,
        missing_data=lambda: " you have no repos :(",  # ty: ignore[unknown-argument]
    )
    assert out == expected

    data = {}
    expected = "List of your repos: you have no repos :("
    out = render_from_template(
        template,
        data,
        missing_data=lambda: " you have no repos :(",  # ty: ignore[unknown-argument]
    )
    assert out == expected
