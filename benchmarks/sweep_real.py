"""Scan the real trees on this box and write the artifact the README quotes from.

Nothing here is a claim about upstream HEAD: each row records the local snapshot it measured.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src"))
from rich_eaten_brackets.scan import python_files, scan_file  # noqa: E402

TREES = {
    "mcp-agent (lastmile-ai, snapshot)": "D:/githubPR&Project/work/scratch/sweep9/mcp-agent-main",
    "opentelemetry-python": "D:/githubPR&Project/work/scratch/sweep9/opentelemetry-python-main",
    "kombu (celery)": "D:/githubPR&Project/work/scratch/sweep9/kombu-main",
    "botocore 1.44.20": "D:/githubPR&Project/work/scratch/sweep9/botocore-1.44.20",
    "aiohttp": "D:/githubPR&Project/work/scratch/sweep9/aiohttp-master",
    "locust": "D:/githubPR&Project/work/repos/locust",
    "deepeval (confident-ai)": "D:/githubPR&Project/work/repos/deepeval",
    "crewai": "D:/githubPR&Project/work/repos/crewai",
    # One file fetched by blob sha from upstream main, so the row cannot drift from a local clone.
    "crewai devtools cli.py @ f754383446":
        "D:/githubPR&Project/work/scratch/crew/upstream_pinned",
    "astrbot": "D:/githubPR&Project/work/repos/astrbot",
    "PraisonAI legacy CLI file": "D:/githubPR&Project/work/scratch/praison_final",
}

NOTES = {
    "mcp-agent (lastmile-ai, snapshot)": "zipball of the default branch fetched for this sweep; "
        "lastmile-ai/mcp-agent has had no release activity since 2026-01-25, so re-check before "
        "acting on the row",
    "crewai devtools cli.py @ f754383446": "single blob read back from upstream main by sha "
        "(5b7fbd46dd07f3bd49d874c2d847dd4031b2d709); reported in crewAIInc/crewAI#10351, PR #10352 "
        "closed unmerged on 2026-12-08 (maintainer: devtools is not used by the general public)",
    "crewai": "local clone; the same two findings were re-confirmed against upstream main before "
        "the PR was opened",
    "deepeval (confident-ai)": "local clone; the one finding was fixed on upstream main by the "
        "maintainer (sys.stderr.write) before this sweep was quoted",
}

def provenance(root):
    """What the snapshot on disk actually is, so a row cannot silently drift from upstream."""
    if not os.path.isdir(os.path.join(root, ".git")):
        return {"kind": "snapshot"}
    try:
        sha = subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
        when = subprocess.run(["git", "-C", root, "log", "-1", "--format=%cI"],
                              capture_output=True, text=True).stdout.strip()
        up = subprocess.run(["git", "-C", root, "config", "--get", "remote.origin.url"],
                            capture_output=True, text=True).stdout.strip()
        return {"kind": "git", "sha": sha, "commit_date": when, "remote": up}
    except Exception as exc:  # noqa: BLE001 - provenance is best effort
        return {"kind": "git", "error": str(exc)[:120]}


out = {"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "trees": []}
for label, root in TREES.items():
    if not os.path.isdir(root):
        out["trees"].append({"repo": label, "missing": root})
        continue
    findings, scanned = [], 0
    for path in python_files(root):
        scanned += 1
        findings.extend(scan_file(path))
    rows = {"lost": 0, "crash": 0, "wrapped": 0}
    for f in findings:
        rows[f["state"]] = rows.get(f["state"], 0) + 1
    sinks = {}
    for f in findings:
        if f["state"] == "lost":
            sinks[f["sink"]] = sinks.get(f["sink"], 0) + 1
    examples = []
    for f in findings:
        if f["state"] in ("lost", "crash") and f["before"] and len(examples) < 4:
            if any(w in f["before"] for w in ("[y]", "[n]", "[ui]", "[name]", "[extra]", "[/")):
                examples.append({"repo": label, "file": os.path.relpath(f["path"], root).replace(os.sep, "/"),
                                 "line": f["line"], "sink": f["sink"], "state": f["state"],
                                 "token": f["token"], "before": f["before"][:90],
                                 "after": (f.get("after") or "")[:90], "stderr": f["stderr"]})
    out["trees"].append({"repo": label, "root": root, "files_scanned": scanned,
                        "note": NOTES.get(label),
                        "provenance": provenance(root),
                        "by_state": rows, "lost_by_sink": sinks,
                        "files_with_findings": len({f["path"] for f in findings}),
                        "examples": examples})
    print(f"{label:28s} {scanned:6d} files  lost={rows['lost']:4d} crash={rows['crash']:3d} "
          f"wrapped={rows['wrapped']:3d}  sinks={sinks}")

dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brackets_sweep_2026-12-08.json")
os.makedirs(os.path.dirname(dest), exist_ok=True)
with open(dest, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1, ensure_ascii=False)
print("wrote", dest)
