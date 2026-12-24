"""Brief 337B3 part A: one scripted run of a soft-processor design through stages 0 to 6 with ``--soc on``. No model: a scripted
client writes the files of ``files/`` (the top, the constraints' source and the program are the pilot's public reference; the
specification, model, bench and test plan were written by the executor). The stage machine, the gates, the simulator and Vivado are
the real ones. It is a harness check, not an agent result.

    FDA_337B3_SCRIPTED=1 python -m pytest -q -s results/337b3_first_attempt/scripted/test_scripted_run.py

It runs under the test suite's conftest, so it needs no access key (as every scripted episode of agent/tests does).
``FDA_337B3_FAKE_BUILD=1``: the Vivado steps answer with a recorded passing gate file (slot-free; nothing about the build is
shown). ``FDA_337B3_OUT``: where the outcome is written. ``FDA_337B3_STOP``: last stage (default 6).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
FILES = HERE / "files"

pytestmark = pytest.mark.skipif(os.environ.get("FDA_337B3_SCRIPTED") != "1", reason="set FDA_337B3_SCRIPTED=1 (uses docker and Vivado)")


def _slot_before_vivado(runner) -> list:
    """On a shared build machine: take the heavy-job slot just before the first Vivado step, not for the simulations before it.
    ``FDA_337B3_SLOT_CMD`` names a command that takes one (its argument is the lock's text; it prints the lock file, or exits 1).
    Returns the lock taken, as a list, for the caller to release."""
    take, held, orig = os.environ.get("FDA_337B3_SLOT_CMD"), [], runner.run

    def run(kind, *a, **k):
        if take and kind == "build" and not held:
            text = f"337B3: scripted soc run, Vivado from {time.strftime('%H:%M')}, peak 5G, Vivado impl"
            while (p := subprocess.run([take, text], capture_output=True, text=True)).returncode != 0:
                print(time.strftime("%T"), "waiting for a heavy slot", flush=True)
                time.sleep(120)
            held.append((Path(p.stdout.strip()), text))
            os.environ["FDA_HEAVY_SLOT"] = str(held[0][0])
            print(time.strftime("%T"), "slot taken", held[0][0].name, flush=True)
        return orig(kind, *a, **k)

    runner.run = run
    return held


def _client(where: dict, seen: list):
    from agent.core.session import ROOT
    from agent.graph.llm import Reply
    ref = ROOT / "pilots/337/mbv_console/ref"

    def sub(p: Path) -> str:
        return p.read_text().replace("{d}", where["design"])

    def files(role: str, system: str) -> dict:
        if role == "clarify":
            return {"/spec.yaml": sub(FILES / "spec.yaml")}
        if role == "model":
            return {"/model.py": sub(FILES / "model.py")}
        if role == "tests":
            return {f"/tests/{f}": sub(FILES / "tests" / f) for f in ("console_tb.py", "test_mbv_console_rtl.py")} \
                | {"/verif/testplan.yaml": sub(FILES / "verif/testplan.yaml")}
        if role == "firmware":
            return {f"/fw/{f}": (ref / "fw" / f).read_text() for f in ("crt0.S", "main.c")}
        if "stage 1 " in system:
            return {"/architecture.yaml": sub(FILES / "architecture.yaml"), "/ARCHITECTURE.md": sub(FILES / "ARCHITECTURE.md"),
                    "/build.yaml": sub(FILES / "build.yaml"), "/design.xdc": (ref / "design.xdc").read_text()}
        if "stage 2 " in system:
            return {"/rtl/mbv_console_top.sv": (ref / "rtl/mbv_console_top.sv").read_text()}
        return {}

    def client(messages, tools=None):
        system = messages[0]["content"]
        role = next((r for r, mark in (("firmware", "You are the Firmware writer"), ("clarify", "You turn a short design request"),
                                       ("model", "You are the Modeller"), ("tests", "You are the Verifier")) if mark in system), "rtl")
        seen.append({"role": role, "system": system, "user": messages[1]["content"] if len(messages) > 1 else "",
                     "tools": sorted(t.get("function", t).get("name", "") for t in (tools or []))})
        if messages[-1]["role"] == "tool":
            for x in messages:
                if x["role"] == "tool" and ("not written" in str(x.get("content")) or "refused" in str(x.get("content"))):
                    print("TOOL REPLY", role, str(x.get("content"))[:600], flush=True)
            return Reply("DONE", [])
        calls = [{"id": f"c{i}", "name": "write_file", "args": {"file_path": p, "content": c}}
                 for i, (p, c) in enumerate(files(role, system).items())]
        return Reply("" if calls else "DONE", calls, prompt_tokens=100, completion_tokens=20, cost=0.0)
    return client


class _FakeBuild:
    """The real runner, except that the Vivado steps answer with the recorded passing gates of agent/tests/test_episode.py."""

    def __init__(self, inner):
        self.inner = inner

    def run(self, kind, argv, cwd, env=None, timeout=600):
        from agent.core.runner import RunResult
        from agent.tests.test_episode import GATES
        if kind == "gates":
            out = Path(argv[argv.index("--json") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(GATES))
            return RunResult(0, "gates: recorded (fake build)", "", 0.0)
        if kind == "build":
            b = Path(argv[1]) / "build" / argv[2]
            b.mkdir(parents=True, exist_ok=True)
            (b / "post_synth.dcp").write_bytes(b"DCP")
            (b / "clock_networks_synth.rpt").write_text("Clock sys_clk_pin (100MHz)(endpoints: 1 clock)\nPort CLK100MHZ\n")
            return RunResult(0, "build: recorded (fake build)", "", 0.0)
        return self.inner.run(kind, argv, cwd, env, timeout)

    def __getattr__(self, name):
        return getattr(self.inner, name)


def test_scripted_soc_run():
    from agent.core.session import ROOT
    from agent.graph import run as gr
    name = "mbv_console"
    run_id = "337b3-scripted-" + time.strftime("%H%M%S")
    pilot = ROOT / "pilots/337/mbv_console"
    stop = int(os.environ.get("FDA_337B3_STOP", "6"))
    cfg = gr.Config(spec_md=pilot / "spec.md", name=name, board="nexys_a7_100t", interview="oracle", review="off",
                    hidden_spec=pilot / "hidden/spec.yaml", requirements="loose", verif_level="V2", soc="on", stop_after=stop)
    where, seen = {}, []

    def oracle(system, user):
        return {"answer": "not specified", "quote": None}

    rt = gr.new_runtime(cfg, _client(where, seen), run_id=run_id, oracle_llm=oracle)
    if os.environ.get("FDA_337B3_FAKE_BUILD") == "1":
        rt.session.runner = _FakeBuild(rt.session.runner)
        held = []
    else:
        held = _slot_before_vivado(rt.session.runner)
    where["design"] = rt.design.relative_to(ROOT).as_posix()
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    lg = {"configurable": {"thread_id": run_id}, "recursion_limit": 200}
    t0 = time.time()
    try:
        graph.invoke({"run_id": run_id, "stage": 0, "visits": {}, "history": []}, lg)
    finally:
        for lock, text in held:
            if lock.is_file() and lock.read_text().strip() == text:
                lock.unlink()
                print(time.strftime("%T"), "slot released", flush=True)
    st = graph.get_state(lg)
    v = st.values
    out = {"run_id": run_id, "run_dir": rt.run_dir.relative_to(ROOT).as_posix(), "fake_build": os.environ.get("FDA_337B3_FAKE_BUILD") == "1",
           "stop_after": stop, "wall_s": round(time.time() - t0), "stop": v.get("stop"),
           "pending": [i.value for t in st.tasks for i in (t.interrupts or [])],
           "history": [{k: h.get(k) for k in ("n", "passed", "fails", "to", "visit")} for h in v.get("history", [])],
           "roles_called": sorted({s["role"] for s in seen})}
    dest = Path(os.environ.get("FDA_337B3_OUT") or rt.run_dir / "scripted_outcome.json")
    dest.write_text(json.dumps(out, indent=1, default=str) + "\n")
    (rt.run_dir / "seen.json").write_text(json.dumps(seen, indent=1))
    print(json.dumps(out, indent=1, default=str))
