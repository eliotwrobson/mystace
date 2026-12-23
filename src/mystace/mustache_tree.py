from __future__ import annotations

import enum
import typing as t
from collections import deque
from functools import lru_cache

from .exceptions import (
    MissingClosingTagError,
    MystaceError,
    NodeHasNoChildren,
    StrayClosingTagError,
)
from .tokenize import TokenTuple, TokenType, describe_location, mustache_tokenizer
from .util import html_escape

if t.TYPE_CHECKING:
    import typing_extensions as te

ContextObjT = t.Any

# Tokens that can appear standalone on a line (for whitespace removal)
_STANDALONE_TOKENS = (
    TokenType.COMMENT,
    TokenType.END_SECTION,
    TokenType.INVERTED_SECTION,
    TokenType.SECTION,
    TokenType.PARTIAL,
    TokenType.DELIMITER,
)


class TagType(enum.Enum):
    """
    Types of tags that can appear in a tree,
    different from the kinds that can appear in general.
    """

    ROOT = -1
    LITERAL = 0
    SECTION = 2
    INVERTED_SECTION = 3
    PARTIAL = 5
    VARIABLE = 6
    VARIABLE_RAW = 7


class MustacheTreeNode:
    __slots__ = ("tag_type", "data", "children", "indentation", "source")

    tag_type: TagType
    data: str
    children: t.Optional[t.List[MustacheTreeNode]]
    # The whitespace before a standalone partial. Empty for anything else.
    indentation: str
    # The template this tree was parsed from. Only set on root nodes.
    source: t.Optional[str]

    def __init__(
        self,
        tag_type: TagType,
        data: str,
        indentation: str = "",
        source: t.Optional[str] = None,
    ) -> None:
        self.tag_type = tag_type
        self.data = data
        self.indentation = indentation
        self.source = source

        # ROOT = -1
        # LITERAL = 0
        # SECTION = 2
        # INVERTED_SECTION = 3
        # PARTIAL = 5
        # VARIABLE = 6
        # VARIABLE_RAW = 7

        if tag_type in (
            TagType.ROOT,
            TagType.SECTION,
            TagType.INVERTED_SECTION,
        ):
            self.children = []
        else:
            self.children = None

    def recursive_display(self) -> str:
        res_str = self.__repr__() + "\n"

        if self.children is not None:
            for child in self.children:
                res_str += "    " + child.recursive_display() + "\n"

        return res_str

    def add_child(self, node: MustacheTreeNode) -> None:
        if self.children is None:
            raise NodeHasNoChildren(
                f"Mustache tree node of type {self.tag_type} has no children."
            )

        self.children.append(node)

    def __repr__(self) -> str:
        if self.data:
            return f"<{self.__class__.__name__}: {self.tag_type}, {self.data!r}>"
        return f"<{self.__class__.__name__}: {self.tag_type}>"


# Rendering doesn't walk the tree directly. Each tree is first flattened into a program:
# a list of (op, key, rest, arg) tuples with adjacent literals merged and keys pre-split.
# For the key "a.b.c", key is "a" and rest is ("b", "c"), or None for undotted keys.
#
# arg is the text for literals, the program for the section body for sections, and the
# indentation for partials.
_OP_LITERAL = 0
_OP_VARIABLE = 1
_OP_VARIABLE_RAW = 2
_OP_SECTION = 3
_OP_INVERTED_SECTION = 4
_OP_PARTIAL = 5

_TAG_TYPE_TO_OP = {
    TagType.SECTION: _OP_SECTION,
    TagType.INVERTED_SECTION: _OP_INVERTED_SECTION,
    TagType.VARIABLE: _OP_VARIABLE,
    TagType.VARIABLE_RAW: _OP_VARIABLE_RAW,
}

# Key for the implicit iterator ("."). Never equal to a key in user data.
_CURRENT_CONTEXT: t.Any = object()

ProgramT = t.List[t.Tuple[int, t.Any, t.Optional[t.Tuple[str, ...]], t.Any]]
# The enclosing contexts, as a linked list of (context, parent) pairs.
ParentT = t.Optional[t.Tuple[ContextObjT, t.Any]]

_PartialT = t.TypeVar("_PartialT")

# Indented variants of partials are kept up to this indentation. A recursive partial can
# be indented arbitrarily far depending on the data, so this needs a bound.
_MAX_CACHED_INDENT = 64


