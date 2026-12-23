import copy
import cProfile
import math
import os
import random
import string
import subprocess
import sys
import typing as t
import warnings

import chevron
import pytest
from faker import Faker
from typing_extensions import assert_never

import mystace

RenderFunctionT = t.Literal[
    "mystace",
    "chevron",
    "combustache",
    "moosetash",
    "pystache",
    "mstache",
    "mystace-full",
]
TestCaseT = tuple[str, dict[str, t.Any]]
TestCaseGeneratorT = t.Callable[[int], TestCaseT]


# TODO run these generated cases through a test fixture.
def generate_test_case_long(n: int) -> TestCaseT:
    names = {f"thing{i}": i for i in range(n)}
    template = "".join(r"{{" + name + "}}" for name in names)

    return template, names


def generate_test_case_simple_variables(n: int) -> TestCaseT:
    """Simple test case with just variable substitutions."""
    template = " ".join(f"{{{{var{i}}}}}" for i in range(n))
    data = {f"var{i}": f"value{i}" for i in range(n)}
    return template, data


def generate_test_case_simple_sections(n: int) -> TestCaseT:
    """Simple test case with basic sections."""
    template = ""
    data = {}
    for i in range(n):
        section_name = f"section{i}"
        template += f"{{{{#{section_name}}}}}content{{{{/{section_name}}}}}"
        data[section_name] = True
    return template, data


