"""Measure the one tree the tarball route could not deliver: dagster-io/dagster.

`tarfile.extractall` dies on `WinError 206` inside `helm_chart/test/...`, so the row in
`brackets_sweep16_2026-12-09.json` is an `error`, not a zero. The clone route (depth-1 with
`core.longpaths=true`) reaches every tracked file at the same sha, so this scans that checkout with
the published 0.2.3 walker and writes a row in the same schema the snapshot verifier expects.

    python scan_dagster.py /d/.../dagster_2200/dg

The artifact name is dated and unique on purpose: an earlier rerun reused a filename and destroyed
the first batch's results.
"""
import json
import os
import subprocess
import sys
import time

REPO = "dagster-io/dagster"
SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dagster_longpath_2026-12-09.json")

sys.path.insert(0, SRC)
from rich_eaten_brackets import __version__  # noqa: E402
from rich_eaten_brackets.scan import python_files, scan_file  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

tree = os.path.abspath(sys.argv[1])
sha = subprocess.run(["git", "-C", tree, "rev-parse", "HEAD"], check=True,
                     capture_output=True, text=True).stdout.strip()
branch = subprocess.run(["git", "-C", tree, "branch", "--show-current"], check=True,
                        capture_output=True, text=True).stdout.strip()

findings, scanned, unreadable = [], 0, 0
for path in python_files(tree):
    scanned += 1
    try:
        findings.extend(scan_file(path))
    except OSError:
        unreadable += 1
    if scanned % 1000 == 0:
        print("... %d files, %d findings" % (scanned, len(findings)), flush=True)

by = {}
for f in findings:
    by[f["state"]] = by.get(f["state"], 0) + 1

row = {"repo": REPO, "sha": sha, "branch": branch, "files_scanned": scanned,
       "unreadable": unreadable,
       "by_state": {"lost": by.get("lost", 0), "crash": by.get("crash", 0),
                    "wrapped": by.get("wrapped", 0)},
       "snapshot_check": "local `git -c core.longpaths=true` depth-1 clone at this sha, "
                         "working tree fully materialized (sparse-checkout disabled); "
                         "the codeload tarball route fails on WinError 206 in this repo",
       "examples": [{"file": os.path.relpath(f["path"], tree).replace(os.sep, "/"),
                     "line": f["line"], "sink": f["sink"], "token": f["token"],
                     "state": f["state"]}
                    for f in findings if f["state"] in ("lost", "crash")][:25]}

doc = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "measured_with": "rich_eaten_brackets %s (benchmarks/../src at the published tip)" % __version__,
       "trees": [row]}
json.dump(doc, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("%-24s %6d files  %s  unreadable=%d" % (REPO, scanned, row["by_state"], unreadable), flush=True)
print("wrote", OUT)
