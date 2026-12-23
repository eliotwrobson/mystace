import typing as t
from enum import Enum

from . import exceptions as ex


class TokenType(Enum):
    COMMENT = 0
    RAW_VARIABLE = 1
    SECTION = 2
    INVERTED_SECTION = 3
    END_SECTION = 4
    DELIMITER = 5
    PARTIAL = 6
    VARIABLE = 8
    LITERAL = 9

    def __lt__(self, other: t.Any) -> bool:
        """
        From: https://stackoverflow.com/a/39269589
        """
        if self.__class__ is other.__class__:
            return self.value < other.value
        return NotImplemented


class TokenTuple(t.NamedTuple):
    type: TokenType
    data: str
    offset: int  # used by partials to compute indentation.


# Tag types by the character following the opening delimiter. Anything else is a variable.
_TAG_TYPES = {
    "!": TokenType.COMMENT,
    "#": TokenType.SECTION,
    "^": TokenType.INVERTED_SECTION,
    "/": TokenType.END_SECTION,
    ">": TokenType.PARTIAL,
    "=": TokenType.DELIMITER,
    "{": TokenType.RAW_VARIABLE,
    "&": TokenType.RAW_VARIABLE,
}


def describe_location(text: str, loc: int) -> str:
    """Describe a location in a template, for use in error messages."""
    line = text.count("\n", 0, loc) + 1
    column = loc - text.rfind(
        "\n", 0, loc
    )  # Works on the first line, since rfind is -1
    return f"line {line}, column {column}"


def _tag_not_closed_error(text: str, loc: int) -> ex.MystaceError:
    snippet = text[loc : loc + 40].split("\n", 1)[0]
    return ex.MystaceError(
        f'Tag not closed: "{snippet}" ({describe_location(text, loc)})'
    )


def mustache_tokenizer(
    text: str,
    tags: t.Tuple[str, str] = (R"{{", R"}}"),
    tag_locs: t.Optional[t.List[int]] = None,
) -> t.List[TokenTuple]:
    """
    Split a template into tokens.

    The text between two tags becomes at most three literals: the rest of the line the
    first tag is on, any complete lines, and the start of the line the second tag is on.
    Only the outer two matter for detecting standalone tags, so there is no need to
    create a token for each line.

    If tag_locs is given, the location of each tag in the text is appended to it.
    """
    res_list: t.List[TokenTuple] = []
    res_list_append = res_list.append  # Cache method lookup
    start_tag, end_tag = tags
    start_tag_len = len(start_tag)  # Cache length
    text_len = len(text)  # Cache length
    cursor_loc = 0
    newline_offset = 0
    seen_tag_in_current_line = False

    while cursor_loc < text_len:
        next_tag_loc = text.find(start_tag, cursor_loc)

        if next_tag_loc != cursor_loc:
            literal_end = text_len if next_tag_loc == -1 else next_tag_loc
            last_line_start = text.rfind("\n", cursor_loc, literal_end) + 1

            if last_line_start:
                # Finish the line that the previous tag is on
                if cursor_loc:
                    first_line_end = text.find("\n", cursor_loc) + 1
                    res_list_append(
                        TokenTuple(
                            TokenType.LITERAL,
                            text[cursor_loc:first_line_end],
                            newline_offset,
                        )
                    )
                    cursor_loc = first_line_end

                newline_offset = 0
                seen_tag_in_current_line = False

                if cursor_loc < last_line_start:
                    res_list_append(
                        TokenTuple(
                            TokenType.LITERAL, text[cursor_loc:last_line_start], 0
                        )
                    )
                    cursor_loc = last_line_start

            if cursor_loc < literal_end:
                res_list_append(
                    TokenTuple(
                        TokenType.LITERAL, text[cursor_loc:literal_end], newline_offset
                    )
                )
                newline_offset += literal_end - cursor_loc

            if next_tag_loc == -1:
                break
            cursor_loc = next_tag_loc

        content_start = cursor_loc + start_tag_len
        if content_start >= text_len:
            raise _tag_not_closed_error(text, cursor_loc)

        char = text[content_start]
        token_type = _TAG_TYPES.get(char, TokenType.VARIABLE)
        end_tag_to_search = end_tag

        if token_type is not TokenType.VARIABLE:
            content_start += 1
            if char == "{":
                end_tag_to_search = "}" + end_tag
            elif char == "=":
                end_tag_to_search = "=" + end_tag

        end_loc = text.find(end_tag_to_search, content_start)
        if end_loc == -1:
            raise _tag_not_closed_error(text, cursor_loc)

        if tag_locs is not None:
            tag_locs.append(cursor_loc)

        token_content = text[content_start:end_loc].strip()
        # This handles the "inline indentation" case, where a partial
        # doesn't get indented if it is not the first tag on a line
        res_list_append(
            TokenTuple(
                token_type,
                token_content,
                0 if seen_tag_in_current_line else newline_offset,
            )
        )
        seen_tag_in_current_line = True

        # Handle delimiter changes
        if token_type is TokenType.DELIMITER:
            parts = token_content.split()
            if len(parts) != 2:
                raise ex.DelimiterError(
                    "Delimiter tag must contain exactly 2 delimiters, "
                    f"got {len(parts)} ({describe_location(text, cursor_loc)})"
                )
            start_tag, end_tag = parts
            start_tag_len = len(start_tag)  # Update cached length

        cursor_loc = end_loc + len(end_tag_to_search)

    return res_list
