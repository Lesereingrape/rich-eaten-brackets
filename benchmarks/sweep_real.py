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
    "mcp-agent (lastmile-ai) @ f62d84935081":
        "D:/githubPR&Project/work/scratch/mcpverify/lastmile-ai-mcp-agent-f62d849",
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
    # Fresh default-branch tarballs pulled for the intent-rule refinement, each pinned to the tip
    # it was measured at (see TIPS): these are the trees where the old rule cried styling.
    "pdm (pdm-project)": "D:/githubPR&Project/work/scratch/sweep10/xpdm",
    "prefect (PrefectHQ)": "D:/githubPR&Project/work/scratch/sweep10/xprefect",
    "autogen (microsoft)": "D:/githubPR&Project/work/scratch/sweep10/xautogen",
    "OpenHands (All-Hands-AI)": "D:/githubPR&Project/work/scratch/sweep10/xOpenHands",
    "aider (Aider-AI)": "D:/githubPR&Project/work/scratch/sweep10/xaider",
    "textual (textualize)": "D:/githubPR&Project/work/scratch/sweep10/xtextual",
    "poetry (python-poetry)": "D:/githubPR&Project/work/scratch/sweep10/xpoetry",
    "modelscope": "D:/githubPR&Project/work/scratch/sweep10/xmodelscope",
    "NeMo (NVIDIA)": "D:/githubPR&Project/work/scratch/sweep10/xNeMo",
    # The defect class in its native shape: #7185's own base commit, and main after all four merges.
    "PraisonAI cli/legacy @ be03b2ce (base of #7185)":
        "D:/githubPR&Project/work/scratch/sweep10/base_legacy",
    "PraisonAI main @ f11a4e58 (after #7185/#7187/#7196/#7197)":
        "D:/githubPR&Project/work/scratch/pmain2/MervinPraison-PraisonAI-f11a4e5",
    # Active infra tips, pulled for the 0.2.1 rule change: the trees a maintainer could be working
    # in today, so a false positive here would be a false positive someone would actually see.
    "airflow (apache) @ d1214a5624ab":
        "D:/githubPR&Project/work/scratch/sweep11/airflow/apache-airflow-d1214a5",
    "litellm (BerriAI) @ 2943139cd71a":
        "D:/githubPR&Project/work/scratch/sweep11/litellm/BerriAI-litellm-2943139",
    "snakemake @ 459b40235b50":
        "D:/githubPR&Project/work/scratch/sweep11/snakemake/snakemake-snakemake-459b402",
    "localstack @ 8b9a79f0584": "D:/githubPR&Project/work/scratch/sweep11/localstack/localstack-localstack-8b9a79f",
    # Five more well-known-team CLIs swept after 0.2.1, all of them negative: the point of a negative
    # row is that the tool stays quiet on code that escapes its tags correctly.
    "ragflow (infiniflow)": "D:/githubPR&Project/work/scratch/sweep12/ragflow-e978d9a75751",
    "Model-Optimizer (NVIDIA)": "D:/githubPR&Project/work/scratch/sweep12/Model-Optimizer-5b7b3bce7e49",
    "sqlfluff": "D:/githubPR&Project/work/scratch/sweep12/sqlfluff-6e1f56ea0fd2",
    "fastapi-cli (fastapi)": "D:/githubPR&Project/work/scratch/sweep12/fastapi-cli-c0577020f161",
    "agent-framework (microsoft)": "D:/githubPR&Project/work/scratch/sweep12/agent-framework-24295d06ce83",
    # Five well-known-team CLIs pulled after the 0.2.1 release, sweeping wider than the agent world.
    # litestar is here because it is the tree that found the 0.2.2 rule; the rest are negatives.
    "litestar": "D:/githubPR&Project/work/scratch/sweep13/litestar-05cb007069b6",
    "gradio (gradio-app)": "D:/githubPR&Project/work/scratch/sweep13/gradio-76932b2daecc",
    "hatch (pypa)": "D:/githubPR&Project/work/scratch/sweep13/hatch-893fa13ccd61",
    "huggingface_hub": "D:/githubPR&Project/work/scratch/sweep13/huggingface_hub-0966dc7101d1",
    "dbt-core (dbt-labs)": "D:/githubPR&Project/work/scratch/sweep13/dbt-0121bc0fbafe7f966df3f8cb1c6156871b107b9a",
}

