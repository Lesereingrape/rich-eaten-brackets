"""Find the square brackets Rich deletes before the user sees them.

A CLI that does ``from rich import print`` has swapped the builtin for a markup parser.
Rich then removes every ``[a-z#/@...]`` group it finds -- whether or not the name is a real
style -- so the pip extra in ``pip install "pkg[ui]"``, the menu key in ``[y] Yes`` and the
``[metrics-json]`` marker a script greps for all vanish at the terminal, in a pipe, and in a
log file. This tool reports those literals, the ones that raise ``MarkupError`` instead, and
hints that get re-folded at 80 columns.
"""

from .grammar import classify, parses_as_style, render, render_error, tokens
from .blind import asserted_names, audit as blind_audit, escaped_sites
from .scan import python_files, scan_file, scan_tree

__all__ = ["scan_tree", "scan_file", "python_files", "escaped_sites",
           "asserted_names", "blind_audit", "classify", "tokens", "render",
           "render_error", "parses_as_style", "__version__"]

__version__ = "0.2.3"
