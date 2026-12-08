"""Which ``print`` a call really goes through -- measured, not grepped."""

import ast

import pytest

from rich_eaten_brackets import binding, grammar


def found(src):
    """``(line, sink)`` for every markup sink call in ``src``."""
    return [(lineno, name) for lineno, _, name, _ in binding.sinks(ast.parse(src))]


def messages(src):
    return [(lineno, name, binding.message_of(call)[0])
            for lineno, call, name, _ in binding.sinks(ast.parse(src))]


# --------------------------------------------------------------- the six spellings

SPELLINGS = [
    ("from rich import print\nprint('[ui]')", [(2, "print")]),
    ("from rich import print as pretty\npretty('[ui]')", [(2, "pretty")]),
    ("import rich\nrich.print('[ui]')", [(2, "rich.print")]),
    ("import rich\nrich.console.print('[ui]')", [(2, "rich.console.print")]),
    ("import rich.console\nrich.console.print('[ui]')", [(2, "rich.console.print")]),
    ("from rich.console import Console\nc = Console()\nc.print('[ui]')", [(3, "c.print")]),
    ("from rich import Console\nConsole().print('[ui]')", [(2, "Console().print")]),
    ("from rich import Console as C\nC().print('[ui]')", [(2, "Console().print")]),
    ("from rich.console import get_console\nget_console().print('[ui]')", [(2, "Console().print")]),
    ("from rich import get_console\ng = get_console()\ng.print('[ui]')", [(3, "g.print")]),
]


@pytest.mark.parametrize("src,expected", SPELLINGS)
def test_every_documented_spelling_is_followed(src, expected):
    assert found(src) == expected


def test_a_function_inherits_the_module_bindings():
    """``from rich import print`` at module level is Rich's print inside every function too."""
    assert found("from rich import print\ndef f():\n    print('[ui]')") == [(3, "print")]


# ----------------------------------------------------------------- what is not Rich

NOT_RICH = [
    "print('[ui]')",                                     # the builtin: plain text, nothing lost
    "import json\njson.print('[ui]')",
    "from rich import Console\nc = Console()\nc.log('[ui]')",       # log() is not markup-print
    "import rich\nrich.pretty('[ui]')",
    "console = 1\nconsole.print('[ui]')",                # never bound to a Console
    "def p(s):\n    print(s)\np('[ui]')",                # a helper of the project's own
    "from rich import print\nprint = str\nprint('[ui]')",  # an explicit un-shadowing
    "from rich.panel import Panel\nprint('[ui]')",
]


@pytest.mark.parametrize("src", NOT_RICH)
def test_the_builtin_and_other_sinks_are_left_alone(src):
    assert found(src) == []


def test_a_local_import_shadows_the_builtin_for_that_function_only():
    src = "def f():\n    from rich import print\n    print('[ui]')\nprint('[ui]')"
    assert found(src) == [(3, "print")]


def test_reassigned_in_a_function_the_whole_function_is_left_alone():
    """``pretty = str`` makes line 3 a builtin call at *reporting* time too.

    Line 3 really is Rich's print, so this is a miss, not a false alarm: the tool never tells an
    author to escape a name it cannot prove is Rich's, and a name rebound mid-function is exactly
    that. The direction is chosen because a wrong "fix" costs review trust, a miss costs nothing.
    """
    assert found("def f():\n    from rich import print as pretty\n    pretty('[a]')\n"
                 "    pretty = str\n    pretty('[b]')") == []


def test_stderr_is_the_site_that_breaks_a_pipe():
    cases = [
        ("import sys\nfrom rich import print\nprint('x', file=sys.stderr)", True),
        ("from rich import print\nfrom rich.console import Console\nerr = Console()\n"
         "print('x', file=err)", True),
        ("from rich import print\nout = Console()\nprint('x', file=out)", False),
        ("from rich import print\nprint('x')", False),
    ]
    for src, want in cases:
        call = list(binding.sinks(ast.parse(src)))[-1][1]
        assert binding.is_stderr(call) is want, src


# ---------------------------------------------------------------- message_of()

def test_message_of_knows_literal_from_joined_from_dynamic():
    assert messages("from rich import print\nprint('a[b]')") == [(2, "print", "literal")]
    assert messages("from rich import print\nprint(f'a{v}b')") == [(2, "print", "joined")]
    assert messages("from rich import print\nprint(var)") == [(2, "print", "dynamic")]
    assert messages("from rich import print\nprint()") == [(2, "print", "none")]


def test_only_interpolated_characters_are_masked():
    call = list(binding.sinks(ast.parse(
        "from rich import print\nprint(f'run [ui] then {v} end')")))[0][1]
    kind, text, mask = binding.message_of(call)
    head = "run [ui] then "
    assert kind == "joined"
    assert text == head + binding.HOLE_FILLER + " end"
    assert "".join("#" if m else "." for m in mask) == (
        "." * len(head) + "#" * len(binding.HOLE_FILLER) + "....")


def test_the_hole_filler_pairs_so_an_interpolated_tag_is_not_invented_as_a_crash():
    """``f'[{c}]x[/{c}]'`` must not raise a MarkupError the shipped code cannot raise.

    Masking a hole with a character that cannot be a style name (``" "``, ``"?"``) turns the
    closer into ``[/ ]`` or ``[/?]``, and a crash verdict applies to the whole message -- so one
    bad filler choice reports a bug that does not exist. The filler is name-shaped instead; the
    tags it stands for touch a mask, so scan.py drops them anyway.
    """
    call = list(binding.sinks(ast.parse(
        "from rich import print\nprint(f'[{c}]saved[/{c}] done')")))[0][1]
    _, text, mask = binding.message_of(call)
    assert text == "[holez]saved[/holez] done"
    verdicts, error = grammar.classify(text)
    assert error is None, error
    assert all(any(mask[i] for i in range(*v["span"])) for v in verdicts), verdicts
