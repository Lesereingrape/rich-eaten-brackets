"""The command line: what a maintainer sees, what CI can parse, and what the exit code means."""

import json
import os
import re
import subprocess
import sys

import pytest

from rich_eaten_brackets.__main__ import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
BRISTLES = os.path.join(FIXTURES, "bristles.py")


def run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


def test_default_report_names_the_file_line_sink_and_token(capsys):
    code, out = run(capsys, BRISTLES)
    assert code == 1                                   # findings present -> non-zero for CI
    rel = os.path.relpath(BRISTLES).replace(os.sep, "/")
    with open(BRISTLES, encoding="utf-8") as handle:
        line = 1 + next(i for i, text in enumerate(handle) if "install the [crewai]" in text)
    assert f"{rel}:{line}: print deletes [crewai]" in out
    assert "install the [crewai] package first" in out
    assert "raises on an unmatched closing tag" in out
    assert "re-folds" not in out                       # the default report is lost + crash only


def test_a_path_on_another_drive_is_still_printable(tmp_path, capsys):
    """relpath() across mounts raises, and a scanner must not die on a cosmetic label."""
    outside = tmp_path / "elsewhere.py"                 # a tree the cwd cannot be relativised to
    outside.write_text("from rich import print\nprint('gone [ui]')", encoding="utf-8")
    code, out = run(capsys, str(outside))
    assert code == 1
    assert "deletes [ui]" in out


def test_state_and_a_path_do_not_fight_over_the_next_argument(capsys):
    r"""A multi-value ``--state`` must not eat the path: nargs="+" steals the next token."""
    code, out = run(capsys, "--state", "crash,wrapped", BRISTLES)
    assert code == 1
    assert "raises on an unmatched closing tag" in out and "re-folds" in out
    assert "deletes [crewai]" not in out


def test_an_unknown_verdict_is_a_usage_error_not_a_stack_trace():
    with pytest.raises(SystemExit) as caught:
        main(["--state", "nope", BRISTLES])
    assert caught.value.code == 2


def test_the_tail_line_counts_what_was_scanned_not_what_was_printed(capsys):
    _, out = run(capsys, FIXTURES)
    tail = out.strip().splitlines()[-1]
    assert tail.startswith("scanned 4 files -> ")
    assert "lost=23 crash=3 wrapped=2" in tail, tail
    assert "in 3 files" in tail, tail


def test_the_tail_line_adds_up_when_a_state_is_hidden(capsys):
    """`16 findings (lost=14 crash=2 wrapped=1)` is a claim about arithmetic, so make it true.

    The headline is what this run prints, the parenthetical is the whole scan; a reader who adds the
    second and does not get the first has to be told a state was filtered out, not left to suspect a
    miscount -- in a tool whose job is to be trusted by a maintainer at a glance.
    """
    tail = run(capsys, BRISTLES)[1].strip().splitlines()[-1]
    counts = [int(v) for v in re.findall(r"(?:lost|crash|wrapped)=(\d+)", tail)]
    hidden = re.search(r"(\d+) more not selected by --state", tail)
    shown = int(re.search(r"-> (\d+) findings", tail).group(1))
    assert hidden and shown + int(hidden.group(1)) == sum(counts), tail
    assert "not selected" not in run(capsys, BRISTLES, "--state", "all")[1]


def test_max_caps_the_printed_findings_without_lying_about_the_total(capsys):
    _, out = run(capsys, FIXTURES, "--max", "3")
    assert out.count("deletes [") == 3
    assert "lost=23" in out


def test_state_selects_the_verdicts_that_are_reported(capsys):
    code, out = run(capsys, BRISTLES, "--state", "crash")
    assert code == 1
    assert "raises on an unmatched closing tag" in out
    assert "[crewai]" not in out
    assert "re-folds" not in out


def test_wrapped_is_quiet_until_asked_for(capsys):
    assert "re-folds" not in run(capsys, BRISTLES)[1]
    assert "re-folds" in run(capsys, BRISTLES, "--state", "wrapped")[1]


def test_a_clean_tree_exits_zero(capsys):
    code, out = run(capsys, os.path.join(FIXTURES, "clean.py"))
    assert code == 0
    assert "scanned 1 files -> 0 findings" in out


def test_json_is_machine_readable_and_carries_the_summary(capsys):
    _, out = run(capsys, BRISTLES, "--json")
    doc = json.loads(out)
    assert doc["summary"] == {"lost": 14, "crash": 2, "wrapped": 1, "files": 1, "scanned": 1}
    assert {f["state"] for f in doc["findings"]} == {"lost", "crash"}   # default states
    every = json.loads(run(capsys, BRISTLES, "--json", "--state", "all")[1])
    assert {f["state"] for f in every["findings"]} == {"lost", "crash", "wrapped"}
    hit = [f for f in doc["findings"] if f["token"] == "[ui]"][0]
    assert hit["stderr"] is True and hit["token"] == "[ui]"
    assert json.dumps(doc)                                    # serializable end to end


def test_json_reports_only_the_selected_states(capsys):
    doc = json.loads(run(capsys, BRISTLES, "--json", "--state", "crash")[1])
    assert [f["state"] for f in doc["findings"]] == ["crash", "crash"]
    assert doc["summary"]["lost"] == 14                        # the summary counts everything found


def test_explain_prints_the_rule_not_a_scan(capsys):
    code, out = run(capsys, "--explain")
    assert code == 0
    assert "ui=lost" in out and "ui=escaped" in out and "ui=crash" in out
    assert "bold=styled" in out
    assert "raises: closing tag" in out
    assert "'[Errno 2]'" in out and "-> nothing" in out
    assert "scanned" not in out


def test_multiple_paths_are_scanned_together(capsys):
    _, out = run(capsys, BRISTLES, os.path.join(FIXTURES, "clean.py"))
    assert "scanned 2 files" in out
    assert out.strip().splitlines()[-1].endswith("in 1 files")


def test_a_directory_that_does_not_exist_is_silent_not_fatal(capsys):
    assert run(capsys, os.path.join(FIXTURES, "nope"))[0] == 0


def test_a_non_ascii_message_survives_a_chinese_windows_console(tmp_path):
    """The report is ASCII, but the scanned text is not, and cp936 has no U+2705."""
    src = tmp_path / "cli.py"
    src.write_text("from rich import print\nprint('done \u2705 [ui] caf\u00e9')", encoding="utf-8")
    env = dict(os.environ, PYTHONIOENCODING="gbk", PYTHONPATH=os.path.join(ROOT, "src"))
    proc = subprocess.run([sys.executable, "-m", "rich_eaten_brackets", str(src)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    assert proc.returncode == 1, proc.stderr
    assert "deletes [ui]" in proc.stdout
    assert "Traceback" not in proc.stderr, proc.stderr


def test_the_readme_sample_still_matches_a_real_run(capsys):
    """The README quotes a run; a doc that drifts from the tool is the defect this tool exists to catch."""
    block = os.path.join(ROOT, "README.md")
    with open(block, encoding="utf-8") as fh:
        text = fh.read()
    marker = "$ rich-eaten-brackets tests/fixtures/bristles.py\n"
    assert marker in text, "the README's sample command line changed shape"
    quoted = text.split(marker, 1)[1].split("```", 1)[0].splitlines()
    code, out = run(capsys, BRISTLES)
    assert code == 1
    for line in quoted:
        if not line.strip():
            continue
        # the README prints the tree-relative path; a test run's cwd may not be the tree root
        needle = line.rsplit("bristles.py", 1)[-1] if "bristles.py" in line else line
        assert needle in out, f"README line no longer in the live report: {line!r}"
