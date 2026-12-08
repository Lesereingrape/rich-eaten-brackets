"""``python -m rich_eaten_brackets [path ...]`` -- one line per bracket the user loses."""

import argparse
import json
import os
import sys

from . import blind, grammar
from .scan import python_files, scan_file, summarize


def _rel(path):
    try:
        return os.path.relpath(path).replace(os.sep, "/")
    except ValueError:
        # Windows: the scanned tree can sit on another drive than the shell's cwd
        return path.replace(os.sep, "/")


def _under(root, path):
    """Path as it appears inside the audited tree, so a finding greps as ``path:line``."""
    try:
        return os.path.relpath(path, root).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


def _show(f):
    where = f"{_rel(f['path'])}:{f['line']}"
    sink = f["sink"] + (" ->stderr" if f["stderr"] else "")
    if f["state"] == "crash":
        what = f["token"] or "an unmatched closing tag"
        return f"{where}: {sink} raises on {what}: {f['why'][:110]}"
    if f["state"] == "wrapped":
        return f"{where}: {sink} re-folds at 80 columns: {f['source'][:60]!r}"
    after = (f.get("after") or "").strip().replace("\n", " ")
    return (f"{where}: {sink} deletes {f['token']}\n"
            f"    printed: {f['source'][:78]!r}\n"
            f"    shown : {after[:78]!r}")


def _states(value):
    """Comma-separated, so ``--state crash src`` cannot steal the path as a verdict."""
    wanted = [part for part in value.split(",") if part]
    bad = [part for part in wanted if part not in {"lost", "crash", "wrapped", "all"}]
    if bad or not wanted:
        raise argparse.ArgumentTypeError(
            f"unknown verdict(s): {', '.join(bad)}" if bad else "give at least one verdict")
    return wanted


def main(argv=None):
    # The report quotes source text, which can hold anything; a cp936 console would abort on it.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="rich_eaten_brackets")
    ap.add_argument("paths", nargs="*", default=["."])
    ap.add_argument("--json", action="store_true", help="machine-readable findings")
    ap.add_argument("--state", type=_states, default=["lost", "crash"], metavar="STATE[,STATE]",
                    help="which verdicts to report (default: lost,crash; also wrapped, all)")
    ap.add_argument("--max", type=int, default=200, help="cap the printed findings")
    ap.add_argument("--explain", action="store_true", help="print the markup rule table and exit")
    ap.add_argument("--blind", action="store_true",
                    help="report escaped brackets that no test file names (needs a repo root)")
    args = ap.parse_args(argv)

    if args.explain:
        probes = ["[ui]", "[Errno 2]", "[X]", "[c]", "[/ui]", "\\[ui]", "[bold]x[/bold]",
                  "[bold red]Failed to evict", "press [c] to continue", "[theme]x[/theme]",
                  "  [c] Continue anyway"]
        for probe in probes:
            verdicts, error = grammar.classify(probe)
            states = ",".join(f"{v['name']}={v['state']}" for v in verdicts) or "nothing"
            print(f"{probe!r:22s} -> {states}" + (f"  raises: {error[:40]}" if error else ""))
        return 0

    if args.blind:
        # A separate mode because it compares two trees' contents (sources vs tests) rather than
        # reading one file's markup, and because it is a question about a test suite, not a defect.
        total_blind = 0
        for root in args.paths:
            report = blind.audit(root)
            total_blind += len(report["blind"])
            if args.json:
                print(json.dumps(report, indent=1))
                continue
            named = report["asserted"]
            if not named:
                summary = "(none)"
            elif len(named) <= 40:
                # repr, because a test corpus full of prose brackets yields names like '' and ' '
                # that read as a broken line when printed bare.
                summary = ", ".join(repr(n) for n in named)
            else:
                summary = f"{len(named)} names"
            print(f"{_rel(root)}: {len(report['sites'])} escaped sites in the markup sinks, "
                  f"{report['test_files']} test files, {report['guard_literals']} literals they "
                  f"assert on, names they name: {summary}")
            print(f"  {report['guarded']} guarded by an assertion on the message "
                  f"({report['guarded_in_place']} of them by a test that also names this file), "
                  f"{report['named']} named without one")
            blind_sites = sorted(report["blind"], key=lambda s: (s["path"], s["line"]))
            unwatched = sorted({s["name"] for s in blind_sites})
            print(f"  {len(blind_sites)} unwatched sites, {len(unwatched)} names: "
                  f"{', '.join(unwatched[:40]) or '(none)'}")
            for site in blind_sites[: args.max]:
                print(f"  unwatched {_under(root, site['path'])}:{site['line']}: "
                      f"{site['sink']} escapes [{site['name']}] and no test asserts on that copy")
            if not report["blind"]:
                print("  every escaped site is covered by a test assertion or a test literal")
        return 1 if total_blind else 0

    findings, scanned = [], 0
    for root in args.paths:
        for path in python_files(root):
            scanned += 1
            findings.extend(scan_file(path))
    wanted = set(args.state)
    shown = [f for f in findings if f["state"] in wanted] if "all" not in wanted else findings

    if args.json:
        print(json.dumps({"summary": summarize(findings, scanned), "findings": shown}, indent=1))
    else:
        for f in shown[: args.max]:
            print(_show(f))
        counts = summarize(findings, scanned)
        # The headline counts the verdicts this run prints, the parenthetical the whole scan, so when
        # --state hides a class the arithmetic has to say so instead of leaving a stray number.
        hidden = len(findings) - len(shown)
        print(f"scanned {counts['scanned']} files -> {len(shown)} findings "
              f"(lost={counts.get('lost', 0)} crash={counts.get('crash', 0)} "
              f"wrapped={counts.get('wrapped', 0)}"
              + (f", {hidden} more not selected by --state" if hidden else "")
              + f") in {counts['files']} files")
    return 1 if shown else 0


if __name__ == "__main__":
    sys.exit(main())
