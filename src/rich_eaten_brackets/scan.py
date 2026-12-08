"""Walk a tree, find the literals Rich is going to damage."""

import ast
import io
import os
import warnings

from . import binding, grammar

SKIP_DIRS = {".git", ".hg", ".tox", ".venv", "venv", "node_modules", "build", "dist",
             "__pycache__", ".mypy_cache", ".pytest_cache", "site-packages", ".eggs"}


def python_files(root):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for name in sorted(filenames):
            if name.endswith(".py"):
                yield os.path.join(dirpath, name)


def _display(text, mask):
    """The message with f-string holes written as ``{...}`` instead of the scan filler."""
    out, i = [], 0
    while i < len(text):
        if mask[i]:
            while i < len(text) and mask[i]:
                i += 1
            out.append("{...}")
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _display_away(rendered):
    """Undo the filler in rendered text: it can only appear where the source had a hole."""
    from .binding import HOLE_FILLER
    return rendered.replace(HOLE_FILLER, "{...}")


def _snippet(text, mask, span, width=60):
    """The whole source line the token sits on, so the report never cuts a word in half."""
    line_start = text.rfind("\n", 0, span[0]) + 1
    line_end = text.find("\n", span[1])
    line_end = len(text) if line_end < 0 else line_end
    shown = _display(text, mask)[line_start:line_end].strip()
    return shown[:width] + "..." if len(shown) > width else shown


def markup_vocabulary(tree):
    """Names this file opens *and* closes as a pair, anywhere: its own style vocabulary.

    ``[thinking]Assessing issue`` on one line is the author's markup when the same file writes
    ``[thinking]...[/thinking]`` on the next. A theme style name is invisible to a static scan, so
    this is how the intent gets recovered without guessing at the name itself.
    """
    vocab = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            vocab.update(grammar.closers(node.value))
    return vocab


def scan_file(path):
    """Findings for one file: literal brackets Rich deletes, and closers that crash it."""
    try:
        source = io.open(path, encoding="utf-8").read()
        with warnings.catch_warnings():
            # a scanned file's own invalid escape sequences are not this tool's business, and
            # spewing them makes a sweep of 500 files unreadable
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(source)
    except (SyntaxError, UnicodeDecodeError, OSError):
        return []
    vocabulary = markup_vocabulary(tree)
    findings = []
    for lineno, call, sink, scope in binding.sinks(tree):
        kind, text, mask = binding.message_of(call)
        if kind == "dynamic" or not text:
            continue
        verdicts, error = grammar.classify(text, vocabulary)
        if error:
            # One finding per call: the message cannot be printed at all. But when a closer
            # contains an f-string hole, the opener it needs may be interpolated too, so the
            # crash is not knowable from the source and is not reported.
            if not any(v["name"].startswith("/") and any(mask[i] for i in range(*v["span"]))
                       for v in verdicts):
                findings.append({
                    "path": path, "line": lineno, "sink": sink, "token": None, "state": "crash",
                    "before": _display(text, mask) if kind == "literal" else None, "after": "",
                    "stderr": binding.is_stderr(call), "literal": kind == "literal",
                    "why": error, "source": _display(text, mask)[:60].replace("\n", "\\n"),
                })
            continue
        for verdict in verdicts:
            span = verdict["span"]
            if any(mask[i] for i in range(*span)):
                continue  # the token straddles an f-string hole: not a static literal
            if verdict["state"] != "lost":
                continue
            findings.append({
                "path": path,
                "line": lineno,
                "before": _display(text, mask) if kind == "literal" else None,
                "after": _display_away(grammar.render(text)),
                "sink": sink,
                "token": f"[{verdict['name']}]",
                "state": verdict["state"],
                "stderr": binding.is_stderr(call),
                "literal": kind == "literal",
                "why": "Rich deletes the tag: "
                       + ("the name is a style, but a space stands between it and its text, so this "
                          "is the key a menu is asking for (a name this short is not a style spec)"
                          if grammar.parses_as_style(verdict["name"])
                          else "the name parses as no style and this file never closes it")
                       + ", and the reader loses the text",
                "source": _snippet(text, mask, span),
            })
        if kind == "literal":
            folded = grammar.render(text, width=80, soft_wrap=False)
            if len(folded.rstrip("\n").split("\n")) > text.count("\n") + 1:
                findings.append({
                    "path": path, "line": lineno, "sink": sink, "token": None,
                    "state": "wrapped", "stderr": binding.is_stderr(call), "literal": True,
                    "why": "rich.print has no soft_wrap, so a redirected copy of this "
                           "message re-folds at 80 columns",
                    "source": _display(text, mask)[:60].replace("\n", "\\n"),
                })
    return findings


def scan_tree(root):
    out = []
    for path in python_files(root):
        out.extend(scan_file(path))
    return out


def summarize(findings, scanned=0):
    counts = {}
    for f in findings:
        counts[f["state"]] = counts.get(f["state"], 0) + 1
    counts["files"] = len({f["path"] for f in findings})
    counts["scanned"] = scanned
    return counts