def generate_test_case_nested(n: int) -> TestCaseT:
    fake = Faker()

    def _runner(n: int) -> TestCaseT:
        if n <= 1:
            curr_name = fake.unique.word()
            curr_data = fake.unique.word()
            return "{{" + curr_name + "}}", {curr_name: curr_data}

        old_template, old_data = _runner(n // 2)

        curr_name = fake.unique.word()
        data_dict: dict = {
            curr_name: [copy.deepcopy(old_data), copy.deepcopy(old_data)]
        }
        template: str = (
            "{{#" + curr_name + "}}" + old_template + "{{/" + curr_name + "}}"
        )
        return template, data_dict

    return _runner(n)


def generate_test_case_html_page(n: int) -> TestCaseT:
    """A page with a table of n rows, surrounded by multiple lines of static HTML."""
    static_html = "<div class='box'>\n  <p>Some static content</p>\n</div>\n" * n
    template = (
        static_html
        + """<h1>{{title}}</h1>
<table>
{{#rows}}
  <tr>
    <td>{{id}}</td>
    <td>{{user.name}}</td>
    <td>{{{link}}}</td>
    {{#active}}
    <td>Active</td>
    {{/active}}
    {{^active}}
    <td>Inactive</td>
    {{/active}}
  </tr>
{{/rows}}
</table>
"""
        + static_html
    )
    rows = [
        {
            "id": i,
            "user": {"name": f"Tom & Jerry {i}" if i % 5 == 0 else f"User {i}"},
            "link": f"<a href='/{i}'>{i}</a>",
            "active": i % 2 == 0,
        }
        for i in range(n)
    ]
    return template, {"title": "Users", "rows": rows}


def generate_test_case_random(seed: int) -> TestCaseGeneratorT:
    assert seed, "A falsey seed leads to nondeterminism"

    # TODO Add two more parameters to generate_test_case_random:
    # 1) A knob to control template nestedness
    # 2) A knob to control names nestedness

    def _generate(n: int) -> TestCaseT:
        # Use our own seeded Random object instead of the module's default
        # Random object
        my_random = random.Random(seed)

        names: dict = {}

        def flatten_keys_from_scopes(scopes):
            def flatten_keys(scope):
                if scope is None:
                    return []

                ret = []
                for k, v in scope.items():
                    flat = flatten_keys(v)
                    if flat == []:
                        flat = [(k, v)]
                    else:
                        flat = [(f"{k}.{x}", v) for (x, v) in flat]
                    ret.extend(flat)
                return ret

            ret = []
            for scope in scopes:
                ret.extend(flatten_keys(scope))
            return ret

        def randomly_insert_name_into_scope(name, scope, is_section):
            key = []
            while True:
                child = my_random.choice(list(scope.keys()) + [None])
                if child is None or scope[child] is None:
                    break
                else:
                    key.append(child)
                    scope = scope[child]
            val = {} if is_section else None
            scope[name] = val
            key.append(name)
            return ".".join(key), val

        def gen_template(n, scopes):
            if n > 0:
                num_sections = my_random.randint(
                    math.floor(n ** (1 / 3)), math.ceil(n ** (2 / 3))
                )
                num_template_items = my_random.randint(
                    math.floor(n ** (1 / 3)), math.ceil(n ** (2 / 3))
                )

                section_sizes = [0] * num_sections
                for _ in range(n - num_template_items):
                    section_sizes[my_random.randint(0, num_sections - 1)] += 1

                while num_sections or num_template_items:
                    if (
                        my_random.randint(0, num_sections + num_template_items - 1)
                        < num_sections
                    ):
                        section_n = section_sizes.pop()
                        num_sections -= 1
                        yield from gen_section(section_n, scopes)
                    else:
                        num_template_items -= 1
                        yield from gen_template_item(scopes)

        def gen_template_item(scopes):
            yield from my_random.choice(
                [
                    # gen_partial,
                    gen_comment,
                    gen_unescaped_variable_amp,
                    gen_unescaped_variable,
                    gen_variable,
                    gen_verbatim,
                ]
            )(scopes)

        def gen_section(n, scopes):
            key, val = variable_name(scopes, True)
            scopes.append(val)

            # open section
            yield whitespace()
            yield "{{"
            yield my_random.choice(["#", "^"])
            yield whitespace()
            yield key
            yield whitespace()
            yield "}}"
            yield whitespace()

            yield from gen_template(n - 1, scopes)

            # close section
            yield whitespace()
            yield "{{/"
            yield whitespace()
            yield key
            yield whitespace()
            yield "}}"
            yield whitespace()

        def gen_comment(scopes):
            yield whitespace()
            yield "{{!"
            yield whitespace()
            yield verbatim()
            yield whitespace()
            yield "}}"
            yield whitespace()

        def gen_unescaped_variable(scopes):
            yield whitespace()
            yield "{{{"
            yield whitespace()
            yield variable_name(scopes, False)[0]
            yield whitespace()
            yield "}}}"
            yield whitespace()

        def gen_unescaped_variable_amp(scopes):
            yield whitespace()
            yield "{{&"
            yield whitespace()
            yield variable_name(scopes, False)[0]
            yield whitespace()
            yield "}}"
            yield whitespace()

        def gen_variable(scopes):
            yield whitespace()
            yield "{{"
            yield whitespace()
            yield variable_name(scopes, False)[0]
            yield whitespace()
            yield "}}"
            yield whitespace()

        def variable_name(scopes, is_section):
            use_existing_key = my_random.random() < 0.5
            if use_existing_key:
                candidates = [
                    (k, v)
                    for (k, v) in flatten_keys_from_scopes(scopes)
                    if (v is not None) == is_section
                ]

                if len(candidates):
                    key, val = my_random.choice(candidates)
                    return key, val

            alphabet = string.ascii_letters
            name = "".join(
                my_random.choice(alphabet) for _ in range(my_random.randint(5, 15))
            )
            scope = my_random.choice(scopes)

            key, val = randomly_insert_name_into_scope(name, scope, is_section)
            return key, val

        def whitespace():
            # I planned to use more whitespace characters, but that seems to
            # causes isues.
            alphabet = " "
            return "".join(
                my_random.choice(alphabet) for _ in range(my_random.randint(0, 3))
            )

        def verbatim():
            alphabet = string.ascii_letters + string.digits + " "
            return "".join(
                my_random.choice(alphabet) for _ in range(my_random.randint(10, 100))
            )

        def gen_verbatim(scopes):
            yield verbatim()

        def fill_in_lists_in_names(d):
            if isinstance(d, dict):
                for k in d:
                    if d[k] is not None:
                        fill_in_lists_in_names(d[k])
                        if my_random.random() < 0.75:
                            d[k] = [
                                copy.deepcopy(d[k])
                                for i in range(my_random.randint(1, 4))
                            ]
            else:
                raise TypeError

        def fill_in_values_for_leafs(d):
            if isinstance(d, dict):
                for k in d:
                    if d[k] is None:
                        d[k] = verbatim()
                    else:
                        fill_in_values_for_leafs(d[k])
            elif isinstance(d, list):
                for i in range(len(d)):
                    if d[i] is None:
                        d[i] = verbatim()
                    else:
                        fill_in_values_for_leafs(d[i])
            else:
                raise TypeError

        # Generate the template
        template = "".join(gen_template(n, [names]))

        # Elaborate the names to sometimes include lists
        fill_in_lists_in_names(names)

        # Generate the leaf values for the keys in names
        fill_in_values_for_leafs(names)

        return template, names

    _generate.__name__ = f"generate_test_case_random_with_seed_{seed}"

    return _generate


def _run_benchmark(
    render_function_name: RenderFunctionT,
    test_case_generator: TestCaseGeneratorT,
    n: int,
    benchmark: t.Any,
    request: t.Any,
) -> None:
    """Shared benchmark implementation for all test cases."""
    template, names = test_case_generator(n)

    if render_function_name == "mystace":
        # NOTE Benchmarking with this isn't totally cheating since some of these libraries
        # to caching, meaning that the benchmark object is timing the cached version on
        # everything past the first run.
        renderer = mystace.MustacheRenderer.from_template(template)

        def render_function(_, obj):
            return renderer.render(obj)
    elif render_function_name == "mystace-full":
        # Parse the template every time. render_from_template would use its cache.
        def render_function(template, obj):
            return mystace.MustacheRenderer.from_template(template).render(obj)
    elif render_function_name == "chevron":
        render_function = chevron.render
    elif render_function_name == "combustache":
        import combustache

        render_function = combustache.render
    elif render_function_name == "moosetash":
        import moosetash

        # Use the fast mode for this
        render_function = moosetash.render
    elif render_function_name == "pystache":
        import pystache

        render_function = pystache.render
    elif render_function_name == "mstache":
        import mstache

        # mstache.render() uses a default LRU cache for tokenization
        # so repeated calls benefit from caching automatically
        render_function = mstache.render
    else:
        assert_never(render_function_name)

    try:
        benchmark(render_function, template, names)
    # Some of the other libraries can't render every template
    except Exception:  # noqa: BLE001
        warnings.warn(
            f"{request.node.name} benchmark raised an exception!!", stacklevel=2
        )
        return

    # Profile separately from the benchmark, since pytest-benchmark can't pause cProfile
    # on Python 3.12+ and the overhead would dominate the measurements.
    if os.environ.get("MYSTACE_PROFILE"):
        os.makedirs("cprofile_stats", exist_ok=True)
        stats_path = f"cprofile_stats/{request.node.name}.cprofile"

        with cProfile.Profile() as profile:
            for _ in range(10):
                render_function(template, names)
        profile.dump_stats(stats_path)

        with open(f"cprofile_stats/{request.node.name}.svg", "w") as svg_file:
            subprocess.run(
                [sys.executable, "-m", "flameprof", stats_path],
                stdout=svg_file,
                check=True,
            )


@pytest.mark.parametrize(
    "test_case_generator",
    [
        generate_test_case_nested,
        generate_test_case_long,
        generate_test_case_random(1),
        generate_test_case_simple_variables,
        generate_test_case_simple_sections,
        generate_test_case_html_page,
    ],
)
@pytest.mark.parametrize("render_function_name", t.get_args(RenderFunctionT))
def test_large(
    render_function_name: RenderFunctionT,
    test_case_generator: TestCaseGeneratorT,
    benchmark: t.Any,
    request: t.Any,
) -> None:
    """Benchmark large templates across different test case generators."""
    n = 1_000

    # Set benchmark group based on test case generator name
    benchmark.group = test_case_generator.__name__.replace(  # ty: ignore[missing-attribute]
        "generate_test_case_", ""
    )

    _run_benchmark(render_function_name, test_case_generator, n, benchmark, request)