def _compile_tree(root: MustacheTreeNode) -> ProgramT:
    """Flatten a tree into a program. Iterative, so nesting depth isn't limited."""
    assert root.children is not None
    program: ProgramT = []
    work_stack = [(program, iter(root.children))]

    while work_stack:
        ops, nodes = work_stack[-1]
        literals: t.List[str] = []

        for node in nodes:
            tag_type = node.tag_type
            if tag_type is TagType.LITERAL:
                literals.append(node.data)
                continue

            if literals:
                ops.append((_OP_LITERAL, None, None, "".join(literals)))
                literals = []

            if tag_type is TagType.PARTIAL:
                ops.append((_OP_PARTIAL, node.data, None, node.indentation))
                continue

            key: t.Any = node.data
            rest: t.Optional[t.Tuple[str, ...]] = None
            if key == ".":
                key = _CURRENT_CONTEXT
            elif "." in key:
                key, *rest_list = key.split(".")
                rest = tuple(rest_list)

            if node.children is None:
                ops.append((_TAG_TYPE_TO_OP[tag_type], key, rest, None))
            else:
                body: ProgramT = []
                ops.append((_TAG_TYPE_TO_OP[tag_type], key, rest, body))
                work_stack.append((body, iter(node.children)))
                break
        else:
            if literals:
                ops.append((_OP_LITERAL, None, None, "".join(literals)))
            work_stack.pop()

    return program


class _Template:
    """A compiled template, along with its indented variants for use as a partial."""

    __slots__ = ("program", "source", "indented_programs")

    def __init__(self, tree: MustacheTreeNode) -> None:
        self.program = _compile_tree(tree)
        self.source = tree.source
        self.indented_programs: t.Dict[str, ProgramT] = {}

    def get_program(self, indentation: str) -> ProgramT:
        """
        Get the program with each line of the template indented.

        The spec defines this as indenting the source of the partial before rendering,
        so do exactly that. Newlines in the data must not be indented.
        """
        if not indentation or not self.source:
            return self.program

        program = self.indented_programs.get(indentation)
        if program is None:
            source = indentation + self.source.replace("\n", "\n" + indentation)
            if self.source.endswith("\n"):
                source = source[: -len(indentation)]

            program = _compile_tree(create_mustache_tree(source))
            if len(indentation) <= _MAX_CACHED_INDENT:
                self.indented_programs[indentation] = program

        return program


@lru_cache(maxsize=256)
def _get_cached_template(source: str) -> _Template:
    return _Template(create_mustache_tree(source))


def _compile_partials(
    partials: t.Dict[str, str], compile_fn: t.Callable[[str], _PartialT]
) -> t.Dict[str, _PartialT]:
    """Compile each partial, adding the name of the partial to any errors."""
    res: t.Dict[str, _PartialT] = {}
    for name, source in partials.items():
        try:
            res[name] = compile_fn(source)
        except MystaceError as exc:
            exc.args = (f'In partial "{name}": {exc}',)
            raise
    return res


def _lookup_in_parents(key: t.Any, context: ContextObjT, parent: ParentT) -> t.Any:
    """Look up the first part of a key that wasn't found in the current context."""
    if key is _CURRENT_CONTEXT:
        return context

    while parent is not None:
        context, parent = parent
        if isinstance(context, dict) and key in context:
            return context[key]

    return None


def _lookup_rest(value: t.Any, rest: t.Tuple[str, ...]) -> t.Any:
    """Resolve the remaining parts of a dotted key."""
    # TODO I think this is where changes need to be made if we want to
    # support lambdas.
    for key in rest:
        if isinstance(value, list) or type(value) is tuple:
            try:
                value = value[int(key)]
            except Exception:
                return None
        elif isinstance(value, dict) and key in value:
            value = value[key]
        else:
            return None

    return value


def _is_missing(
    key: t.Any,
    rest: t.Optional[t.Tuple[str, ...]],
    context: ContextObjT,
    parent: ParentT,
) -> bool:
    """
    Check if a key that was looked up as None doesn't exist, as opposed to it existing
    with a value of None. Only used for on_missing_key, to keep regular lookups fast.
    """
    if key is _CURRENT_CONTEXT:
        return False

    while not (isinstance(context, dict) and key in context):
        if parent is None:
            return True
        context, parent = parent

    if rest is None:
        return False

    *path, last_key = rest
    value = _lookup_rest(context[key], tuple(path))
    if isinstance(value, list) or type(value) is tuple:
        try:
            value[int(last_key)]
        except Exception:
            return True
        return False

    return not (isinstance(value, dict) and last_key in value)


