"""Which escaped brackets does a project's own guard test actually watch?

A bracket fix is usually landed with a test that lists the literals it protects
(``assert "praisonai\\\\[api]" in hint``). That shape holds only as long as nobody prints a new
one: upstream PraisonAI carries 26 escaped install hints whose merged guard test names only
five extras, so a hint printed under a sixth name passes that suite with the bracket gone.
This module answers, without running anything, which escaped sites no test mentions, so a
project can tell a rule-shaped test (render the string, require the bracket to survive) from
a name-shaped one that only covers the day it was written.

Read-only: nothing here mutates the tree it inspects.
"""

import ast
import io
import os
import warnings

from . import binding, grammar
from .scan import python_files

# Same shapes the scan uses, applied to test sources: a name only counts as watched if some string
# in the test corpus contains the bracket itself, escaped or not.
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
                    sites.append({"path": path, "line": lineno, "sink": sink, "name": name})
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


def audit(root):
    """Sites, watched names, and the sites no test watches."""
    sites = escaped_sites(root)
    asserted = asserted_names(root)
    blind = [s for s in sites if s["name"] not in asserted]
    return {"root": root, "sites": sites, "asserted": sorted(asserted),
            "test_files": len(test_files(root)), "blind": blind}
