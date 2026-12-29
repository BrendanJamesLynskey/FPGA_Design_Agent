"""Brief 352: two faults of the flow on a board Quartus builds. Written before the code.

1. An ``analysis`` proof named a gate the Quartus back end never writes. The Verifier's prompt gave that name as its example, V1 accepted it, and at stage 9 the
   requirement failed on every visit with nobody able to repair it. V1 now refuses the name in the tests role's own turn and lists the names that exist.
2. The lint tool refused a reset key and a data key on one bus (flow/lint_vector.py)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core.runner import RunResult
from agent.core.session import ROOT, Session
from agent.core.tools import CURRENT_GATE, lint
from flow import verif_gates as G
from flow.quartus.gates import MAPPING, STAGES

T1 = ROOT / "designs" / "t1_dimmer_counter"
VIVADO_ONLY = "post_synth:post_synth_resources_in_range"


@pytest.fixture
def inside():
    """A folder inside the repository: the gate prints the plan's paths relative to it."""
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def v1(tmp_path: Path, board: str, artefact: str | None = None, replan: str | None = None) -> list[str]:
    d = tmp_path / "t1_dimmer_counter"
    shutil.copytree(T1, d, ignore=shutil.ignore_patterns("build"))
    spec = yaml.safe_load((d / "spec.yaml").read_text())
    spec["board"] = board
    (d / "spec.yaml").write_text(yaml.safe_dump(spec))
    plan = yaml.safe_load((d / "verif" / "testplan.yaml").read_text())
    plan["spec"] = str(d / "spec.yaml")
    if artefact:
        for e in plan["proof"]:
            if e["method"] == "analysis":
                e["artefact"] = artefact
    (d / "verif" / "testplan.yaml").write_text("# fpga-design-agent/testplan\n" + yaml.safe_dump(plan))
    (d / "build.yaml").unlink(missing_ok=True)                  # stage 2 judges the plan before the build file exists
    return G.evaluate(d, tmp_path / "r", [], tmp_path / "f", None, None)["stages"]["V1"]["checks"]["proof_references_resolve"]["value"]


def test_a_gate_quartus_never_writes_is_refused_and_the_real_names_are_listed(inside):
    bad = v1(inside, "de10_lite")
    assert len(bad) == 1 and VIVADO_ONLY in bad[0] and "post_synth:post_synth_analysis_ok" in bad[0] and "post_route:pins_assigned" in bad[0]


def test_the_same_plan_is_accepted_on_a_vivado_board(inside):
    assert v1(inside, "nexys_a7_100t") == []


@pytest.mark.parametrize("ref", ["post_route:setup", "setup", "post_synth:post_synth_analysis_ok", "bitstream:bitstream_present", "post_route:pins_assigned"])
def test_a_gate_that_exists_is_accepted_with_or_without_its_stage(inside, ref):
    assert v1(inside, "de10_lite", ref) == []


@pytest.mark.parametrize("ref", ["post_synth:setup", "post_route:nonsense", "rtl:rtl_elaboration_ok", "post_route:methodology_no_critical"])
def test_a_wrong_stage_a_wrong_name_and_a_gate_a_full_build_has_not_are_refused(inside, ref):
    assert v1(inside, "de10_lite", ref)


def test_the_names_come_from_the_back_ends_own_mapping():
    have = {f"{m['stage']}:{m['quartus']}" for m in MAPPING if m["quartus"]}
    current = {f"{s}:{CURRENT_GATE}" for s in ("post_synth", "post_place", "post_route", "bitstream") if any(x.startswith(s) for x in have)}      # brief 493: added by the agent's tools
    assert set(G.analysis_gates("de10_lite")) == {x for x in have if not x.startswith("rtl:")} | current and all(x.split(":")[0] in STAGES for x in have)
    assert VIVADO_ONLY in G.analysis_gates("nexys_a7_100t") and VIVADO_ONLY not in G.analysis_gates("de10_lite")      # brief 493: every board has its list


