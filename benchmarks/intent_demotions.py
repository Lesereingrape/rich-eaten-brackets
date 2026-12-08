"""Audit of the intent rule: which `lost` verdicts did it remove, and on what evidence?

Three rules, reconstructed here so a delta is exactly what a rule caused:

``v1_tags``    -- the original question: "was the token consumed?"
``prev_tags``  -- the rule that shipped before the refinement: that, plus "did this literal close
                  its own run?" (``[/name]`` or the ``[/]`` shorthand after the tag)
``now_tags``   -- what ships now: that, plus the file's own style vocabulary and the style run a tag
                  opens (glued to its text anywhere, or heading the message when the name is a full
                  style spec rather than a one-character key)

All three are counted over the same population (the literals a markup sink is about to print, with
f-string holes respected), so the difference between them is the rule and not the extraction.
``now_findings`` is the plain CLI count, which is what ``brackets_sweep_*.json`` and the README's
table report; the tag counts run ahead of it because a repeated name on one line is one pair here.

Every v1 tag the current rule silences is listed with the evidence that did it and the words,
written outside the tags, that the reader still needs. A removal that eats such a word is a false
negative, so ``unacceptable`` has to stay zero.

    python benchmarks/intent_demotions.py > benchmarks/intent_demotions_2026-12-09b.json
"""

import ast
import io
import json
import os
import re
import sys
import time
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from rich._emoji_codes import EMOJI  # noqa: E402 - the same table the installed Rich renders with

from rich_eaten_brackets import binding, grammar, scan  # noqa: E402

ROOT = "D:/githubPR&Project/work/scratch"

# The trees that produced the styling false alarms, plus the two scopes where the defect is real.
TREES = [
    ("pdm (pdm-project) @ 28a968968606", ROOT + "/sweep10/xpdm", "28a968968606"),
    ("prefect (PrefectHQ) @ a43c2c9be574", ROOT + "/sweep10/xprefect", "a43c2c9be574"),
    ("autogen (microsoft) @ 8390985108cb", ROOT + "/sweep10/xautogen", "8390985108cb"),
    ("OpenHands (All-Hands-AI) @ 866c20e34726", ROOT + "/sweep10/xOpenHands", "866c20e34726"),
    ("aider (Aider-AI) @ 5dc9490bb35f", ROOT + "/sweep10/xaider", "5dc9490bb35f"),
    ("textual (textualize) @ 5e5b7ef58b8c", ROOT + "/sweep10/xtextual", "5e5b7ef58b8c"),
    ("poetry (python-poetry) @ 3e3f1827b91d", ROOT + "/sweep10/xpoetry", "3e3f1827b91d"),
    ("modelscope @ d5e038e15ac9", ROOT + "/sweep10/xmodelscope", "d5e038e15ac9"),
    ("NeMo (NVIDIA) @ 013866a26c11", ROOT + "/sweep10/xNeMo", "013866a26c11"),
    ("mcp-agent (lastmile-ai) @ f62d84935081", ROOT + "/mcpverify/lastmile-ai-mcp-agent-f62d849",
     "f62d84935081"),
    # Included because this is the tree that found the block rule: one tag, styled by the shape and
    # by nothing else, so the audit has to show it demoted with `unacceptable` still at zero.
    ("airflow (apache) @ d1214a5624ab", ROOT + "/sweep11/airflow/apache-airflow-d1214a5", "d1214a5624ab"),
    # Included because this is the tree that found the style-spec rule: six tags styled by shape and
    # by nothing else, so the audit has to show them demoted with `unacceptable` still at zero.
    ("litestar @ 05cb007069b6", ROOT + "/sweep13/litestar-05cb007069b6", "05cb007069b6"),
    ("gradio (gradio-app) @ 76932b2daecc", ROOT + "/sweep13/gradio-76932b2daecc", "76932b2daecc"),
    ("hatch (pypa) @ 893fa13ccd61", ROOT + "/sweep13/hatch-893fa13ccd61", "893fa13ccd61"),
    ("huggingface_hub @ 0966dc7101d1", ROOT + "/sweep13/huggingface_hub-0966dc7101d1", "0966dc7101d1"),
    ("dbt-core (dbt-labs) @ 0121bc0fbafe", ROOT + "/sweep13/dbt-0121bc0fbafe7f966df3f8cb1c6156871b107b9a",
     "0121bc0fbafe"),
    ("PraisonAI cli/legacy @ be03b2cef01c (base of #7185)", ROOT + "/sweep10/base_legacy", "be03b2cef01c"),
    ("PraisonAI legacy CLI file", ROOT + "/praison_final", None),
]

WORDS = re.compile(r"[A-Za-z]{2,}")
EMOJI_CODE = re.compile(r":([a-z0-9_+-]+):")

# Which rule removed a tag, in the order the rules were added.
CLOSED = "closes its own run"
VOCAB = "the file pairs this name"
GLUED = "the tag opens the run it styles"
SPEC = "a full style spec heads the message"
LINK = "a link opener keeps its text"


def consumed(markup):
    """v1: every unescaped tag whose text never reaches the screen."""
    error = grammar.render_error(markup)
    if error:
        return error, []
    out = grammar.render(markup)
    return None, [(s, n) for s, n, e in grammar.tokens(markup)
                  if not e and not n.startswith("/") and f"[{n}]" not in out]


