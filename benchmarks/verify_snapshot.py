"""Prove a sweep row scanned the whole tree before its zero is believed.

A low file count is either a small repo or a truncated snapshot, and the two look identical in a
results file. This re-counts the `.py` blobs in the live git tree at each row's pinned sha, applies
the walker's own directory skips to that list, and asserts the two numbers agree. Read-only against
the API; the token comes from `GITHUB_TOKEN`, or from a file named by `GH_TOKEN_FILE`, and is never
printed or written anywhere.

    GITHUB_TOKEN=... python benchmarks/verify_snapshot.py benchmarks/brackets_sweep14_2026-12-09.json

Rows that carry only a display label (the 0.2.1-era artifact) have no `owner/repo@sha` to re-count
against, so they are reported as not checkable here rather than counted as a pass.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
from rich_eaten_brackets.scan import SKIP_DIRS  # noqa: E402


def token():
    raw = os.environ.get("GITHUB_TOKEN")
    if not raw and os.environ.get("GH_TOKEN_FILE"):
        raw = open(os.environ["GH_TOKEN_FILE"], encoding="utf-8").read()
    if not raw or not raw.strip():
        sys.exit("no token: set GITHUB_TOKEN, or GH_TOKEN_FILE to a file holding one")
    return raw.strip()


TOKEN = token()


def api(path, **params):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "rich-eaten-brackets",
                                              "Authorization": "Bearer " + TOKEN,
                                              "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=120) as fh:
        return json.load(fh)


def kept(path):
    """Whether the walker would descend to this path, judging only by directory names."""
    return not any(x in SKIP_DIRS or x.endswith(".egg-info") for x in path.split("/")[:-1])


for artifact in sys.argv[1:]:
    path = next((c for c in (artifact, os.path.join(HERE, os.path.basename(artifact)))
                 if os.path.isfile(c)), artifact)
    doc = json.load(open(path, encoding="utf-8"))
    bad, skipped = [], []
    for row in doc.get("trees", []):
        prov = row.get("provenance") or {}
        sha = row.get("sha") or (prov.get("sha") if isinstance(prov, dict) else None)
        if not sha or "/" not in row["repo"]:
            skipped.append((row["repo"], "no pinned owner/repo@sha to re-count (%s)"
                            % (prov.get("kind") if isinstance(prov, dict) else "unpinned")))
            continue
        tree = api("/repos/%s/git/trees/%s" % (row["repo"], sha), recursive="1")
        py = [x["path"] for x in tree["tree"] if x["path"].endswith(".py") and x["type"] == "blob"]
        after = sum(kept(p) for p in py)
        print("%-26s api_py=%6d api_after_skip=%6d scanner=%6d truncated=%s"
              % (row["repo"], len(py), after, row["files_scanned"], bool(tree.get("truncated"))))
        if after != row["files_scanned"] or tree.get("truncated"):
            bad.append((row["repo"], {"api_py": len(py), "api_after_skip": after,
                                      "scanner": row["files_scanned"],
                                      "truncated": bool(tree.get("truncated"))}))
    for repo, why in skipped:
        print("%-26s not checkable here: %s" % (repo, why))
    assert not bad, bad
    print("%s: %d rows reconcile with the live tree API, %d rows cannot be checked from it"
          % (os.path.basename(path), len(doc["trees"]) - len(skipped), len(skipped)))
