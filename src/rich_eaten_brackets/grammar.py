"""The markup rule, taken from Rich itself rather than from folklore.

Rich's parser is one regex -- ``rich.markup.RE_TAGS``::

    ((\\*)\\[([a-z#/@][^[]*?)])

so a bracket pair is only a tag when its first character is ``a-z``, ``#``, ``/`` or
``@``. That single fact decides what a CLI can safely print: ``[ui]`` and ``[y]`` are
deleted, ``[X]`` and ``[Errno 2]`` are not, and ``[/ui]`` with no opener raises
``MarkupError``. Whether the name is a *real* style does not matter -- ``[nosuchstyle]``
disappears exactly like ``[bold]`` does.

Everything here is measured against a live ``Console`` (``render``), because the regex
alone does not say what survives: escaping (``\\[ui]``) matches the regex too and is
supposed to survive.
"""

import io
import re

from rich.console import Console
from rich.errors import MarkupError
from rich.style import Style

# Rich's own tag pattern, kept as a constant so a change upstream is visible here first.
RE_TAGS = re.compile(r"((\\*)\[([a-z#/@][^[]*?)])")

_CLOSER = re.compile(r"\[/(?P<n>[a-z#/@][^\[\]]*)\]")


def tokens(markup):
    """Every tag-shaped span in ``markup``: ``(name, escaped)`` in source order.

    ``name`` is the text between the brackets with the leading ``/`` kept for closers;
    ``escaped`` is True when Rich sees an odd number of backslashes in front of it, which
    is what makes ``\\[ui]`` print ``[ui]``.
    """
    for match in RE_TAGS.finditer(markup):
        backslashes, name = match.group(2), match.group(3)
        yield match.span(), name, len(backslashes) % 2 == 1


def parses_as_style(name):
    """Whether Rich accepts ``name`` as a style (so ``[name]`` would be intentional)."""
    if name.startswith("/"):
        return False
    try:
        Style.parse(name)
    except Exception:
        return False
    return True


def render(markup, width=1_000_000, soft_wrap=True):
    """What Rich writes for ``markup``.

    Width and ``soft_wrap`` are pinned so a missing substring can only mean the markup
    parser removed it, never that the terminal folded the line.
    """
    buf = io.StringIO()
    Console(file=buf, no_color=True, width=width, soft_wrap=soft_wrap).print(markup)
    return buf.getvalue()


def render_error(markup):
    """The ``MarkupError`` a stray closer raises, or None. Printing this text crashes."""
    try:
        render(markup)
    except MarkupError as exc:
        return str(exc)
    return None


def classify(markup):
    """Tag-by-tag verdict for a literal a Rich sink is about to print.

    Returns a list of dicts with ``name``, ``span``, ``escaped`` and one of these
    ``state`` values:

    ``styled``
        Rich parses the name and the same literal closes the run (``[/name]`` or the
        ``[/]`` shorthand) -- the tag disappearing is the point of writing it.
    ``escaped``
        Already backslash-escaped, prints literally.
    ``lost``
        Rich consumes it and the text never appears: the defect.
    ``crash``
        An unmatched closer that raises before anything is written. When a message has one,
        every tag in it is marked ``crash``: nothing in that ``print`` reaches the screen, so
        the state belongs to the call rather than to the token.
    """
    closers = {m.group("n") for m in _CLOSER.finditer(markup)}
    close_all = "[/]" in markup
    error = render_error(markup)
    out = render(markup) if error is None else ""
    verdicts = []
    for span, name, escaped in tokens(markup):
        if error is not None:
            verdicts.append({"span": span, "name": name, "escaped": escaped, "state": "crash"})
            continue
        if escaped:
            verdicts.append({"span": span, "name": name, "escaped": True, "state": "escaped"})
            continue
        if name.startswith("/"):
            continue
        if parses_as_style(name) and (close_all or name in closers):
            verdicts.append({"span": span, "name": name, "escaped": False, "state": "styled"})
            continue
        state = "kept" if f"[{name}]" in out else "lost"
        verdicts.append({"span": span, "name": name, "escaped": escaped, "state": state})
    return verdicts, error
