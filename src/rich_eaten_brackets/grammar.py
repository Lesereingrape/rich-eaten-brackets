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

Rendering is not the whole question though. ``[bold red]Failed to evict`` and ``pkg[extra]`` both
lose their brackets to the parser, and only one of them loses a word the reader needed -- so a
verdict also asks whether the author *meant* markup, from the closers in the literal and the style
vocabulary the file itself uses. A tool that reports styling as a defect gets its findings ignored.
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


def closes_after(markup, span, name):
    """Whether the author closed this run themselves: ``[/name]`` or the ``[/]`` shorthand."""
    tail = markup[span[1]:]
    return f"[/{name}]" in tail or "[/]" in tail


def is_link_tag(name):
    """Whether Rich renders this tag as a hyperlink instead of looking it up as a style.

    ``[link=target]`` is markup the same way ``[bold]`` is, and the text after it survives: Rich
    turns ``a [link=x]site[/link]`` into the text ``a site`` carrying a link span. The name is not
    parseable by ``Style.parse`` (the ``=`` is handled by the markup renderer, not the style
    parser), so a scanner that only asks ``Style.parse`` calls a correctly-written link a lost
    word. Measured on rich 14.3.4 and 15.0.0.
    """
    return name.startswith("link=") and len(name) > len("link=")


def closers(markup):
    """Names this literal opens *and* closes.

    The opener has to be there too: a lone ``[/ui]`` is the crash this tool reports, not evidence
    that ``ui`` is one of the file's styles. Requiring the pair is what keeps ``print("[ui]")`` in
    the same file as ``print("done [/ui]")`` a finding.
    """
    return {m.group("n") for m in _CLOSER.finditer(markup) if f"[{m.group('n')}]" in markup}


def classify(markup, vocabulary=frozenset()):
    """Tag-by-tag verdict for a literal a Rich sink is about to print.

    Returns a list of dicts with ``name``, ``span``, ``escaped`` and one of these
    ``state`` values:

    ``styled``
        The author meant markup here, so the tag vanishing is the point of writing it. Four pieces of
        evidence count, three of them read off the code rather than off a guess about the name: this
        literal closes the run (``[/name]``, or the ``[/]`` shorthand, after the tag), the file closes
        ``name`` as a pair somewhere else (``vocabulary``), or Rich parses the name as a style and the
        tag is doing what a style does -- applying itself to the text glued
        after it, wherever that sits (``[bold red]Failed to …`` and
        ``f"Using {name} app from [bright_blue]{path}"``), or heading the block on the next line
        (``[blue]\\n====``), or it is a ``[link=target]`` opener, which Rich renders as a hyperlink
        and never as a missing word. ``unclosed`` marks those cases, the ones where a reader might have
        wanted a closer. A one-character name set off by a space or a tab (``[c] Continue anyway``)
        is the key the user is being told to press, not a colour: losing it is the defect. So is a
        name that parses as no style at all, and a full style spec with spaces around it mid-sentence
        (``see [bold] for bold text``), where the bracket is the thing being talked about.
    ``escaped``
        Already backslash-escaped, prints literally.
    ``lost``
        Rich consumes it and the text never appears: the defect.
    ``crash``
        An unmatched closer that raises before anything is written. When a message has one,
        every tag in it is marked ``crash``: nothing in that ``print`` reaches the screen, so
        the state belongs to the call rather than to the token.
    """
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
        closed = closes_after(markup, span, name) or name in vocabulary
        # A menu letter and a style tag are the same characters; the layout tells them apart. A
        # style run has its text glued to the tag (`[bold]The app returned:`), while a key the
        # reader is asked to press is set off by a space (`[c] Continue anyway`) -- and in that
        # second shape the letter is exactly the word the reader needed.
        leading = not markup[:span[0]].strip()
        # A style run continues from its tag: the text is glued to it (``[bold red]Failed to evict``),
        # or the tag heads a block on the next line (``[blue]\n====``), or the tag sits mid-message
        # with its value right after it (litestar's ``f"... from [bright_blue]{app_string}"``). Only
        # a space sets a tag off from its text.
        after = markup[span[1]:span[1] + 1]
        glued = after not in (" ", "\t")
        # A tag set off by that space is still styling when every word of its name is a full style
        # word: nobody presses a key called ``bold red``. A one-character name is different -- that
        # is the letter the menu is asking for, which is why PraisonAI's ``[c] Continue`` stays a
        # finding (measured on litestar 05cb007069b6, where two such lines were false positives).
        spec = parses_as_style(name) and all(len(word) > 1 for word in name.split())
        if closed or is_link_tag(name) or (glued and parses_as_style(name)) or (leading and spec):
            verdicts.append({"span": span, "name": name, "escaped": False, "state": "styled",
                             "unclosed": not closed})
            continue
        state = "kept" if f"[{name}]" in out else "lost"
        verdicts.append({"span": span, "name": name, "escaped": escaped, "state": state})
    return verdicts, error