def _render(
    program: ProgramT,
    get_partial: t.Callable[[str], t.Optional[_Template]],
    context: ContextObjT,
    stringify: t.Callable[[t.Any], str],
    html_escape_fn: t.Callable[[str], str],
    on_missing_key: t.Optional[t.Callable[[str], object]],
) -> str:
    # This uses an explicit stack instead of recursion because recursive partials can
    # nest as deeply as the data does, which could exceed the recursion limit.
    res_list: t.List[str] = []
    res_list_append = res_list.append  # Cache method lookup
    parent: ParentT = None
    ops = iter(program)
    # Types that render as nothing when empty. A custom stringify function gets to decide
    # how to render them instead.
    skip_empty_types = (list, dict, tuple) if stringify is str else ()

    # What to go back to after the current program: the remaining ops, their context,
    # and for lists, the section body and the items that still need to be rendered.
    stack: t.List[t.Tuple[t.Any, ContextObjT, ParentT, t.Any, t.Any]] = []

    while True:
        for op, key, rest, arg in ops:
            if op == _OP_LITERAL:
                res_list_append(arg)
                continue

            if op == _OP_PARTIAL:
                partial = get_partial(key)
                if partial is None:
                    continue
                stack.append((ops, context, parent, None, None))
                ops = iter(partial.get_program(arg))
                break

            # Usually the key is in the innermost context, so avoid a function call
            if isinstance(context, dict) and key in context:
                value = context[key]
            else:
                value = _lookup_in_parents(key, context, parent)
            if rest is not None and value is not None:
                value = _lookup_rest(value, rest)

            if (
                value is None
                and on_missing_key is not None
                and _is_missing(key, rest, context, parent)
            ):
                on_missing_key(key if rest is None else ".".join((key, *rest)))

            if op <= _OP_VARIABLE_RAW:
                if value is not None:
                    # Most values are strings, so rule those out first. The type has to be
                    # checked before the value, since not every object works as a bool.
                    if (
                        type(value) is not str
                        and isinstance(value, skip_empty_types)
                        and not value
                    ):
                        continue

                    str_content = stringify(value)
                    if str_content:
                        if op == _OP_VARIABLE:
                            str_content = html_escape_fn(str_content)
                        res_list_append(str_content)

            elif op == _OP_SECTION:
                if value:
                    # Named tuples are more like objects, so don't iterate over them
                    if isinstance(value, list) or type(value) is tuple:
                        items = iter(value)
                        stack.append((ops, context, parent, arg, items))
                        parent = (context, parent)
                        context = next(items)
                    else:
                        stack.append((ops, context, parent, None, None))
                        parent = (context, parent)
                        context = value
                    ops = iter(arg)
                    break

            # Inverted sections don't add to the context, since by definition
            # there is nothing to add.
            elif not value:
                stack.append((ops, context, parent, None, None))
                ops = iter(arg)
                break
        else:
            # Finished the current program
            if not stack:
                return "".join(res_list)

            _, _, _, body, items = stack[-1]
            if items is not None:
                for context in items:
                    ops = iter(body)
                    break
                else:
                    ops, context, parent, _, _ = stack.pop()
            else:
                ops, context, parent, _, _ = stack.pop()