@pytest.mark.parametrize("board, n", [("de10_lite", len(G.analysis_gates("de10_lite"))), ("nexys_a7_100t", len(G.analysis_gates("nexys_a7_100t")))])
def test_the_names_are_found_when_the_gate_runs_as_a_script(board, n):
    """The gates tool starts ``flow/verif_gates.py`` as a script, with only ``flow/`` on the path."""
    code = f"import verif_gates as G; g = G.analysis_gates({board!r}); print(len(g))"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "flow", capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
    assert r.stdout.strip() == str(n), r.stderr[-400:]


def test_the_verifiers_prompt_names_no_gate_the_vendor_lacks():
    pytest.importorskip("langgraph")
    from agent.core import prompts as P
    from agent.graph import run as gr
    try:
        old = gr.PROMPTS["tests"]
    except P.PromptUnavailable:
        pytest.skip("the private prompts are not available here")
    assert gr.role_prompt("tests", "nexys_a7_100t") == old
    new = gr.role_prompt("tests", "de10_lite")
    assert VIVADO_ONLY not in new and "post_synth:post_synth_analysis_ok" in new


# ---- the lint tool ------------------------------------------------------------------------------------------------------------------------

TOP = "module t (\n    input  logic clk,\n    input  logic [1:0] KEY,\n    output logic q\n);\n    r u_r (.a(KEY[0]));\n    f u_f (.d(KEY[1]), .q(q), .clk(clk));\nendmodule\n"


class Verilator:
    """The bus is reported on the source; ``split`` is what the split copy gives, ``rest`` what is left with the rule off."""

    def __init__(self, top: Path, split: str = "", rest: str = ""):
        self.warn = f"%Warning-SYNCASYNCNET: {top}:3:25: Signal flopped as both synchronous and async: 'KEY'\n%Error: Exiting due to 1 warning(s)\n"
        self.split, self.rest, self.lints = split, rest, []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if argv[0] != "verilator":
            return RunResult(0, "", "", 0.1)
        self.lints.append(argv)
        t = self.split if any("per_bit" in a for a in argv) else self.rest if "-Wno-SYNCASYNCNET" in argv else self.warn
        return RunResult(1 if t else 0, "", t, 0.1)


def lint_of(tmp_path, monkeypatch, board, **kw):
    from agent.core import tools as T
    d = tmp_path / "t"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "t.sv").write_text(TOP)
    con = d / ("design.sdc" if board == "de10_lite" else "design.xdc")
    con.write_text("")
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "t", "part": "10M50DAF484C7G" if board == "de10_lite" else "xc7a100tcsg324-1", "board": board, "sources": [f"{d.relative_to(ROOT)}/rtl/*.sv"], "constraints": [str(con.relative_to(ROOT))]}))
    monkeypatch.setattr(T, "top_port_findings", lambda *a, **k: [])
    v = Verilator(d / "rtl" / "t.sv", **kw)
    return lint(Session(design=d, root=ROOT, runner=v, board=board)), v


def test_the_lint_tool_accepts_a_reset_key_and_a_data_key_on_one_bus(inside, monkeypatch):
    r, v = lint_of(inside, monkeypatch, "de10_lite")
    assert r["ok"] and r["returncode"] == 0 and "KEY" in r["output"] and "per bit" in r["output"] and "%Warning" not in r["output"]


def test_every_other_finding_still_fails(inside, monkeypatch):
    r, _ = lint_of(inside, monkeypatch, "de10_lite", rest="%Warning-UNUSEDSIGNAL: t.sv:2:1: x\n%Error: Exiting due to 1 warning(s)\n")
    assert not r["ok"] and "UNUSEDSIGNAL" in r["output"]


def test_a_bit_used_both_ways_still_fails(inside, monkeypatch):
    r, _ = lint_of(inside, monkeypatch, "de10_lite", split="%Warning-SYNCASYNCNET: t.sv:3:25: Signal flopped as both synchronous and async: 'KEY__0'\n")
    assert not r["ok"] and "SYNCASYNCNET" in r["output"]


def test_a_vivado_board_is_linted_exactly_as_before(inside, monkeypatch):
    r, v = lint_of(inside, monkeypatch, "nexys_a7_100t")
    assert not r["ok"] and len(v.lints) == 1
