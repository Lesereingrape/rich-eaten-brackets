"""Scan the real trees on this box and write the artifact the README quotes from.

Nothing here is a claim about upstream HEAD: each row records the local snapshot it measured.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src"))
from rich_eaten_brackets.scan import python_files, scan_file  # noqa: E402

TREES = {
    "mcp-agent (microsoft)": "D:/githubPR&Project/work/scratch/sweep9/mcp-agent-main",
    "opentelemetry-python": "D:/githubPR&Project/work/scratch/sweep9/opentelemetry-python-main",
    "kombu (celery)": "D:/githubPR&Project/work/scratch/sweep9/kombu-main",
    "botocore 1.44.20": "D:/githubPR&Project/work/scratch/sweep9/botocore-1.44.20",
    "aiohttp": "D:/githubPR&Project/work/scratch/sweep9/aiohttp-master",
    "locust": "D:/githubPR&Project/work/repos/locust",
    "deepeval (confident-ai)": "D:/githubPR&Project/work/repos/deepeval",
    "crewai": "D:/githubPR&Project/work/repos/crewai",
    "astrbot": "D:/githubPR&Project/work/repos/astrbot",
    "PraisonAI legacy CLI file": "D:/githubPR&Project/work/scratch/praison_final",
}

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
