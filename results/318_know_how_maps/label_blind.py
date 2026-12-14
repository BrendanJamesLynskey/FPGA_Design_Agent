#!/usr/bin/env python3
"""Brief 318: labeller 2 (Opus 5.5, subscription login, isolated headless `claude -p`), one call per item, run one at a time. Blind: it sees the item text and
the catalogue (name, section, description), never labeller 1's labels or the fix. Writes labels_b.json and label_calls.jsonl (per call: requested and served
model, CLI version, apiKeySource, tokens, cost estimate labelled as an estimate, wall time, exit code). Fails closed on a non-"none" apiKeySource and on any
limit, rate or overload fault.

    python3 results/318_know_how_maps/label_blind.py [--only F001,S01]      (from the repo root)

The OAuth token is read from the owner's env file by this process and passed to the child only; it is never printed or logged.

The 49 calls that made labels_b.json ran an earlier version of this file that built the same argv itself; it was changed afterwards, and only in how the call is
made (the repository's gate test forbids a second claude argv outside agent/models), to ``agent.models.claude_cli.build_argv`` and ``run``: the same flags, the same
isolation. The per-call log in label_calls.jsonl is the record of the original calls.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = os.environ.get("FDA_LABEL_CLI", str(Path.home() / "Claude_sandbox/_worktrees/307-evalbin/bin/claude"))
TOKEN_FILE = Path.home() / ".config/fpga_design_agent/claude_code_oauth.env"
MODEL = "claude-opus-5-5"
FAULT = re.compile(r"hit your limit|limit reached|usage limit|rate.?limit|\b429\b|overloaded|\b529\b", re.I)

SYSTEM = """You are an expert FPGA engineer reviewing a failure in an automated FPGA design flow (AMD Vivado, a Kria KR260 board, a Zynq UltraScale+ K26 part).
You are given a library of know-how skills (name, section, one-line description) and one item: a failing gate line, a run stop text, a gate name, or a design
specification. Choose the skills a careful reviewer would load to understand and repair the failure (or, for a specification, to design it well): between 1 and 6
skills, most useful first. Use only names from the library, exactly as written. Reply with one JSON object and nothing else: {"skills": ["name", ...]}.

LIBRARY (name | section | description):
"""


def token() -> str:
    for ln in TOKEN_FILE.read_text().splitlines():
        if ln.startswith("CLAUDE_CODE_OAUTH_TOKEN="):
            return ln.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit("no token line in the env file")


def call(system: str, user: str, tok: str, timeout: int = 900) -> dict:
    """One isolated call through the repository's one claude argv builder (``agent/models/claude_cli``; the gate test of brief 108 forbids a second one)."""
    from agent.claude_code_arm import arm
    from agent.models import claude_cli
    work = Path(tempfile.mkdtemp())
    t0 = time.time()
    try:
        env = arm.isolated_env(work, tok)
        argv = claude_cli.build_argv(system=system, prompt=None, model=MODEL, output_format="stream-json", verbose=True, effort="medium", exe=CLI)
        try:
            p = claude_cli.run(argv, cwd=work, env=env, timeout=timeout, input=user)
            rc, out, err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            rc, out, err = -9, "", "timeout"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    events = []
    for ln in (out or "").splitlines():
        if ln.strip().startswith("{"):
            try:
                events.append(json.loads(ln))
            except Exception:
                pass
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    res = next((e for e in reversed(events) if e.get("type") == "result"), {})
    served = sorted({(e.get("message") or {}).get("model") for e in events if e.get("type") == "assistant" and (e.get("message") or {}).get("model")})
    return {"rc": rc, "wall_s": round(time.time() - t0, 1), "apiKeySource": init.get("apiKeySource"), "cli_version": init.get("claude_code_version"),
            "tools": init.get("tools"), "mcp_servers": init.get("mcp_servers"), "requested_model": MODEL, "served_models": served,
            "usage": res.get("usage"), "cost_estimate_usd": res.get("total_cost_usd"), "cost_note": "Claude Code's estimate, not a bill",
            "is_error": res.get("is_error"), "subtype": res.get("subtype"), "text": res.get("result"), "stderr_tail": (err or "")[-300:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    items = json.loads((HERE / "items.json").read_text())["items"]
    cat = json.loads((HERE / "catalogue.json").read_text())
    names = {r["name"] for r in cat}
    lib = "\n".join(f"{r['name']} | {r['section']} | {r['description']}" for r in cat)
    system = SYSTEM + lib
    done_f = HERE / "labels_b.json"
    labels = json.loads(done_f.read_text()) if done_f.is_file() else {}
    calls_f = HERE / "label_calls.jsonl"
    only = set(a.only.split(",")) if a.only else None
    tok = token()
    for it in items:
        if it["id"] in labels or (only and it["id"] not in only):
            continue
        kind = {"spec": "A design specification", "stop": "A run stop text", "gate": "A failing gate name", "line": "A failing gate line"}[it["kind"]]
        user = f"{kind}:\n\n{it['text']}\n"
        r = call(system, user, tok)
        blob = (r.get("text") or "") + (r.get("stderr_tail") or "")
        rec = {k: v for k, v in r.items() if k != "text"}
        rec["id"] = it["id"]
        rec["date"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with calls_f.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        if r["apiKeySource"] != "none":
            print("STOP: apiKeySource", r["apiKeySource"], "on", it["id"]); return 2
        if r["is_error"] or r["rc"] != 0 or FAULT.search(blob):
            print("STOP: fault on", it["id"], r["subtype"], blob[:200]); return 3
        m = re.search(r"\{.*\}", r["text"] or "", re.S)
        try:
            got = json.loads(m.group(0))["skills"]
        except Exception:
            print("STOP: unparsable reply on", it["id"], (r["text"] or "")[:200]); return 4
        kept = [s for s in dict.fromkeys(got) if s in names][:6]
        labels[it["id"]] = {"skills": kept, "dropped_not_in_catalogue": [s for s in got if s not in names]}
        done_f.write_text(json.dumps(labels, indent=1) + "\n")
        print(it["id"], len(kept), "dropped", len(labels[it["id"]]["dropped_not_in_catalogue"]), "served", r["served_models"], "wall", r["wall_s"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
