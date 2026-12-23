# https://github.com/michaelrccurtis/moosetash/blob/main/moosetash/handlers.py
# https://github.com/michaelrccurtis/moosetash/blob/main/moosetash/exceptions.py


class MystaceError(Exception):
    """
    Mystace base exception. Raised directly for tags that are missing their
    closing delimiter.
    """


class NodeHasNoChildren(MystaceError):
    """
    Tried to access children of a MustacheTreeNode type that does not
    have any.
    """


class DelimiterError(MystaceError):
    """
    A delimiter tag contents are wrong.
    """


class MissingClosingTagError(MystaceError):
    """
    A closing tag for an opened tag is not found.
    """


class StrayClosingTagError(MystaceError):
    """
    A closing tag for an unopened tag is found.
    """
