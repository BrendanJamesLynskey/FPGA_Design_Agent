"""Brief 332, item 4: the model-judged column for brief 327's records, run once.

For each 327 run it sends ``judge_inputs`` (the statements 327's matcher did not call carried, with the evidence line at each stage) and the system
prompt of ``tools/requirement_trace/judge_prompt.md`` to one Sonnet call through the pinned Claude Code CLI (Max plan, no tools, no session kept),
then merges the verdicts with 327's ``merge_judged``. The verdicts are a separate column: no count of 327 changes. Cost is the CLI's own reported
``total_cost_usd`` and token usage, recorded per call in ``judged_calls.json``.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.requirement_trace import trace as T  # noqa: E402

CLI = "/home/brendan/Claude_sandbox/_worktrees/307-evalbin/bin/claude"
SRC = ROOT / "results" / "327_requirement_trace"
OUT = Path(__file__).parent
SYSTEM = ("You compare a statement a customer made with the evidence lines found in the design's files. For each statement, say whether the design keeps\n"
          "what the customer asked for. Answer with one JSON object per statement: {\"id\": \"<id>\", \"verdict\": \"carried\" | \"changed\" | \"lost\", \"why\": \"<one short sentence>\"}.\n"
          "\"carried\" means the same behaviour, value or name is present, even if worded differently. \"changed\" means present but different (another value, a weaker\n"
          "or wider behaviour, a renamed signal). \"lost\" means nothing in the evidence keeps it. Use only the evidence lines given; never guess about files you were\n"
          "not shown. Return a JSON list and nothing else.")


def call(items: list[dict]) -> tuple[list[dict], dict]:
    p = subprocess.run([CLI, "-p", "--model", "sonnet", "--output-format", "json", "--tools", "", "--no-session-persistence", "--system-prompt", SYSTEM],
                       input=json.dumps(items, indent=1), capture_output=True, text=True, timeout=600)
    j = json.loads(p.stdout)
    txt = j["result"].strip()
    if txt.startswith("```"):
        txt = txt.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(txt), {"cost_usd": j.get("total_cost_usd"), "usage": j.get("usage"), "model": list((j.get("modelUsage") or {}).keys()), "is_error": j.get("is_error")}


def main() -> int:
    judged_all, calls = {}, {}
    for run in sorted(SRC.glob("p*_loose")):
        tr = json.loads((run / "trace.json").read_text())
        items = T.judge_inputs(tr)
        verdicts, meta = call(items)
        by_id = {v["id"]: {"verdict": v["verdict"], "why": v.get("why", "")} for v in verdicts}
        assert set(by_id) == {i["id"] for i in items}, (run.name, set(by_id) ^ {i["id"] for i in items})
        judged_all[run.name] = by_id
        calls[run.name] = {"statements": len(items), **meta}
        print(run.name, len(items), meta["cost_usd"], flush=True)
    (OUT / "judged.json").write_text(json.dumps(judged_all, indent=1) + "\n")
    (OUT / "judged_calls.json").write_text(json.dumps(calls, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
