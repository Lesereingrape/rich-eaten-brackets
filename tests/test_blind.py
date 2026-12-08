"""Tests for the blind-spot audit: a name-shaped guard, and what it cannot see.

The scenario is the one measured on a real project: a suite that lists the escaped literals it
protects. Adding an escaped bracket nobody listed must show up as unwatched, and a suite that names
nothing at all must say so rather than reporting zero findings (which would read as "fully covered").
"""

import os

from rich_eaten_brackets import blind

SRC = '''"""Hints the CLI prints."""
from rich import print


def hint(which):
    print("pip install 'proj\\\\[api]'")
    print("pip install 'proj\\\\[ui]'")
    print("pip install 'proj\\\\[new]'")
    print("pip install 'proj[lost]'")
    return which
'''

GUARD_LISTED = '''def test_hints_keep_their_extras():
    assert "proj\\\\[api]" in hint("a")
    assert "proj\\\\[ui]" in hint("b")
    assert "proj\\\\[new]" in hint("c")
'''

GUARD_NAMELESS = '''def test_every_hint_survives_rendering():
    from rich.console import Console
    from io import StringIO
    out = StringIO()
    Console(file=out).print(hint("a"))
    assert "[" in out.getvalue()
'''

RULELESS_SRC = '''def plain():
    x = "a regex-ish [api] lives in a non-sink string"
    return print(x)
'''


def _repo(tmp_path, guard):
    os.makedirs(os.path.join(str(tmp_path), "proj"), exist_ok=True)
    os.makedirs(os.path.join(str(tmp_path), "tests"), exist_ok=True)
    with open(os.path.join(str(tmp_path), "proj", "hints.py"), "w", encoding="utf-8") as fh:
        fh.write(SRC)
    with open(os.path.join(str(tmp_path), "tests", "test_guard.py"), "w", encoding="utf-8") as fh:
        fh.write(guard)
    return str(tmp_path)


def test_escaped_sites_are_found_only_in_markup_sinks(tmp_path):
    root = _repo(tmp_path, GUARD_LISTED)
    names = sorted(s["name"] for s in blind.escaped_sites(root))
    assert names == ["api", "new", "ui"], names


def test_a_listed_guard_watches_every_site_it_names(tmp_path):
    report = blind.audit(_repo(tmp_path, GUARD_LISTED))
    assert report["blind"] == []
    assert {"api", "ui", "new"}.issubset(set(report["asserted"]))


def test_an_unlisted_escaped_site_is_the_blind_spot(tmp_path):
    root = _repo(tmp_path, GUARD_LISTED.replace('"proj\\\\[new]"', '"something else"'))
    report = blind.audit(root)
    assert [s["name"] for s in report["blind"]] == ["new"], report["blind"]
    assert report["sites"] and report["test_files"] == 1


def test_a_rule_shaped_guard_names_no_literal_and_says_so(tmp_path):
    report = blind.audit(_repo(tmp_path, GUARD_NAMELESS))
    assert report["asserted"] == []
    assert sorted(s["name"] for s in report["blind"]) == ["api", "new", "ui"]


def test_a_bare_bracket_in_a_non_sink_string_is_not_an_escaped_site(tmp_path):
    os.makedirs(os.path.join(str(tmp_path), "pkg"), exist_ok=True)
    with open(os.path.join(str(tmp_path), "pkg", "m.py"), "w", encoding="utf-8") as fh:
        fh.write(RULELESS_SRC)
    assert blind.escaped_sites(str(tmp_path)) == []


def test_cli_reports_the_blind_site_and_exits_nonzero(tmp_path, capsys):
    from rich_eaten_brackets.__main__ import main
    root = _repo(tmp_path, GUARD_LISTED.replace('"proj\\\\[new]"', '"something else"'))
    code = main(["--blind", root])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "3 escaped sites" in out and "1 test files" in out
    assert "unwatched proj/hints.py" in out and "escapes [new]" in out


def test_cli_says_so_when_a_guard_names_nothing(tmp_path, capsys):
    from rich_eaten_brackets.__main__ import main
    code = main(["--blind", _repo(tmp_path, GUARD_NAMELESS)])
    out = capsys.readouterr().out
    assert code == 1 and "names they name: (none)" in out


def test_cli_is_clean_when_every_site_is_listed(tmp_path, capsys):
    from rich_eaten_brackets.__main__ import main
    code = main(["--blind", _repo(tmp_path, GUARD_LISTED)])
    out = capsys.readouterr().out
    assert code == 0 and "every escaped name appears in the test corpus" in out

