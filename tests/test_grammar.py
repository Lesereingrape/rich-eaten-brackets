"""The markup rule, measured against the installed Rich rather than asserted from memory."""

import re
import sys
import warnings

import pytest
from rich import markup as rich_markup
from rich.style import Style

from rich_eaten_brackets import grammar

# Every verdict below is checked against a live Console in test_verdicts_match_render, so
# this table is a claim about Rich, not a fixture of this package's own behaviour.
KEPT = ["[X]", "[4]", "[Errno 2]", "list is ['a', 'b']", "[*]", "[--flag]", "[Y]/[N]?", "[1m]", "[I]"]
LOST = ["[ui]", "[crewai]", "[name]", "[y]", "[short|all]", "[args...]", "[metrics-json]"]
STYLED = ["[bold]saved[/bold]", "[dim]x[/]", "[green]ok[/green]"]
CRASH = ["[/ui]", "closing tag [/bold] alone", "[bold]unclosed then [/dim]", "[/I]"]
ESCAPED = ["\\[ui]", "pip install pkg\\[extra]"]


def test_the_grammar_is_riches_grammar():
    """If Rich changes what counts as a tag, this package's whole answer changes with it."""
    assert grammar.RE_TAGS.pattern == rich_markup.RE_TAGS.pattern


@pytest.mark.parametrize("text", KEPT)
def test_kept(text):
    assert all(v["state"] == "kept" for v in grammar.classify(text)[0]), grammar.classify(text)[0]
    assert grammar.render(text).startswith(text)


@pytest.mark.parametrize("text", LOST)
def test_lost(text):
    verdicts, error = grammar.classify(text)
    assert error is None
    assert verdicts and all(v["state"] == "lost" for v in verdicts)
    assert text not in grammar.render(text)


@pytest.mark.parametrize("text", STYLED)
def test_styled_runs_are_not_reported(text):
    verdicts, _ = grammar.classify(text)
    assert verdicts and all(v["state"] == "styled" for v in verdicts)


@pytest.mark.parametrize("text", CRASH)
def test_orphan_closers_raise(text):
    verdicts, error = grammar.classify(text)
    assert error and "closing tag" in error
    assert any(v["state"] == "crash" for v in verdicts)


@pytest.mark.parametrize("text", ESCAPED)
def test_escaped_tags_survive(text):
    verdicts, error = grammar.classify(text)
    assert error is None
    assert all(v["state"] == "escaped" and v["escaped"] for v in verdicts)
    assert grammar.render(text).startswith(text.replace("\\[", "["))


def test_a_tag_name_must_start_with_a_lowercase_letter_hash_slash_or_at():
    """The one rule that decides everything else, stated as the rule rather than as samples."""
    for first in "az#/@":
        state = grammar.classify(f"[{first}zz]")[0][0]["state"]
        assert state in {"lost", "crash"}, (first, state)   # "/" makes it a closer, which raises
    for first in "XZ0*'-_":
        assert grammar.classify(f"[{first}zz]")[0] == [], first


def test_an_uppercase_marker_survives_while_its_closer_does_not():
    """lastmile-ai/mcp-agent prints `[I]` on one stream event and `[/I]` on the next.

    The opener is safe because the first-character class is lowercase-only; the closer is not,
    because `/` is in that class and the case after it is never checked. A pair written this way
    prints half of itself and raises on the other half.
    """
    assert grammar.classify("[I]")[0] == []
    assert grammar.render("[I]") == "[I]\n"
    verdicts, error = grammar.classify("[/I]")
    assert error == grammar.render_error("[/I]")
    assert [v["state"] for v in verdicts] == ["crash"]


def test_single_letters_that_happen_to_be_styles_are_still_lost():
    """[c] is conceal and [s] is strike, so they are *applied* -- and still not printed."""
    for letter in "bcdirsuo":
        assert Style.parse(letter) is not None
        assert "[{}]".format(letter) not in grammar.render(f"press [{letter}] to continue")


def test_unknown_style_names_are_deleted_silently():
    """Rich does not warn about [nosuchstyle]; that is why this scanner exists."""
    with pytest.raises(Exception):
        Style.parse("nosuchstyle")
    assert "nosuch" not in grammar.render("[nosuchstyle]text")


