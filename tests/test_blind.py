"""Tests for the blind-spot audit: a name-shaped guard, and what it cannot see.

The scenario is the one measured on a real project: a suite that lists the escaped literals it
protects. Adding an escaped bracket nobody listed must show up as unwatched, and a suite that names
nothing at all must say so rather than reporting zero findings (which would read as "fully covered").
The list is often assembled by an f-string over a tuple of names, which the audit has to expand --
and an f-string whose table it cannot see must stay a blind spot, not be guessed.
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
    assert code == 0 and "covered by a test assertion" in out, out


# --- the three verdicts -------------------------------------------------------------
# Upstream's merged guard builds its table with an f-string over a tuple of bare names, so no test
# constant ever writes "[autogen]". A bracket-shaped scan calls all of those sites blind; they are
# not, and a rule that guesses the hole instead would call blind sites covered.
FRAMEWORK_SRC = r'''"""Framework hints."""
from rich import print


def hints():
    print("pip install 'proj\\[crewai]'")
    print("pip install 'proj\\[autogen]'")
    print("pip install 'proj\\[crewai,autogen]'")
'''

GUARD_FSTRING_TABLE = r'''def test_framework_hints_survive():
    for extra in ("crewai", "autogen"):
        literal = f"pip install 'proj[{extra}]'"
        assert literal in render(literal)
'''

GUARD_FSTRING_DYNAMIC = r'''def test_framework_hints_survive(extras):
    for extra in extras:
        literal = f"pip install 'proj[{extra}]'"
        assert literal in render(literal)
'''

# The shape merged upstream: a generator expression builds the parametrize table.
GUARD_FSTRING_GEN = r'''LITERALS = [
    f"pip install 'proj[{extra}]'"
    for extra in ("crewai", "autogen")
]


def test_framework_hints_survive():
    for literal in LITERALS:
        assert literal in render(literal)
'''

GUARD_BRACKET_ONLY = r'''def test_names_appear():
    assert "[api]" in cfg
    assert "[ui]" in cfg
    assert "[new]" in cfg
'''


def _fw_repo(tmp_path, guard):
    os.makedirs(os.path.join(str(tmp_path), "proj"), exist_ok=True)
    os.makedirs(os.path.join(str(tmp_path), "tests"), exist_ok=True)
    with open(os.path.join(str(tmp_path), "proj", "hints.py"), "w", encoding="utf-8") as fh:
        fh.write(FRAMEWORK_SRC)
    with open(os.path.join(str(tmp_path), "tests", "test_guard.py"), "w", encoding="utf-8") as fh:
        fh.write(guard)
    return str(tmp_path)


def test_a_guard_table_built_by_an_f_string_watches_the_sites(tmp_path):
    report = blind.audit(_fw_repo(tmp_path, GUARD_FSTRING_TABLE))
    assert sorted(s["name"] for s in report["blind"]) == ["crewai,autogen"], report["blind"]
    assert report["guarded"] == 2, report["sites"]
    # the names themselves never appear inside brackets in the test corpus, which is exactly the
    # shape the bracket-only rule misread as three blind spots.
    assert not {"crewai", "autogen"} & set(report["asserted"])


def test_an_f_string_hole_without_a_static_table_is_not_guessed(tmp_path):
    report = blind.audit(_fw_repo(tmp_path, GUARD_FSTRING_DYNAMIC))
    assert sorted(s["name"] for s in report["blind"]) == ["autogen", "crewai", "crewai,autogen"]
    assert report["guarded"] == 0


def test_a_generator_built_guard_table_watches_the_same_sites(tmp_path):
    report = blind.audit(_fw_repo(tmp_path, GUARD_FSTRING_GEN))
    assert report["guarded"] == 2, report["sites"]
    assert sorted(s["name"] for s in report["blind"]) == ["crewai,autogen"], report["blind"]


def test_a_copy_guarded_only_in_another_file_is_not_in_place(tmp_path):
    """Same printed string in two modules, a table that names one of them.

    Counting that as coverage of both is how a suite drifts: deleting the escape in the unnamed
    module keeps the suite green. The audit still calls it guarded (the copy is asserted
    somewhere) but says plainly that no test names this file.
    """
    twin = '"""Hints."""\nfrom rich import print\n\n\ndef hint():\n' \
           '    print("pip install \'proj\\\\[autogen]\'")\n'
    guard = '''def test_autogen_hint_survives():
    module = "proj/hints.py"
    for extra in ("autogen",):
        literal = f"pip install 'proj[{extra}]'"
        assert literal in render(literal)
'''
    os.makedirs(os.path.join(str(tmp_path), "proj"), exist_ok=True)
    os.makedirs(os.path.join(str(tmp_path), "tests"), exist_ok=True)
    for stem in ("hints.py", "other.py"):
        with open(os.path.join(str(tmp_path), "proj", stem), "w", encoding="utf-8") as fh:
            fh.write(twin)
    with open(os.path.join(str(tmp_path), "tests", "test_guard.py"), "w", encoding="utf-8") as fh:
        fh.write(guard)
    report = blind.audit(str(tmp_path))
    by_file = {os.path.basename(s["path"]): s for s in report["sites"]}
    assert sorted(by_file) == ["hints.py", "other.py"], sorted(by_file)
    assert {s["verdict"] for s in report["sites"]} == {"guarded"}
    assert by_file["hints.py"]["in_place"] is True
    assert by_file["other.py"]["in_place"] is False
    assert report["guarded_in_place"] == 1


def test_a_name_without_an_assertion_on_the_message_is_only_named(tmp_path):
    report = blind.audit(_repo(tmp_path, GUARD_BRACKET_ONLY))
    assert {s["verdict"] for s in report["sites"]} == {"named"}, report["sites"]
    assert report["guarded"] == 0 and report["blind"] == []


def test_a_too_short_constant_cannot_pass_for_a_guard(tmp_path):
    # "[" alone is a real string constant in every suite; matching it would silence the audit.
    report = blind.audit(_repo(tmp_path, 'def test_anything():\n    assert "[" in out\n'))
    assert report["guarded"] == 0
    assert sorted(s["name"] for s in report["blind"]) == ["api", "new", "ui"]