class MustacheRenderer:
    mustache_tree: MustacheTreeNode
    partials_dict: t.Dict[str, MustacheTreeNode]
    __slots__ = ("mustache_tree", "partials_dict", "_template", "_partial_templates")

    def __init__(
        self,
        mustache_tree: MustacheTreeNode,
        partials_dict: t.Optional[t.Dict[str, MustacheTreeNode]] = None,
    ) -> None:
        assert mustache_tree.tag_type is TagType.ROOT
        self.mustache_tree = mustache_tree

        if partials_dict is not None:
            for partial_tree in partials_dict.values():
                assert partial_tree.tag_type is TagType.ROOT

            self.partials_dict = partials_dict
        else:
            self.partials_dict = {}

        self._template = _Template(mustache_tree)
        # Compiled on first use, along with the tree each one was compiled from
        self._partial_templates: t.Dict[str, t.Tuple[MustacheTreeNode, _Template]] = {}

    def _get_partial(self, name: str) -> t.Optional[_Template]:
        tree = self.partials_dict.get(name)
        if tree is None:
            return None

        cached = self._partial_templates.get(name)
        if cached is not None and cached[0] is tree:
            return cached[1]

        template = _Template(tree)
        self._partial_templates[name] = (tree, template)
        return template

    def render(
        self,
        data: ContextObjT,
        stringify: t.Callable[[t.Any], str] = str,
        html_escape_fn: t.Callable[[str], str] = html_escape,
        *,
        on_missing_key: t.Optional[t.Callable[[str], object]] = None,
    ) -> str:
        """
        Render the template.

        If given, on_missing_key is called with the name of the key each time a variable
        or section uses a key that isn't in the data. Its return value is ignored.
        """
        return _render(
            self._template.program,
            self._get_partial,
            data,
            stringify,
            html_escape_fn,
            on_missing_key,
        )

    @classmethod
    def from_template(
        cls: t.Type[te.Self],
        template_str: str,
        partials: t.Optional[t.Dict[str, str]] = None,
    ) -> te.Self:
        partials_tree_dict = None

        if partials is not None:
            partials_tree_dict = _compile_partials(partials, create_mustache_tree)

        template_tree = create_mustache_tree(template_str)

        return cls(template_tree, partials_tree_dict)


def handle_final_line_clear(
    token_list: t.List, target_tokens: t.Tuple[TokenType, ...]
) -> None:
    if len(token_list) >= 2 and token_list[-1][0] in target_tokens:
        prev_type, prev_data, _ = token_list[-2]

        # Prev token is a whitespace literal we can possibly delete
        if (
            prev_type is TokenType.LITERAL
            and prev_data.isspace()
            and not prev_data.endswith("\n")
        ):
            # Delete if the previous token is a literal newline (if it exists)
            if len(token_list) == 2:
                token_list.pop(-2)
                return

            skip_prev_type, skip_prev_data, _ = token_list[-3]

            if skip_prev_type is TokenType.LITERAL and skip_prev_data.endswith("\n"):
                token_list.pop(-2)


def process_raw_token_list(
    raw_token_list: t.List[TokenTuple],
) -> t.List[TokenTuple]:
    """Remove the whitespace around tags that are alone on their line."""
    indices_to_delete: t.Set[int] = set()
    prev_type: t.Optional[TokenType] = None

    for i, (token_type, token_data, _) in enumerate(raw_token_list):
        # Look for a whitespace literal going onto the next line, where the previous
        # token is a tag that can be standalone.
        if (
            token_type is TokenType.LITERAL
            and prev_type in _STANDALONE_TOKENS
            and token_data.isspace()
            and token_data.endswith("\n")
        ):
            if i == 1:
                # The tag is at the start of the template
                indices_to_delete.add(i)
            else:
                before_type, before_data, _ = raw_token_list[i - 2]

                if before_type is TokenType.LITERAL:
                    if before_data.endswith("\n"):
                        # The tag is at the start of the line
                        indices_to_delete.add(i)
                    elif before_data.isspace() and (
                        i == 2
                        or (
                            raw_token_list[i - 3][0] is TokenType.LITERAL
                            and raw_token_list[i - 3][1].endswith("\n")
                        )
                    ):
                        # The tag is indented, so remove the indentation too
                        indices_to_delete.add(i)
                        indices_to_delete.add(i - 2)

        prev_type = token_type

    # Don't require a trailing newline to remove leading whitespace. This needs to see
    # the whitespace that is about to be deleted. It can only remove the second to last
    # token, and the last one is a tag, so the indices to delete stay valid.
    res_token_list = list(raw_token_list)
    handle_final_line_clear(res_token_list, _STANDALONE_TOKENS)

    if indices_to_delete:
        res_token_list = [
            token
            for i, token in enumerate(res_token_list)
            if i not in indices_to_delete
        ]

    return res_token_list


