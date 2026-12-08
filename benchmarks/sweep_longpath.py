"""Scan trees a codeload tarball cannot deliver on Windows.

`tarfile.extractall` refuses paths past MAX_PATH, which is what made spack/spack and
ansible/ansible unmeasurable from a tarball -- an error row, not a clean row. git reads those paths
when it is handed `core.longpaths=true`, so a depth-1 clone of the default branch is the same
snapshot without the archive limit. Each row is pinned to the cloned sha.

    python benchmarks/sweep_longpath.py spack/spack ansible/ansible
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPOS = sys.argv[1:] or ["spack/spack", "ansible/ansible"]
OUT = os.path.join(HERE, "sweep_longpath_%s.json" % time.strftime("%Y%m%d"))
rows = []

sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
from rich_eaten_brackets.scan import python_files, scan_file  # noqa: E402


def save():
    json.dump({"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "trees": rows},
              open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def clone(repo):
    tree = os.path.join(HERE, repo.split("/")[1])
    if not os.path.isdir(os.path.join(tree, ".git")):
        subprocess.run(["git", "-c", "core.longpaths=true", "clone", "--depth", "1", "--quiet",
                        "https://github.com/%s.git" % repo, tree], check=True, timeout=3600)
    return tree


for repo in REPOS:
    try:
        tree = clone(repo)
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
                # a file the walker saw but the reader could not open stays unmeasured
                unreadable += 1
        by = {}
        for f in findings:
            by[f["state"]] = by.get(f["state"], 0) + 1
        rows.append({"repo": repo, "sha": sha, "branch": branch, "files_scanned": scanned,
                     "unreadable": unreadable,
                     "by_state": {"lost": by.get("lost", 0), "crash": by.get("crash", 0),
                                  "wrapped": by.get("wrapped", 0)},
                     "examples": [{"file": os.path.relpath(f["path"], tree).replace(os.sep, "/"),
                                   "line": f["line"], "sink": f["sink"], "token": f["token"],
                                   "state": f["state"]}
                                  for f in findings if f["state"] in ("lost", "crash")][:25]})
        print("%-24s %6d files  %s  unreadable=%d"
              % (repo, scanned, rows[-1]["by_state"], unreadable), flush=True)
    except Exception as exc:  # noqa: BLE001 - a failed tree is an error row, never a zero
        rows.append({"repo": repo, "error": "%s: %s" % (type(exc).__name__, str(exc)[:300])})
        print("unmeasurable %s: %s" % (repo, str(exc)[:200]), flush=True)
    save()

print("wrote", OUT)
