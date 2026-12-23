"""
Mustache v1.4 implementation.

To render a mustache template use `mystace.render_from_template`.
To reuse a processed template, create a renderer with `MustacheRenderer.from_template`.

Typical usage: ::

    >>> import mystace
    >>> template = 'Hello my name is {{>fancy_name}}!'
    >>> partials = {'fancy_name': '-> {{name}} <-'}
    >>> data = {'name': 'Anahit'}
    >>> mystace.render_from_template(template, data, partials)
    'Hello my name is -> Anahit <-!'
"""

from mystace.exceptions import (
    DelimiterError,
    MissingClosingTagError,
    MystaceError,
    StrayClosingTagError,
)
from mystace.mustache_tree import (
    MustacheRenderer,
    create_mustache_tree,
    render_from_template,
)
from mystace.tokenize import mustache_tokenizer

try:
    from mystace._version import __version__
except ImportError:
    __version__ = "0.0.0+unknown"

__all__ = [
    "DelimiterError",
    "MissingClosingTagError",
    "MustacheRenderer",
    "MystaceError",
    "StrayClosingTagError",
    "__version__",
    "create_mustache_tree",
    "mustache_tokenizer",
    "render_from_template",
]