def test_the_two_escape_shapes_both_render_but_only_one_compiles():
    r"""Source ``"\\[ui]"`` works and is clean; source ``"\[ui]"`` works and warns.

    Both produce the value ``\[ui]``, which is what Rich needs to print a literal bracket, so
    a hand-written fix can look correct and be wrong: the warning (a ``SyntaxWarning`` on 3.12+,
    a ``DeprecationWarning`` before that, and an error under ``-W error``) is the only visible
    difference. A third shape, the value ``\\[ui]``,
    renders as ``\`` with the tag still consumed -- two backslashes are literal text, so the
    bracket after them is a live tag. That is the mistake this scanner exists to catch.
    """
    # 3.12 promoted "invalid escape sequence" from DeprecationWarning to SyntaxWarning; under
    # -W error both surfaces raise SyntaxError out of compile().
    warned = SyntaxWarning if sys.version_info >= (3, 12) else DeprecationWarning
    assert grammar.classify("\\[ui]")[0][0]["state"] == "escaped"       # value: \[ui]
    # two backslashes are literal text, so the tag after them is still live: the bracket is gone
    assert grammar.classify("\\\\[ui]")[0][0]["state"] == "lost"        # value: \\[ui]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        compile(r'x = "\[ui]"', "<s>", "exec")                          # the hand-written shape
        compile(r'x = "\\[ui]"', "<s>", "exec")                         # the shipped shape
    assert [w.category for w in caught] == [warned], [
        (w.category.__name__, str(w.message)) for w in caught]
    assert "invalid escape sequence" in str(caught[0].message)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(SyntaxError):
            # a compile-time warning raised as an error surfaces as SyntaxError, not as the
            # warning category above
            compile(r'x = "\[ui]"', "<s>", "exec")
        compile(r'x = "\\[ui]"', "<s>", "exec")


def test_render_is_pinned_so_a_missing_substring_only_means_markup():
    """A fold is not a deletion: width and soft_wrap are fixed inside render()."""
    long_text = "step " * 40
    assert len(grammar.render(long_text).rstrip("\n").split("\n")) == 1
    folded = grammar.render(long_text, width=40, soft_wrap=False)
    assert len(folded.rstrip("\n").split("\n")) > 1


def test_escape_helper_from_rich_round_trips():
    for text in LOST + KEPT:
        escaped = rich_markup.escape(text)
        assert re.sub(r"\\\[(?=[a-z#/@])", "[", escaped) == text or text == escaped


# --------------------------------------------------------------------- intent, not just grammar
# Rich eats every one of these tags, and only the second group eats a word the reader needed.
MARKUP_INTENT = [
    "[bold red]Failed to evict pod: boom",   # a leading style: the run bleeds, the sentence stays
    "[b]The app returned:",
    "[primary]STATUS:[/] ok",                # closed by the [/] shorthand
    "[observe]found it[/observe]",           # closed by name, and not a builtin style at all
    "[bold red] Invalid argument passed",    # a spec leading *and* spaced: still colour, not a key
    "Using svc app from [bright_blue]svc:app",  # a spec glued mid-message: the colour is on the value
]
LOST_WORDS = [
    "[ui]",
    "press [c] to continue",                 # a menu letter mid-sentence, even though [c] is a style
    "  [c] Continue anyway",                 # the same name leading, but set off: a key, not a run
    "install pkg[extra] now",
    "continue? [y]/[n]",
    "see [bold] for bold text",              # a style name used as the word itself, with spaces both sides
]


def _bare_words(markup):
    """The words outside any bracket pair -- what a reader must still be able to read."""
    return [w for w in re.findall(r"[A-Za-z]{3,}", re.sub(r"\[[^\]]*\]", "", markup))]


def test_a_tag_that_loses_no_words_is_not_reported_as_a_lost_bracket():
    for markup in MARKUP_INTENT:
        verdicts, error = grammar.classify(markup)
        assert error is None and verdicts, markup
        assert {v["state"] for v in verdicts} == {"styled"}, (markup, verdicts)
        out = grammar.render(markup)
        missing = [w for w in _bare_words(markup) if w not in out]
        assert not missing, (markup, out, missing)


def test_a_tag_that_eats_a_word_is_still_reported():
    for markup in LOST_WORDS:
        verdicts, _error = grammar.classify(markup)
        lost = [v["name"] for v in verdicts if v["state"] == "lost"]
        assert lost, (markup, verdicts)
        out = grammar.render(markup)
        for name in lost:
            assert f"[{name}]" not in out, (markup, out)