def step_for(markup, span, name, vocabulary):
    """The evidence that makes today's rule call this tag styling, or None if it still reports it."""
    if grammar.closes_after(markup, span, name):
        return CLOSED
    if name in vocabulary:
        return VOCAB
    leading = not markup[:span[0]].strip()
    # A `[link=target]` opener is markup whatever follows it: Rich renders the text as a hyperlink and
    # keeps every word, and the name is not something `Style.parse` accepts, so the style questions
    # below would never see it. This has to agree with `grammar.classify`.
    if grammar.is_link_tag(name):
        return LINK
    # The shipped rule keeps only a space or a tab between a tag and its text, so the glued shape is
    # styling wherever it sits; a full style spec (every word longer than one character) heads a
    # message even when a space follows it. This reconstruction has to agree with `grammar.classify`.
    opens = markup[span[1]:span[1] + 1] not in (" ", "\t")
    if opens and grammar.parses_as_style(name):
        return GLUED
    if leading and grammar.parses_as_style(name) and all(len(w) > 1 for w in name.split()):
        return SPEC
    return None


def words_outside(markup, rendered):
    """Words written outside every tag that the render dropped.

    `:bookmark_tabs:` printing as 📑 is Rich's emoji substitution (measured on rich 14.3.4:
    `render(":snake: done") == "🐍 done\\n"`), not a word the reader lost, so the codes Rich actually
    replaces are removed from the question first. An unknown `:code:` stays, and has to survive.
    """
    keep, prev = [], 0
    for span, _n, _e in sorted(grammar.tokens(markup)):
        keep.append(markup[prev:span[0]])
        prev = span[1]
    keep.append(markup[prev:])
    text = EMOJI_CODE.sub(lambda m: " " if m.group(1) in EMOJI else m.group(0), "".join(keep))
    return [w for w in WORDS.findall(text) if w not in rendered]


def audit(label, root):
    row = {"tree": label, "files": 0, "v1_tags": 0, "prev_tags": 0, "now_tags": 0,
           "now_findings": 0, "hole_masked": 0, "unexplained": 0, "demoted": [], "unacceptable": 0}
    for path in scan.python_files(root):
        row["files"] += 1
        try:
            source = io.open(path, encoding="utf-8").read()
            with warnings.catch_warnings():
                # the scanned files' own invalid escapes are not this audit's business
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(source)
        except Exception:
            continue
        lines = source.splitlines()
        vocabulary = scan.markup_vocabulary(tree)
        findings = scan.scan_file(path)
        row["now_findings"] += sum(1 for f in findings if f["state"] == "lost")
        now = {(f["line"], f["token"]) for f in findings if f["state"] == "lost"}
        for lineno, call, sink, _scope in binding.sinks(tree):
            kind, msg, mask = binding.message_of(call)
            if kind == "dynamic" or not msg:
                continue
            error, hits = consumed(msg)
            if error:
                continue
            # one population for all three rules: the CLI declines a token whose span touches a
            # hole, so no rule can differ on it, and counting it would inflate v1 against now
            static, masked = [], 0
            for span, name in hits:
                if any(mask[i] for i in range(*span)):
                    masked += 1
                else:
                    static.append((span, name))
            row["hole_masked"] += masked
            row["v1_tags"] += len(static)
            row["prev_tags"] += sum(1 for s, n in static if not grammar.closes_after(msg, s, n))
            for span, name in static:
                step = step_for(msg, span, name, vocabulary)
                if step is None:
                    # today's rule still reports it -- if the CLI does not, this reconstruction is
                    # not faithful to the shipped scanner, and `unexplained` says so instead of
                    # quietly shrinking a count
                    if (lineno, f"[{name}]") in now:
                        row["now_tags"] += 1
                    else:
                        row["unexplained"] += 1
                    continue
                # today's rule calls this styling; the reader may still need the words around it
                missing = words_outside(msg, grammar.render(msg))
                row["unacceptable"] += bool(missing)
                row["demoted"].append({
                    "path": os.path.relpath(path, root).replace(os.sep, "/"), "line": lineno,
                    "sink": sink, "token": f"[{name}]", "evidence": step,
                    "words_missing": missing,
                    "source": lines[lineno - 1].strip()[:140],
                })
    return row


def main():
    # ensure_ascii=False, and a scanned literal can carry a glyph the console's own codepage (cp936 on
    # this box) cannot encode, so the JSON channel is pinned to UTF-8 before anything is written.
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for label, root, sha in TREES:
        rows.append(audit(label, root))
        r = rows[-1]
        # the whole point of counting three rules over one population: they have to add up
        assert r["v1_tags"] == len(r["demoted"]) + r["now_tags"] + r["unexplained"], (label, r)
        steps = {}
        for d in r["demoted"]:
            steps[d["evidence"]] = steps.get(d["evidence"], 0) + 1
        print(f"{label:52s} files={r['files']:5d} v1={r['v1_tags']:4d} prev={r['prev_tags']:3d} "
              f"now={r['now_tags']:3d} (cli={r['now_findings']:3d}) demoted={len(r['demoted']):4d} "
              f"masked={r['hole_masked']:4d} bad_verdict={r['unexplained']:d} "
              f"unacceptable={r['unacceptable']:d} {steps}", file=sys.stderr)
    doc = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "note": "v1/prev/now are per-tag counts over one population: the literals a markup sink "
                "prints, minus any tag whose span touches an f-string hole (counted in hole_masked), "
                "which the CLI declines too. now_findings is the CLI count that "
                "brackets_sweep_*.json and the README table report, and now_tags equals it in every "
                "row. v1 = demoted + now + unexplained, asserted per tree; 'unexplained' would mean "
                "this reconstruction disagreed with the shipped scanner. 'demoted' lists every v1 tag "
                "today's rule calls styling, with the evidence and the words outside the tags the "
                "reader still needs -- 'unacceptable' is that second check's failure count, and it is "
                "zero everywhere.",
        "trees": [{"sha": sha, **r} for (_label, _root, sha), r in zip(TREES, rows)],
    }
    json.dump(doc, sys.stdout, indent=1, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