def _section_error(text: str) -> MystaceError:
    """
    Create the error for a template with mismatched section tags.

    Tokens don't include their location, so find the mismatch again while keeping track
    of it. This way, valid templates don't pay for it.
    """
    tag_locs: t.List[int] = []
    tokens = mustache_tokenizer(text, tag_locs=tag_locs)
    tags = [token for token in tokens if token.type is not TokenType.LITERAL]
    open_sections: t.List[t.Tuple[str, str]] = []

    for (token_type, name, _), loc in zip(tags, tag_locs):
        if token_type in (TokenType.SECTION, TokenType.INVERTED_SECTION):
            open_sections.append((name, describe_location(text, loc)))
        elif token_type is TokenType.END_SECTION:
            location = describe_location(text, loc)
            if not open_sections:
                return StrayClosingTagError(
                    f'Opening tag for "{name}" not found ({location})'
                )
            open_name, open_location = open_sections.pop()
            if open_name != name:
                return StrayClosingTagError(
                    f'Closing tag "{name}" ({location}) does not match '
                    f'section "{open_name}" ({open_location})'
                )

    name, location = open_sections[-1]
    return MissingClosingTagError(f'Missing closing tag for "{name}" ({location})')


def create_mustache_tree(thing: str) -> MustacheTreeNode:
    root = MustacheTreeNode(TagType.ROOT, "", source=thing)
    work_stack: t.Deque[MustacheTreeNode] = deque([root])
    work_stack_append = work_stack.append  # Cache method lookup
    work_stack_pop = work_stack.pop  # Cache method lookup

    raw_token_list = mustache_tokenizer(thing)
    token_list = process_raw_token_list(raw_token_list)
    raw_index = 0

    for token_type, token_data, token_offset in token_list:
        if token_type is TokenType.LITERAL:
            work_stack[-1].add_child(MustacheTreeNode(TagType.LITERAL, token_data))

        elif (
            token_type is TokenType.SECTION or token_type is TokenType.INVERTED_SECTION
        ):
            tag_type = (
                TagType.SECTION
                if token_type is TokenType.SECTION
                else TagType.INVERTED_SECTION
            )
            section_node = MustacheTreeNode(tag_type, token_data)
            work_stack[-1].add_child(section_node)
            work_stack_append(section_node)

        elif token_type is TokenType.END_SECTION:
            if len(work_stack) == 1 or work_stack[-1].data != token_data:
                raise _section_error(thing)
            work_stack_pop()

        elif token_type is TokenType.VARIABLE or token_type is TokenType.RAW_VARIABLE:
            tag_type = (
                TagType.VARIABLE
                if token_type is TokenType.VARIABLE
                else TagType.VARIABLE_RAW
            )
            work_stack[-1].add_child(MustacheTreeNode(tag_type, token_data))

        elif token_type is TokenType.COMMENT or token_type is TokenType.DELIMITER:
            # Comments and delimiters don't add nodes to the tree
            pass

        elif token_type is TokenType.PARTIAL:
            # Only standalone partials are indented, which are the ones with no other
            # text before them on the line.
            indentation = ""
            if token_offset:
                # The whitespace may already be removed, so look at the raw tokens. The
                # index has to advance past every such partial to find the right one.
                token = TokenTuple(token_type, token_data, token_offset)
                raw_index = raw_token_list.index(token, raw_index) + 1

                siblings = work_stack[-1].children
                if (
                    not siblings
                    or siblings[-1].tag_type is not TagType.LITERAL
                    or siblings[-1].data.endswith("\n")
                ):
                    indentation = raw_token_list[raw_index - 2].data

            work_stack[-1].add_child(
                MustacheTreeNode(TagType.PARTIAL, token_data, indentation)
            )
        else:
            raise MystaceError(f"Unexpected token type: {token_type}")

    if work_stack[-1].tag_type is not TagType.ROOT:
        raise _section_error(thing)

    return root


def render_from_template(
    template: str,
    data: ContextObjT = None,
    partials: t.Optional[t.Dict[str, str]] = None,
    stringify: t.Callable[[t.Any], str] = str,
    html_escape_fn: t.Callable[[str], str] = html_escape,
    *,
    on_missing_key: t.Optional[t.Callable[[str], object]] = None,
) -> str:
    """
    Render a template, using a cache of recently used templates.

    If given, on_missing_key is called with the name of the key each time a variable
    or section uses a key that isn't in the data. Its return value is ignored.
    """
    # The compiled templates never leave this function, so sharing them is safe.
    partial_templates: t.Dict[str, _Template] = {}
    if partials is not None:
        partial_templates = _compile_partials(partials, _get_cached_template)

    return _render(
        _get_cached_template(template).program,
        partial_templates.get,
        data,
        stringify,
        html_escape_fn,
        on_missing_key,
    )