def test_a_space_is_what_separates_a_style_run_from_a_key_to_press():
    """Measured on PraisonAI's legacy menu: the same `[c]` is styled or lost by one character."""
    assert grammar.classify("[c]The app returned")[0][0]["state"] == "styled"
    assert grammar.classify("  [c] Continue anyway")[0][0]["state"] == "lost"
    assert grammar.classify("[c]\tContinue anyway")[0][0]["state"] == "lost"
    assert grammar.classify("[c]The app returned")[0][0]["unclosed"] is True


def test_a_style_spec_is_a_colour_wherever_it_sits():
    """Measured on litestar's CLI: `[bold red] Invalid argument` and `from [bright_blue]mod:app`.

    A one-character name set off by a space is the key a menu is asking for; a full spec -- every
    word of it longer than one character -- is only ever a colour, so the space cannot make it one.
    """
    assert grammar.classify("[bold red] Invalid argument passed")[0][0]["state"] == "styled"
    assert grammar.classify("[bold red]\tInvalid argument passed")[0][0]["state"] == "styled"
    assert grammar.classify("Using svc app from [bright_blue]svc:app")[0][0]["state"] == "styled"
    assert grammar.classify("[red] Invalid argument passed")[0][0]["state"] == "styled"
    assert grammar.classify("  [c] Continue anyway")[0][0]["state"] == "lost"
    assert grammar.classify("see [bold] for bold text")[0][0]["state"] == "lost"


def test_a_tag_on_its_own_line_styles_the_block_below_it():
    """airflow's e2e summary prints `console.print(f"[blue]\\n{eq}")`: the rule below it is blue."""
    state = grammar.classify("[blue]\n" + "=" * 30)[0][0]
    assert state["state"] == "styled"
    assert state["unclosed"] is True
    assert grammar.render("[green]\nnote") == "\nnote\n"


def test_the_unclosed_flag_only_marks_the_style_that_runs_to_the_end_of_the_line():
    assert grammar.classify("[bold red]boom")[0][0]["unclosed"] is True
    assert grammar.classify("[bold red]boom[/bold red]")[0][0]["unclosed"] is False


def test_closers_needs_the_opener_in_the_same_literal():
    """An orphan `[/ui]` is the crash this tool reports, not proof that ui is one of the styles."""
    assert grammar.closers("done [/ui]") == set()
    assert grammar.closers("[ui]x[/ui]") == {"ui"}
    assert grammar.closers("[/ui] [/bold]") == set()


def test_a_vocabulary_name_is_demoted_and_an_unknown_one_is_not():
    assert grammar.classify("[thinking]Assessing issue", vocabulary={"thinking"})[0][0]["state"] \
        == "styled"
    assert grammar.classify("[thinking]Assessing issue")[0][0]["state"] == "lost"


def test_link_opener_is_markup_not_a_lost_word():
    """Rich renders `[link=target]` as a hyperlink and keeps the text (measured, rich 14.3.4/15.0.0).

    ansible-lint's own console demo writes `[link=https://google.com]google.com[/link]`, and a scanner
    that only asks `Style.parse` calls the name unparseable and reports the tag as a deleted word.
    """
    from rich.markup import render as rich_render

    from rich_eaten_brackets import grammar

    markup = "see [link=https://example.com]the docs[/link] now"
    assert "the docs" in rich_render(markup).plain  # Rich itself loses nothing
    verdicts = [v for v in grammar.classify(markup)[0]]
    states = {v["name"]: v["state"] for v in verdicts}
    assert states["link=https://example.com"] == "styled"

    # an unclosed link still keeps its words, so it is styled with the `unclosed` note attached
    verdict = [v for v in grammar.classify("open [link=/tmp/x]path")[0]
               if v["name"] == "link=/tmp/x"][0]
    assert verdict["state"] == "styled" and verdict["unclosed"] is True


def test_an_unpaired_theme_name_is_still_reported():
    """The link rule must not become a licence for every unknown name: `[casing]` is still a finding."""
    from rich_eaten_brackets import grammar

    verdict = [v for v in grammar.classify(
        "foo [error]dimmed[/] [link=https://x.com]name[casing][/link]")[0]
        if v["name"] == "casing"][0]
    assert verdict["state"] == "lost"