# The commit each tarball snapshot came from, so a row is a claim about a sha and not about "HEAD".
TIPS = {
    "mcp-agent (lastmile-ai) @ f62d84935081": "f62d84935081",
    "pdm (pdm-project)": "28a968968606",
    "prefect (PrefectHQ)": "a43c2c9be574",
    "autogen (microsoft)": "8390985108cb",
    "OpenHands (All-Hands-AI)": "866c20e34726",
    "aider (Aider-AI)": "5dc9490bb35f",
    "textual (textualize)": "5e5b7ef58b8c",
    "poetry (python-poetry)": "3e3f1827b91d",
    "modelscope": "d5e038e15ac9",
    "NeMo (NVIDIA)": "013866a26c11",
    "PraisonAI cli/legacy @ be03b2ce (base of #7185)": "be03b2cef01c",
    "PraisonAI main @ f11a4e58 (after #7185/#7187/#7196/#7197)": "f11a4e58c4a0",
    "airflow (apache) @ d1214a5624ab": "d1214a5624ab",
    "litellm (BerriAI) @ 2943139cd71a": "2943139cd71a",
    "snakemake @ 459b40235b50": "459b40235b50",
    "localstack @ 8b9a79f0584": "8b9a79f05846",
    "ragflow (infiniflow)": "e978d9a75751",
    "Model-Optimizer (NVIDIA)": "5b7b3bce7e49",
    "sqlfluff": "6e1f56ea0fd2",
    "fastapi-cli (fastapi)": "c0577020f161",
    "agent-framework (microsoft)": "24295d06ce83",
    "litestar": "05cb007069b6",
    "gradio (gradio-app)": "76932b2daecc",
    "hatch (pypa)": "893fa13ccd61",
    "huggingface_hub": "0966dc7101d1",
    "dbt-core (dbt-labs)": "0121bc0fbafe",
}

NOTES = {
    "OpenHands (All-Hands-AI)": "the default branch is TypeScript now (18 .py files left), so this "
        "row says nothing about Rich usage; kept to record what was measured rather than dropped",
    "mcp-agent (lastmile-ai) @ f62d84935081": "default-branch tarball re-pulled at the upstream tip "
        "(this row replaces an older sweep9 snapshot, which was stale); lastmile-ai/mcp-agent has had "
        "no release activity since 2026-01-25, so re-check before acting on it",
    "airflow (apache) @ d1214a5624ab": "the tree that found the 0.2.1 rule: airflow-e2e-tests prints "
        "`[blue]` on its own line above the rule it styles, which an earlier build reported as a lost "
        "tag; 0 lost now, and the row is pinned to the main tip pulled the same day",
    "localstack @ 8b9a79f0584": "pulled from the default branch; localstack/main has not moved since "
        "2026-03-23, so this snapshot is the current upstream tip rather than a stale clone",
    "crewai devtools cli.py @ f754383446": "single blob read back from upstream main by sha "
        "(5b7fbd46dd07f3bd49d874c2d847dd4031b2d709); reported in crewAIInc/crewAI#10351, PR #10352 "
        "closed unmerged on 2026-12-08 (maintainer: devtools is not used by the general public)",
    "crewai": "local clone; the same two findings were re-confirmed against upstream main before "
        "the PR was opened",
    "deepeval (confident-ai)": "local clone; the one finding was fixed on upstream main by the "
        "maintainer (sys.stderr.write) before this sweep was quoted",
    "ragflow (infiniflow)": "the default branch is Go now (167 .py files left), so this row is a weak "
        "claim about a 95k-star repo; kept because the count is what was actually measured",
    "fastapi-cli (fastapi)": "a 66-file tree, swept because this is the canonical `[extra]` install-hint "
        "CLI (`pip install 'fastapi[standard]'`) and it prints through Rich -- 0 findings, correct "
        "escaping",
    "agent-framework (microsoft)": "api.github.com reports 0.2k stars with 896 forks for this repo "
        "today; the row is about the 1,382 .py files, not the badge",
    "litestar": "the tree that found the 0.2.2 rule: cli/_utils.py:340 prints `[bold red] Invalid "
        "argument passed` and :404 `app from [bright_blue]<module>` — a colour on the value, never a "
        "key, but 0.2.1 reported all 6 of them as lost tags; 0 lost now",
    "gradio (gradio-app)": "the only findings here are `wrapped`: the messages are escaped correctly "
        "and simply run past 80 columns, which is the re-fold behaviour the third check exists for",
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
                        "upstream_tip": TIPS.get(label),
                        "provenance": provenance(root),
                        "by_state": rows, "lost_by_sink": sinks,
                        "files_with_findings": len({f["path"] for f in findings}),
                        "examples": examples})
    print(f"{label:28s} {scanned:6d} files  lost={rows['lost']:4d} crash={rows['crash']:3d} "
          f"wrapped={rows['wrapped']:3d}  sinks={sinks}")

dest = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    sys.argv[1] if len(sys.argv) > 1 else "brackets_sweep_2026-12-08.json")
for row in out["trees"]:
    # a shipped artifact names the tree it measured, not the folder on the machine that ran it
    if row.get("root"):
        row["root"] = os.path.basename(row["root"].rstrip("/"))
os.makedirs(os.path.dirname(dest), exist_ok=True)
with open(dest, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1, ensure_ascii=False)
print("wrote", dest)
