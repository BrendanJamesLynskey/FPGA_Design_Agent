#!/usr/bin/env python3
"""Brief 343 step 1: the model-judged column for the statements the 327 matcher counts lost, on runs whose customer gate was ok.

One call per run to Claude Code (pinned CLI, Haiku 5.5, effort low, no tools, no settings, no memory). The judge sees each lost statement with the matcher's evidence
lines, the run's spec.yaml, the traceability matrix summary (requirement, `from` links, method status, artefacts) and the RTL and test files, and answers carried / changed /
lost per statement (tools/requirement_trace/judge_prompt.md, extended to name the evidence files). The verdicts are a column; no score comes from the model.
Usage: judge.py <run label> <record dir> <out json>
"""
import json, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agent.models import claude_cli  # noqa: E402  (model calls go through agent/models, test_108)

CLI = "/home/brendan/Claude_sandbox/_worktrees/307-evalbin/bin/claude"
SYSTEM = """You compare a statement a customer made with the design that was built. For each statement, say whether the design keeps what the customer asked for.
Answer with one JSON object per statement: {"id": "<id>", "verdict": "carried" | "changed" | "lost", "why": "<one short sentence>", "file": "<file:line of the best evidence, or empty>"}.
"carried" means the same behaviour, value or name is present in the spec, the RTL or the tests, even if worded differently. "changed" means present but different (another value, a
weaker or wider behaviour, a renamed signal). "lost" means nothing in the files shows it. The statements were flagged by a word matcher that cannot see paraphrase, so look at the
meaning. A statement that is only commentary (the customer saying the request does not specify something, or a context sentence about the board) and asks for no behaviour: answer
"carried" with why "not a requirement". Use only the files given; never guess about files you were not shown. Return a JSON list and nothing else."""

def numbered(p: Path) -> str:
    return "\n".join(f"{i+1}: {l}" for i, l in enumerate(p.read_text(errors='replace').splitlines()))

def main() -> int:
    label, rec, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    tr = json.loads((out.parent / "trace.json").read_text())
    lost = [{"id": a["id"], "statement": a["text"], "matcher_result": a["final"],
             "matcher_evidence": {s: a["stages"][s]["evidence"] for s in ("spec", "build") if a["stages"][s]["evidence"]}}
            for a in tr["atoms"] if a["final"] == "lost"]
    mx = json.loads((rec / "trace__trace.json").read_text())
    mat = [{"id": r["id"], "text": r["text"], "methods": [(m["method"], m["status"], [v["artefact"] for v in m["verifications"]]) for m in r["methods"]]} for r in mx["requirements"]]
    d = rec / "design"
    files = [d / "spec.yaml"] + sorted(p for p in (d / "rtl").glob("*") if "stubs" not in p.name) + sorted((d / "tests").glob("*"))
    body = {"statements": lost, "traceability": mat}
    msg = json.dumps(body, indent=1) + "\n\nFILES (line-numbered):\n" + "\n".join(f"\n=== {p.relative_to(d)} ===\n{numbered(p)}" for p in files if p.is_file())
    # The recorded judging (judged.json) ran an equivalent direct argv (git history of this file); re-runs build it with the resolver's
    # helper, which adds --permission-mode dontAsk, --no-session-persistence and --max-turns 1 (all no-ops for a tool-less single call).
    argv = claude_cli.build_argv(system=SYSTEM, model="claude-haiku-5-5", effort="low", exe=CLI)
    r = subprocess.run(argv, input=msg, capture_output=True, text=True, cwd="/tmp")
    j = json.loads(r.stdout)
    txt = j["result"].strip()
    if txt.startswith("```"):
        txt = txt.split("\n", 1)[1].rsplit("```", 1)[0]
    verdicts = json.loads(txt)
    out.write_text(json.dumps({"run": label, "model": "claude-haiku-5-5", "effort": "low", "cli": "2.1.321", "n_statements": len(lost), "usage": j["usage"], "cost_usd_list": j["total_cost_usd"],
                               "verdicts": verdicts}, indent=1) + "\n")
    print(label, len(lost), "statements;", len(verdicts), "verdicts; list cost", j["total_cost_usd"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
