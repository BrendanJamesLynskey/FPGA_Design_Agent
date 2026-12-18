"""Brief 332, item 4: the model-judged column for brief 327's records. This file prepares the inputs and parses the verdicts; the model call is in judge.sh.

    python3 results/332_requirements_gate/judge.py inputs <run folder name>         # the statements to judge, as JSON on stdout (327's judge_inputs)
    python3 results/332_requirements_gate/judge.py merge  <folder of raw outputs>   # raw CLI results -> judged.json and judged_calls.json
    python3 results/332_requirements_gate/judge.py fold                             # judged.json -> the judged column of 327's trace.json files and counts.json

Brief 108's gate (agent/tests/test_108_model_config.py) keeps claude command lines out of Python files outside agent/models, so the call itself is a shell
script, as brief 327's run scripts are. The first run of this item used one Python file that made the same call (same system prompt, model, flags);
it was split into these two files afterwards, and the raw CLI outputs were not kept from that run, only the parsed verdicts and the cost lines.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.requirement_trace import trace as T  # noqa: E402

SRC = ROOT / "results" / "327_requirement_trace"
OUT = Path(__file__).parent


def inputs(run: str) -> list[dict]:
    return T.judge_inputs(json.loads((SRC / run / "trace.json").read_text()))


def merge(raw_dir: Path) -> None:
    judged_all, calls = {}, {}
    for f in sorted(raw_dir.glob("p*_loose.json")):
        j = json.loads(f.read_text())
        txt = j["result"].strip()
        if txt.startswith("```"):
            txt = txt.split("\n", 1)[1].rsplit("```", 1)[0]
        verdicts = json.loads(txt)
        items = inputs(f.stem)
        by_id = {v["id"]: {"verdict": v["verdict"], "why": v.get("why", "")} for v in verdicts}
        assert set(by_id) == {i["id"] for i in items}, (f.stem, set(by_id) ^ {i["id"] for i in items})
        judged_all[f.stem] = by_id
        calls[f.stem] = {"statements": len(items), "cost_usd": j.get("total_cost_usd"), "usage": j.get("usage"),
                         "model": list((j.get("modelUsage") or {}).keys()), "is_error": j.get("is_error")}
    (OUT / "judged.json").write_text(json.dumps(judged_all, indent=1) + "\n")
    (OUT / "judged_calls.json").write_text(json.dumps(calls, indent=1) + "\n")


def fold() -> None:
    """Merge judged.json into 327's records as a separate column (``merge_judged``); asserts that no 327 count changes."""
    sys.path.insert(0, str(ROOT))
    from flow import customer_ledger as CL
    J = json.loads((OUT / "judged.json").read_text())
    cj = json.loads((SRC / "counts.json").read_text())
    tot = {"lost": {"lost": 0, "changed": 0, "carried": 0}, "changed": {"lost": 0, "changed": 0, "carried": 0}}
    ctx = {"lost": 0, "changed": 0}
    for run, v in J.items():
        p = SRC / run / "trace.json"
        tr = json.loads(p.read_text())
        before = T.counts(tr)
        T.merge_judged(tr, v)
        assert T.counts(tr) == before
        p.write_text(json.dumps(tr, indent=1) + "\n")
        r = {"lost": {"lost": 0, "changed": 0, "carried": 0}, "changed": {"lost": 0, "changed": 0, "carried": 0}}
        for a in tr["atoms"]:
            if a["final"] in r:
                r[a["final"]][a["judged"]["verdict"]] += 1
                tot[a["final"]][a["judged"]["verdict"]] += 1
                if CL.classify_statement(a["text"]) != "requirement":
                    ctx[a["final"]] += 1
        cj["designs"][run]["judged"] = {"deterministic_lost_judged_as": r["lost"], "deterministic_changed_judged_as": r["changed"]}
    cj["totals"]["judged"] = {"deterministic_lost_judged_as": tot["lost"], "deterministic_changed_judged_as": tot["changed"],
                              "judge": "one Sonnet call per run (tools/requirement_trace/judge_prompt.md), results/332_requirements_gate/judged.json; a separate column, no other count uses it",
                              "context_statements_among_lost_or_changed": ctx}
    (SRC / "counts.json").write_text(json.dumps(cj, indent=1) + "\n")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "inputs":
        print(json.dumps(inputs(sys.argv[2]), indent=1))
    elif len(sys.argv) == 3 and sys.argv[1] == "merge":
        merge(Path(sys.argv[2]))
    elif len(sys.argv) == 2 and sys.argv[1] == "fold":
        fold()
    else:
        sys.exit(__doc__)
