"""The scanner against its answer key: every defect marked, no finding unmarked."""

import os
import re

import pytest

from rich_eaten_brackets.scan import python_files, scan_file, scan_tree, summarize

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
BRISTLES = os.path.join(FIXTURES, "bristles.py")

MARKER = re.compile(r"#!\s*(.*)$")
ITEM = re.compile(r"(lost|crash|wrapped|none)(?:\[([^\]]*)\])?")


def answer_key(path=BRISTLES):
    """``{lineno: [(state, token), ...]}`` read out of the fixture's own comments."""
    key = {}
    for lineno, line in enumerate(io_read(path).splitlines(), 1):
        mark = MARKER.search(line)
        # a marker has to trail code: the docstring at the top of the fixture explains the grammar
        if not mark or line.split("#!")[0].strip() in ("", "#"):
            continue
        wants = []
        for state, token in ITEM.findall(mark.group(1)):
            if state == "none":
                assert not token, (lineno, line)
                wants.append(("none", None))
            else:
                wants.append((state, f"[{token}]" if token else None))
        key[lineno] = wants
    assert len(key) >= 20, f"the answer key got thinner: {len(key)} marked lines"
    return key


def io_read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def reported(findings):
    out = {}
    for f in findings:
        out.setdefault(f["line"], []).append((f["state"], f["token"]))
    return out


def order(pair):
    return (pair[0], pair[1] or "")


def test_the_scanner_matches_its_answer_key_exactly():
    key, got = answer_key(), reported(scan_file(BRISTLES))
    for line, wants in sorted(key.items()):
        hit = got.pop(line, [])
        if wants == [("none", None)]:
            assert not hit, f"line {line} was marked silent but got {hit}"
        else:
            assert sorted(hit, key=order) == sorted(wants, key=order), f"line {line}: {hit} != {wants}"
    assert not got, f"findings on unmarked lines: {got}"


def marked(state, token=None):
    """The fixture line carrying this expectation.

    Line numbers are read out of the answer key instead of being written here, so adding a case to
    ``bristles.py`` shifts the file without staling every test that quotes it.
    """
    hits = [lineno for lineno, wants in answer_key().items()
            if any(s == state and (token is None or t == f"[{token}]") for s, t in wants)]
    assert len(hits) == 1, (state, token, hits)
    return hits[0]


def test_every_finding_names_its_sink_and_a_reason_a_reviewer_can_check():
    for f in scan_file(BRISTLES):
        assert f["sink"] in {"print", "log.print", "Console().print"}, f["sink"]
        assert f["why"] and f["source"] and f["path"] == BRISTLES
        if f["state"] == "lost":
            # an f-string message has no literal to quote, so "before" is only offered for literals
            assert (f["before"] is not None) == f["literal"], f
    assert {f["line"] for f in scan_file(BRISTLES) if f["stderr"]} == {marked("lost", "ui")}


def test_the_after_string_is_what_rich_actually_prints():
    hit = [f for f in scan_file(BRISTLES) if f["line"] == marked("lost", "crewai")][0]
    assert hit["before"] == "install the [crewai] package first"
    assert "[crewai]" not in hit["after"]
    assert "install the" in hit["after"] and "package first" in hit["after"]


def test_fstring_holes_are_reported_as_litter_not_as_invented_crashes():
    """Line 11 pairs ``[{risk_color}]`` with ``[/{risk_color}]``: no MarkupError is possible.

    Only the literal ``[o]``/``[n]`` menu letters on that line are real losses. A crash verdict
    applies to a whole message, so a phantom one would bury the two findings that are true.
    """
    findings = scan_file(os.path.join(FIXTURES, "fstring_holes.py"))
    assert [f["state"] for f in findings] == ["lost"] * len(findings), findings
    assert [(f["line"], f["token"]) for f in findings] == [
        (11, "[o]"), (11, "[n]"), (23, "[y]"), (23, "[n]")]


def test_the_decoys_stay_silent():
    assert scan_file(os.path.join(FIXTURES, "clean.py")) == []


def test_the_four_spellings_and_the_orphan_closer_in_the_shadowed_fixture():
    findings = scan_file(os.path.join(FIXTURES, "shadowed_print.py"))
    assert [(f["line"], f["state"], f["sink"]) for f in findings] == [
        (15, "lost", "print"),
        (16, "lost", "print"),
        (24, "lost", "console.print"),
        (28, "lost", "rich.print"),
        (42, "lost", "print"),
        (51, "wrapped", "print"),
        (56, "crash", "print"),
    ]
    assert findings[4]["stderr"] is True
    assert "doesn't match any open tag" in findings[-1]["why"]


def test_two_tokens_on_one_line_quote_the_same_whole_line():
    """A window around the token cut words in half; the line does not."""
    hits = [f for f in scan_file(BRISTLES) if f["line"] == marked("lost", "y")]
    assert [f["token"] for f in hits] == ["[y]", "[n]"]
    assert {f["source"] for f in hits} == {"continue? [y]/[n]"}


def test_the_tool_eats_no_brackets_of_its_own():
    assert scan_tree(os.path.join(os.path.dirname(__file__), os.pardir, "src")) == []


# --------------------------------------------------------------------------- file walking

def test_vendored_and_build_directories_are_not_walked(tmp_path):
    for rel in ["a.py", ".git/b.py", "node_modules/c.py", "build/d.py",
                "src/e.py", "src/x.egg-info/f.py", "docs/g.rst"]:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("print('x')", encoding="utf-8")
    assert sorted(os.path.relpath(x, tmp_path).replace(os.sep, "/") for x in python_files(str(tmp_path))) == [
        "a.py", "src/e.py"]


