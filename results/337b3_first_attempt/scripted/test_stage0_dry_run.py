"""Brief 375: stage 0 of run 1 again, with no model, under the same interview and requirements settings as the live run. The Clarifier is
scripted to write what it wrote in run 1 (its specification without the interview's answers) and the customer to answer as it answered then.

    FDA_337B3_SCRIPTED=1 python -m pytest -q -s results/337b3_first_attempt/scripted/test_stage0_dry_run.py
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest
import yaml

RUN1 = Path(__file__).resolve().parent.parent / "run1"

pytestmark = pytest.mark.skipif(os.environ.get("FDA_337B3_SCRIPTED") != "1", reason="set FDA_337B3_SCRIPTED=1 (uses docker)")


def _clarifier_spec() -> str:
    spec = yaml.safe_load((RUN1 / "spec.yaml").read_text())
    for k in ("resolved_questions", "verif_profile", "dependability", "production_secure"):
        spec.pop(k, None)
    asked = json.loads((RUN1 / "questions.json").read_text())["questions"]
    spec["open_questions"] = [{"question": q["text"], "default": q["default"], "reason": q["reason"]} for q in asked[:8]]
    from agent.graph.spec_schema import _compound
    for r in spec.get("requirements") or []:                        # run 1's Clarifier was still splitting these when the run stopped
        if _compound(str(r.get("text", ""))):
            r["text"] = f"The design meets statement {r['id']} of the request."
    return yaml.safe_dump(spec, sort_keys=False)


def test_stage0_gets_past_the_requirements():
    from agent.core.session import ROOT
    from agent.graph import run as gr
    from agent.graph.llm import Reply
    replies = []                                                    # (the start of the question as it was asked, the reply); long ones are cut
    for line in (RUN1 / "oracle_calls.jsonl").read_text().splitlines():
        d = json.loads(line)
        replies.append((d["question"].split('"proposed_default"')[0][:390], d["reply"]))

    def oracle(system, user):
        return next((r for start, r in replies if user.startswith(start)), {"answer": "not specified", "quote": None})

    def client(messages, tools=None):
        if messages[-1]["role"] == "tool" or "You turn a short design request" not in messages[0]["content"]:
            return Reply("DONE", [])
        return Reply("", [{"id": "c0", "name": "write_file", "args": {"file_path": "/spec.yaml", "content": _clarifier_spec()}}],
                     prompt_tokens=100, completion_tokens=20, cost=0.0)

    pilot = ROOT / "pilots/337/mbv_console"
    cfg = gr.Config(spec_md=pilot / "spec.md", name="mbv_console", board="nexys_a7_100t", interview="oracle", review="off",
                    hidden_spec=pilot / "hidden/spec.yaml", requirements="loose", verif_level="V2", soc="on", stop_after=0, verif_ask=True)
    run_id = "375-stage0-" + time.strftime("%H%M%S")
    rt = gr.new_runtime(cfg, client, run_id=run_id, oracle_llm=oracle)
    try:
        graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
        lg = {"configurable": {"thread_id": run_id}, "recursion_limit": 60}
        graph.invoke({"run_id": run_id, "stage": 0, "visits": {}, "history": []}, lg)
        v = graph.get_state(lg).values
        pin = json.loads((rt.run_dir / "policy.json").read_text())
        out = {"stop": v.get("stop"), "level": gr.requirements_level(rt, {}), "pin": pin["set_by"], "profile": pin["profile"],
               "history": [{k: h.get(k) for k in ("n", "passed", "fails", "visit")} for h in v.get("history", [])],
               "unresolved": v.get("interview", {}).get("unresolved"), "level_of_interview": v.get("interview", {}).get("level")}
        print(json.dumps(out, indent=1, default=str))
        assert out["level_of_interview"] == "loose" and not out["unresolved"], out
        assert out["history"] and out["history"][-1]["passed"], out
    finally:
        shutil.rmtree(rt.run_dir, ignore_errors=True)
