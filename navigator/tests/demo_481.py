"""Finished change runs for brief 481: the summary of each is written by the agent's own code (``pickup.prepare``, the DOC node, ``_drive``), never by hand.
``test_481_kept_and_asked`` builds them; with ``FDA_481_KEEP=<folder in the repository that git ignores>`` they stay there, with ``cases.json``, for
``shoot_481.js`` to look at in a browser. No model, no Vivado."""

from __future__ import annotations

import json
import shutil
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from agent import __main__ as M
from agent.graph import pickup
from agent.graph import run as gr
from agent.tests.request_golden import T1, _Ok
from flow import handover as H

ROOT = Path(__file__).resolve().parents[2]
NAME = "t1_dimmer_counter"
STAGES = list(pickup.STAGE_NAMES)
ASK = "Tighten the timing constraints: add 0.3 ns of clock uncertainty for setup on the 100 MHz clock, so that timing keeps some margin. Do not change the RTL."
ASKED = "set_clock_uncertainty -setup 0.3 [get_clocks sys_clk_pin]"
#: the shape of the file a live run wrote (brief 477): one line asked for, two that were not, each with the agent's comment
ADDED = f"""
# Reviewer request: 0.3 ns extra setup margin on the 100 MHz clock.
{ASKED}

# The LEDs drive slow board loads; no synchronous capture timing.
set leds [get_ports {{LED[*]}}]
set_output_delay -clock sys_clk_pin 0.000 $leds
set_false_path -to $leds
"""
CLOSING = """`design.xdc` now has the clock uncertainty asked for.

Two things beyond your request:
- **Output delay:** the file had none, so I added a zero `set_output_delay` and a false path on the LEDs.

DONE"""


@contextmanager
def _runs_at(runs: Path):
    was, gr.RUNS = gr.RUNS, runs
    try:
        yield
    finally:
        gr.RUNS = was


def earlier(runs: Path, rid: str = "20261220-000000-aaaa", extra: str = "") -> Path:
    """An earlier finished run's design: a committed design with every stage up to the design-rule checks passed. ``extra``: lines its XDC has on top."""
    d = runs / rid / NAME
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(ROOT / "designs" / NAME, d, ignore=shutil.ignore_patterns("build", "__pycache__"))
    old, new = f"designs/{NAME}", d.relative_to(ROOT).as_posix()
    for f in d.rglob("*"):
        if f.suffix in (".yaml", ".md", ".py"):
            f.write_text(f.read_text().replace(old, new))
    x = d / "design.xdc"
    x.write_text(x.read_text() + extra)
    h = H.load(d)
    h["files"] = [{**f, "sha256": H.sha256(ROOT / f["path"])} for f in h["files"]]
    h.setdefault("state", {}).update(gates={s: "pass" for s in STAGES[:9]}, vivado=H.VIVADO, evidence_vivado="current")
    for e in h["evidence"]:
        e["how"] = "record"
    (d / "handover.yaml").write_text(H.dump(h))
    H.write(d, build_id=False)
    (runs / rid / "config.json").write_text(json.dumps({"name": NAME, "board": "nexys_a7_100t"}))
    (runs / rid / "summary.json").write_text(json.dumps({"stop": "done", "gates_last": {s: True for s in STAGES[:9]}}))
    return d


def change_run(runs: Path, src: Path, *, docs: str = "off", edit=None, ask: str = ASK, closing: str = "") -> str:
    """A change run of ``src`` that entered at constraints and passed every stage to the design-rule checks. ``edit(text) -> text``: what it did to design.xdc."""
    entry = {"stage": 3, "kind": "constraints"}
    with _runs_at(runs):
        cfg = gr.Config(spec_md=T1 / "spec.md", name=NAME, docs=docs, interview="off", stop_after=8)
        rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Ok())
        rt.doc_llm = SimpleNamespace()                                       # the DOC node's own failure path: no model is called
        state = pickup.prepare(src, rt, entry, ask)
        (rt.run_dir / "resume.json").write_text(json.dumps({"design": H.rel(src), "change": ask, "entry": entry}))
        x = rt.design / "design.xdc"
        if edit:
            x.write_text(edit(x.read_text()))
        if closing:
            (rt.run_dir / "claude_code").mkdir(exist_ok=True)
            (rt.run_dir / "claude_code" / "001_rtl_constraints.jsonl").write_text(json.dumps({"type": "result", "result": closing}) + "\n")
        state.update(stop="done", stage=8, history=[{"n": n, "stage": STAGES[n], "passed": True, "approval": {"decision": "approve", "by": "auto", "note": "approved automatically (test)"}} for n in range(3, 9)])
        state.update(gr.node_document(state) or {})                          # docs off: the run's own handover; docs on: the DOC step
        graph = SimpleNamespace(invoke=lambda *a, **k: None, get_state=lambda c: SimpleNamespace(values=state, tasks=[]))
        M._drive(graph, rt, {"configurable": {"thread_id": rt.run_id}}, state, [])          # the command's own last write of summary.json
    return rt.run_id


def add_lines(text: str) -> str:
    return text + ADDED


def reordered(text: str) -> str:
    """The same commands, last first, each comment changed: no difference to the tool."""
    lines = [ln.split(";#")[0].rstrip().rstrip(";") for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    first = [ln for ln in lines if ln.startswith("set ")]                     # a variable stays ahead of its use
    return "# rewritten\n" + "\n".join(first + [f"{ln}   ;# moved" for ln in reversed(lines) if ln not in first]) + "\n"


def cases(runs: Path) -> dict[str, str]:
    runs = Path(runs).resolve()
    src = earlier(runs)
    removable = earlier(runs, "20261220-000000-bbbb", extra="set_false_path -to [get_ports {LED[*]}]\n")
    return {"kept_docs_off": change_run(runs, src, docs="off"),
            "kept_docs_on": change_run(runs, src, docs="on"),
            "added": change_run(runs, src, edit=add_lines, closing=CLOSING),
            "removed": change_run(runs, removable, edit=lambda t: t.replace("set_false_path -to [get_ports {LED[*]}]\n", "") + ASKED + "\n"),
            "reordered": change_run(runs, src, edit=reordered)}

