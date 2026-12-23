from typing import Any

LAMBDA = "<lambda>"


def html_escape(s: str) -> str:
    # The membership checks make the common case (nothing to escape) cheap, and this
    # is faster than str.translate even when there are characters to replace.
    if "&" in s:  # Must be first, since the other replacements contain "&"
        s = s.replace("&", "&amp;")
    if "<" in s:
        s = s.replace("<", "&lt;")
    if ">" in s:
        s = s.replace(">", "&gt;")
    if '"' in s:
        s = s.replace('"', "&quot;")
    return s


def is_whitespace(string: str) -> bool:
    # ''.isspace() returns False
    # for our purposes if there is nothing after or behind the tag
    # it still should count as whitespace and the tag should be standalone
    return not string or string.isspace()


def is_callable(val) -> bool:
    # isinstance for collections.abc if too slow
    return hasattr(val, "__call__")


def to_str(val: Any) -> str:
    # basic str(...) but with None accounted
    if val is None:
        return ""
    return str(val)
