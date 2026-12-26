"""First-build comparison with and without the design-time timing plan.

    python3 -m agent.graph.plan_arm <task_dir> --module-file hough.sv --spec-yaml <run's spec.yaml> --out <dir>
           [--plan <timing_plan.json>] [--model openai/gpt-6-luna]

One Designer call writes the task's core module from the clarified spec.yaml and the module's port list (taken from the
reference file's header; the body is never shown), with or without TIMING_PLAN.md. The other reference files (register
block, board top) are kept, so the two arms differ only in the core. G1 is the task's hidden acceptance bench; a failure
gets one repair call with the bench's failure text. The result is an RTL directory for ``agent.graph.closure_task``.
"""

from __future__ import annotations

from agent.core import cut
from agent.core.prompts import load as _p
from agent.core import prompts as _prompts

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.graph import closure as cl  # noqa: E402
from agent.graph.closure_task import acceptance_g1  # noqa: E402
from flow import timing_plan  # noqa: E402



def header(text: str, module: str) -> str:
    m = re.search(rf"^module\s+{module}\b.*?\);", text, re.S | re.M)
    if not m:
        raise ValueError(f"no header for module {module}")
    return m.group(0)


def write_core(client, spec_yaml: str, name: str, module: str, hdr: str, others: list[str], plan: str = "",
               failure: str = "") -> tuple[str | None, dict]:
    prompt = (_p("graph/plan_arm/write_core_1").format(name, module, ', '.join(others), hdr, spec_yaml))
    if plan:
        prompt += "\n" + plan + "\n"
    if failure:
        prompt += _p("graph/plan_arm/write_core_2") + cut.clip(failure) + "\n"
    rep = client([{"role": "system", "content": _p("graph/plan_arm/system")}, {"role": "user", "content": prompt}])
    files, note = cl.parse_reply(rep.text, {f"rtl/{name}"})
    return files.get(f"rtl/{name}"), {"cost": rep.cost, "prompt_tokens": rep.prompt_tokens,
                                      "completion_tokens": rep.completion_tokens, "note": note}


def main(argv: list[str] | None = None) -> int:
    from agent.access import require_or_exit
    require_or_exit('agent.graph.plan_arm')
    ap = argparse.ArgumentParser()
    ap.add_argument("task", type=Path)
    ap.add_argument("--rtl", type=Path, help="the RTL directory whose other files are kept (default: the task's ref/rtl)")
    ap.add_argument("--module-file", required=True)
    ap.add_argument("--module", required=True)
    ap.add_argument("--spec-yaml", type=Path, required=True)
    ap.add_argument("--plan", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", help="the purpose's model (default: the model table, brief 108)")
    ap.add_argument("--retries", type=int, default=1)
    a = ap.parse_args(argv)
    from agent.models import resolver_for
    task = a.task.resolve()
    src = (a.rtl or task / "ref" / "rtl").resolve()
    out = a.out.resolve()
    rtl = out / "rtl"
    shutil.rmtree(rtl, ignore_errors=True)
    shutil.copytree(src, rtl)
    hdr = header((src / a.module_file).read_text(), a.module)
    others = sorted(p.name for p in src.glob("*.sv") if p.name != a.module_file)
    plan = timing_plan.plan_text(json.loads(a.plan.read_text())) if a.plan else ""
    rs = resolver_for("rtl", model=a.model, record=out / "llm_replay.json")
    client, model = rs.chat("rtl"), rs.entry("rtl").model
    g1 = acceptance_g1(task, out.name)
    calls, failure, res = [], "", None
    for attempt in range(a.retries + 1):
        text, info = write_core(client, a.spec_yaml.read_text(), a.module_file, a.module, hdr, others, plan, failure)
        calls.append(info)
        if not text:
            failure = "no file block in the reply"
            continue
        (rtl / a.module_file).write_text(text)
        res = g1(rtl)
        if res["pass"]:
            break
        failure = str(res.get("detail") or res.get("tests"))
    summary = {"task": task.name, "plan": bool(plan), "model": model, "attempts": len(calls), "g1": res,
               "usd": round(sum((c["cost"] if c["cost"] is not None else 0.05) for c in calls), 6),
               "tokens": sum(c["prompt_tokens"] + c["completion_tokens"] for c in calls), "calls": calls}
    (out / "write_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: summary[k] for k in ("plan", "attempts", "usd")} | {"g1": (res or {}).get("pass")}))
    return 0 if res and res["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())


__getattr__ = _prompts.module_getattr(__name__, {'SYSTEM': 'graph/plan_arm/system'})
