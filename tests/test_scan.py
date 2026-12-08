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


def test_every_finding_names_its_sink_and_a_reason_a_reviewer_can_check():
    for f in scan_file(BRISTLES):
        assert f["sink"] in {"print", "log.print", "Console().print"}, f["sink"]
        assert f["why"] and f["source"] and f["path"] == BRISTLES
        if f["state"] == "lost":
            # an f-string message has no literal to quote, so "before" is only offered for literals
            assert (f["before"] is not None) == f["literal"], f
    assert {f["line"] for f in scan_file(BRISTLES) if f["stderr"]} == {30}


def test_the_after_string_is_what_rich_actually_prints():
    hit = [f for f in scan_file(BRISTLES) if f["line"] == 23][0]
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
    hits = [f for f in scan_file(BRISTLES) if f["line"] == 24]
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
    (tmp_path / "x.py").write_text("from rich import print\nprint('[a]')\nprint('[b]')", encoding="utf-8")
    counts = summarize(scan_tree(str(tmp_path)), scanned=7)
    assert counts == {"lost": 2, "files": 1, "scanned": 7}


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