def test_a_single_file_path_is_scanned_as_itself(tmp_path):
    p = tmp_path / "one.py"
    p.write_text("print('a [ui] b')", encoding="utf-8")
    assert list(python_files(str(p))) == [str(p)]


def test_unreadable_sources_are_skipped_not_fatal(tmp_path):
    (tmp_path / "broken.py").write_text("def f(:\n", encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"\xff\xfe\x00print('[ui]')")
    (tmp_path / "good.py").write_text("from rich import print\nprint('a [ui] b')", encoding="utf-8")
    assert [f["path"] for f in scan_tree(str(tmp_path))] == [str(tmp_path / "good.py")]


def test_summarize_counts_files_and_states(tmp_path):
    (tmp_path / "x.py").write_text(
        "from rich import print\nprint('a [ui] b')\nprint('c [crewai] d')", encoding="utf-8")
    counts = summarize(scan_tree(str(tmp_path)), scanned=7)
    assert counts == {"lost": 2, "files": 1, "scanned": 7}


# ------------------------------------------------------- intent: markup is not a lost word

def test_a_leading_style_tag_needs_no_closer_to_be_markup(tmp_path):
    """`[bold red]Failed to evict pod` is how a CLI writes colour: the sentence survives whole."""
    src = "from rich import print\nprint('[bold red]Failed to evict pod: boom')"
    (tmp_path / "x.py").write_text(src, encoding="utf-8")
    assert scan_file(str(tmp_path / "x.py")) == []
    # the same name in the middle of a sentence is not a style the author opened the line with
    (tmp_path / "y.py").write_text("from rich import print\nprint('see [bold] for bold text')",
                                   encoding="utf-8")
    assert [f["token"] for f in scan_file(str(tmp_path / "y.py"))] == ["[bold]"]
    # ... and a leading tag set off by a space is a key the menu asks for, not a style run
    (tmp_path / "z.py").write_text("from rich import print\nprint('  [c] Continue anyway')",
                                   encoding="utf-8")
    found = scan_file(str(tmp_path / "z.py"))
    assert [f["token"] for f in found] == ["[c]"]
    # the explanation has to match the name: `c` parses as a style, so only the space condemns it
    assert "a space stands between it and its text" in found[0]["why"]
    # a tab sets a tag off just as much as a space does
    (tmp_path / "t.py").write_text("from rich import print\nprint('  [c]\tContinue anyway')",
                                   encoding="utf-8")
    assert [f["token"] for f in scan_file(str(tmp_path / "t.py"))] == ["[c]"]
    # a tag on its own line styles the block under it (airflow's e2e rule) -- not a finding
    (tmp_path / "w.py").write_text('from rich import print\nprint("[blue]\\n==== rule ====")',
                                   encoding="utf-8")
    assert scan_file(str(tmp_path / "w.py")) == []
    # and a name Rich cannot parse is explained by that, not by a space that isn't there
    (tmp_path / "v.py").write_text("from rich import print\nprint('visit the [brenda] page')",
                                   encoding="utf-8")
    assert "parses as no style" in scan_file(str(tmp_path / "v.py"))[0]["why"]


def test_a_name_the_file_pairs_elsewhere_is_its_own_vocabulary(tmp_path):
    """Measured on microsoft/autogen's `gitty` sample: 18 findings, all of them the author's tags."""
    (tmp_path / "x.py").write_text(
        "from rich import print\n"
        "print('[thinking]Fetching issues...[/thinking]')\n"
        "print('[thinking]Assessing issue 12 for repository a/b....')", encoding="utf-8")
    assert scan_file(str(tmp_path / "x.py")) == []


def test_an_orphan_closer_is_a_crash_not_evidence_of_a_style(tmp_path):
    """`print('done [/ui]')` must not retire `print('pip install pkg[ui]')` in the same file."""
    (tmp_path / "x.py").write_text(
        "from rich import print\nprint('done [/ui]')\nprint('pip install pkg[ui] now')",
        encoding="utf-8")
    found = scan_file(str(tmp_path / "x.py"))
    assert [(f["state"], f["line"]) for f in found] == [("crash", 2), ("lost", 3)]


def test_a_closed_run_is_markup_even_when_rich_cannot_parse_the_name(tmp_path):
    """Theme styles live in the project's own Console, which no static scan can see."""
    (tmp_path / "x.py").write_text(
        "from rich.console import Console\nc = Console()\n"
        "c.print('[primary]STATUS:[/] ok')\nc.print('[observe]found it[/observe]')", encoding="utf-8")
    assert scan_file(str(tmp_path / "x.py")) == []


def test_a_scanned_files_own_bad_escapes_do_not_spew_warnings(tmp_path, recwarn):
    """The sweep reads thousands of files; their SyntaxWarnings are theirs, not ours."""
    p = tmp_path / "noisy.py"
    p.write_text("from rich import print\nprint('regex \\d+ and [ui]')", encoding="utf-8")
    assert [f["token"] for f in scan_file(str(p))] == ["[ui]"]
    assert [w for w in recwarn if issubclass(w.category, SyntaxWarning)] == []


@pytest.mark.parametrize("text", ["[X]", "[4]", "[Errno 2]", "[*]", "[--flag]"])
def test_grammar_excluded_shapes_produce_no_finding(tmp_path, text):
    p = tmp_path / "kept.py"
    p.write_text(f"from rich import print\nprint('say {text} now')", encoding="utf-8")
    assert scan_file(str(p)) == [], text
