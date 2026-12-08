"""Which escaped brackets does a project's own guard test actually watch?

A bracket fix is usually landed with a test that lists the literals it protects
(``assert "praisonai\\\\[api]" in hint``). That shape holds only as long as nobody prints a new
one: upstream PraisonAI carries 26 escaped install hints whose merged guard test names only
five extras, so a hint printed under a sixth name passes that suite with the bracket gone.
This module answers, without running anything, how each escaped site is watched, so a project can
tell a rule-shaped test (render the string, require the bracket to survive) from a name-shaped one
that only covers the day it was written.

Three verdicts, strongest first: ``guarded`` (some test asserts on a copy of this exact message),
``named`` (a test writes the bracket name but nothing this wide is asserted), ``blind`` (neither).
``guarded`` has to expand the f-strings a guard table is built from: a real suite writes
``f'pip install "proj-frameworks[{extra}]"' for extra in ("crewai", "autogen")`` and names the
bracket in neither string, so counting only bracket-shaped constants calls every one of those sites
a blind spot the suite covers.

Read-only: nothing here mutates the tree it inspects.
"""

import ast
import io
import os
import warnings

from . import binding, grammar
from .scan import python_files

# The weaker of the two signals, kept for the case where a test writes a bracket name but never
# asserts on the message around it: same shapes the scan uses, applied to test sources.
TEST_MARKERS = ("test", "tests")


def _parse(path):
    try:
        source = io.open(path, encoding="utf-8").read()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.parse(source)
    except (SyntaxError, UnicodeDecodeError, OSError):
        return None


def _is_test(path, root):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    parts = [p.lower() for p in rel.split("/")[:-1]]
    stem = rel.rsplit("/", 1)[-1].lower()
    return any(marker in parts for marker in TEST_MARKERS) or stem.startswith(TEST_MARKERS)


def escaped_sites(root):
    """Every ``\\[name]`` inside a markup sink under ``root``: the sites an escape protects.

    Only sink arguments are looked at, because an escaped bracket in a docstring or a regex is not
    a markup site and its backslash carries no meaning there.
    """
    sites = []
    for path in python_files(root):
        tree = _parse(path)
        if tree is None:
            continue
        for lineno, call, sink, _scope in binding.sinks(tree):
            kind, text, mask = binding.message_of(call)
            if kind == "dynamic" or not text:
                continue
            for _span, name, escaped in grammar.tokens(text):
                if escaped and not name.startswith("/"):
                    sites.append({"path": path, "line": lineno, "sink": sink, "name": name,
                                  "text": text})
    return sites


def asserted_names(root):
    """Bracket names a test file writes out literally, escaped or not, closers included."""
    names = set()
    for path in python_files(root):
        if not _is_test(path, root):
            continue
        tree = _parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for _span, name, _escaped in grammar.tokens(node.value):
                    names.add(name)
                    names.add(name.lstrip("/"))
    return names


def test_files(root):
    return [p for p in python_files(root) if _is_test(p, root)]


# A guard table is usually short, but a project can carry a comprehension over a long list; the cap
# keeps the product bounded so the audit stays cheap and never hangs on a generated fixture.
MAX_LITERALS = 20000


def _candidate_bindings(tree):
    """name -> the strings a loop or comprehension iterates over it, for f-string hole expansion.

    ``f'pip install "proj-frameworks[{extra}]"' for extra in ("crewai", "autogen")`` is how a real
    merged guard builds its table. The bracket name is in neither string on its own, so a
    bracket-shaped scan of test constants misses every one of them.
    """
    binds = {}

    def record(target, iterable):
        if not isinstance(target, ast.Name):
            return
        elts = iterable.elts if isinstance(iterable, (ast.Tuple, ast.List)) else ()
        vals = [e.value for e in elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        if vals:
            binds.setdefault(target.id, set()).update(vals)

    for node in ast.walk(tree):
        if isinstance(node, ast.comprehension):
            record(node.target, node.iter)
        elif isinstance(node, ast.For):
            record(node.target, node.iter)
    return binds


def _expand(node, binds):
    """Every literal a JoinedStr can stand for, using only the candidates the file itself lists."""
    parts = []
    for value in node.values:
        if isinstance(value, ast.Constant):
            parts.append([str(value.value)])
            continue
        if not isinstance(value, ast.FormattedValue):
            return []
        expr = value.value
        if isinstance(expr, ast.Name) and expr.id in binds:
            parts.append(sorted(binds[expr.id]))
        elif isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            parts.append([expr.value])
        else:
            return []  # a hole the audit cannot pin: the guard is not a static table
    out = []
    combos = [""]
    for group in parts:
        combos = [c + g for c in combos for g in group]
        if len(combos) > MAX_LITERALS:
            return []
    return combos


def _hole_parts(tree):
    """id()s of the literal fragments inside an f-string.

    They are never assertions on their own: ``f"pip install 'proj[{extra}]'"`` carries the fragment
    ``pip install 'proj[``, which is a substring of every install hint in the project. Counting the
    fragments would report every site guarded, which is the wrong way to be wrong.
    """
    parts = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            parts.update(id(child) for child in ast.walk(node))
    return parts


def guard_literals(root):
    """Copy the test corpus asserts on, mapped to the files that write it.

    String constants plus the f-strings built from the file's own tables. The file attribution is
    what separates a message the suite guards *here* from an identical copy it happens to assert on
    in another module.
    """
    owners = {}
    for path in python_files(root):
        if not _is_test(path, root):
            continue
        tree = _parse(path)
        if tree is None:
            continue
        binds = _candidate_bindings(tree)
        holes = _hole_parts(tree)
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and id(node) not in holes:
                if isinstance(node.value, str) and "[" in node.value and len(node.value) >= 6:
                    found.add(node.value)
            elif isinstance(node, ast.JoinedStr):
                for lit in _expand(node, binds):
                    if "[" in lit and len(lit) >= 6:
                        found.add(lit)
        for lit in found:
            owners.setdefault(lit, set()).add(path)
    return owners


def test_mentions(root):
    """Every string constant each test file writes, joined -- the module paths its table names."""
    mentions = {}
    for path in python_files(root):
        if not _is_test(path, root):
            continue
        tree = _parse(path)
        if tree is None:
            continue
        mentions[path] = "\n".join(
            node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str))
    return mentions


def file_keys(path, root):
    """Spellings a test could plausibly use to name the module it guards."""
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    parts = rel.split("/")
    keys = {rel, parts[-1], "/".join(parts[-2:])}
    if "src" in parts:
        tail = "/".join(parts[parts.index("src") + 1:])
        if tail:
            keys.add(tail)
    return {k for k in keys if k}


def guarded_by(site, literals):
    """The guard literals whose copy this message contains, escaped or not."""
    text = site["text"]
    plain = text.replace("\\[", "[")
    return [lit for lit in literals if lit in text or lit in plain]


def verdict(site, asserted, literals):
    """How well the test corpus watches one escaped site.

    ``guarded`` means some test asserts on a copy of the printed message, which is the only verdict
    that survives a refactor; ``named`` means the bracket's name appears inside brackets in a test
    but no assertion covers this message; ``blind`` means neither.
    """
    if guarded_by(site, literals):
        return "guarded"
    if site["name"] in asserted or site["name"].lstrip("/") in asserted:
        return "named"
    return "blind"


def audit(root):
    """Sites, watched names, and the three-level verdict for each site."""
    sites = escaped_sites(root)
    asserted = asserted_names(root)
    literals = guard_literals(root)
    mentions = test_mentions(root)
    in_place = 0
    for site in sites:
        site["verdict"] = verdict(site, asserted, literals)
        site["guarded_by"] = guarded_by(site, literals) if site["verdict"] == "guarded" else []
        keys = file_keys(site["path"], root)
        owners = {f for lit in site["guarded_by"] for f in literals.get(lit, ())}
        site["in_place"] = any(any(k in mentions.get(f, "") for k in keys) for f in owners)
        in_place += bool(site["in_place"])
    blind_sites = [s for s in sites if s["verdict"] == "blind"]
    return {"root": root, "sites": sites, "asserted": sorted(asserted),
            "test_files": len(test_files(root)), "guard_literals": len(literals),
            "guarded": sum(1 for s in sites if s["verdict"] == "guarded"),
            "guarded_in_place": in_place,
            "named": sum(1 for s in sites if s["verdict"] == "named"),
            "blind": blind_sites}
