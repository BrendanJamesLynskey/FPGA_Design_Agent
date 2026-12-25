"""Brief 382 with a scripted stand-in for the model and real Icarus simulations: a four-block example goes through ``--hier on`` to the end of
stage 2, and planted faults are caught (or not) by the block tests, the contract monitors and today's whole-design bench. No live model, no key.

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py`` (the CI python job ignores those and runs this one by name)."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")
pytest.importorskip("cocotb")
if shutil.which("iverilog") is None:
    pytest.skip("needs Icarus", allow_module_level=True)

from agent.core.runner import LocalRunner  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.graph import hier  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.llm import Reply  # noqa: E402
from agent.tests.prompt_checks import has  # noqa: E402
from agent.tests.test_episode import FakeRunner  # noqa: E402
from flow import contracts  # noqa: E402

EX = Path(__file__).resolve().parent / "fixtures" / "382_hpipe"
BLOCKS = ["input_reg", "doubler", "summer", "formatter"]
# stand-ins: the real texts are in the private prompt repository and this test does not depend on them
STUBS = {"graph/hier/architect_note": "\nSTUB-ARCHITECT\n", "graph/hier/rtl_note": "\nSTUB-RTL\n",
         "graph/hier/prompt_blocktests": "STUB-BLOCKTESTS block={block}\n", "graph/hier/integration_note": "\nSTUB-INTEGRATION\n"}

#: name -> (file, text to find, replacement). Three faults inside one block, five between blocks (top wiring and interface rules).
FAULTS = {
    "in_block_accumulator_not_cleared": ("rtl/accum.sv", "          acc     <= '0;\n        end else", "          acc     <= acc;\n        end else"),
    "in_block_backpressure_ignored": ("rtl/skid.sv", "assign s_ready = !m_valid || m_ready;", "assign s_ready = 1'b1;"),
    "in_block_wrong_factor": ("rtl/scale.sv", "m_data <= {s_data, 1'b0};", "m_data <= {1'b0, s_data} + 9'd2;"),
    "top_sum_truncated": ("rtl/hpipe.sv", "wire [10:0] s2_sum;", "wire [9:0]  s2_sum;"),
    "top_ready_tied_high": ("rtl/hpipe.sv", ".m_ready(s0_ready), .m_data(s0_data)", ".m_ready(1'b1), .m_data(s0_data)"),
    "top_strobe_miswired": ("rtl/hpipe.sv", ".beat(beat),\n             .m_valid", ".beat(s0_valid),\n             .m_valid"),
    "boundary_payload_moves_while_stalled": ("rtl/fmt.sv", "  always_ff @(posedge clk) begin\n",
                                             "  wire [15:0] word_q;\n  always_ff @(posedge clk) begin\n"),
    "boundary_strobe_high_in_reset": ("rtl/skid.sv", "      beat    <= 1'b0;\n", "      beat    <= 1'b1;\n"),
}


def plant(design: Path, name: str) -> None:
    rel, old, new = FAULTS[name]
    f = design / rel
    text = f.read_text()
    assert text.count(old) == 1, (name, old)
    text = text.replace(old, new)
    if name == "boundary_payload_moves_while_stalled":      # the word is shown only while the consumer is ready: right at every accept, unstable before it
        text = (rel and (design / rel).read_text().replace("output reg  [15:0] m_word,", "output wire [15:0] m_word,")
                .replace("  reg [4:0] seq;\n", "  reg [4:0] seq;\n  reg [15:0] word_q;\n  assign m_word = m_ready ? word_q : 16'hFFFF;\n")
                .replace("m_word  <= '0;", "word_q  <= '0;").replace("m_word <= {seq, s_sum};", "word_q <= {seq, s_sum};"))
    f.write_text(text)


# ---- the gate's own two checks on a planted design, and today's --------------------------------------------------------------------

def _copy(dst: Path, on: bool) -> Path:
    shutil.copytree(EX, dst, ignore=shutil.ignore_patterns("__pycache__", "build"))
    if on:
        hier.mark(dst)
    return dst


def _rt(design: Path):
    return SimpleNamespace(design=design, session=SimpleNamespace(root=ROOT, runner=LocalRunner()))


def _whole(design: Path) -> bool:
    """The whole-design bench as the gate runs it (Icarus)."""
    r = LocalRunner().run("simulate", [hier.sys_python(), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                                       str((design / "tests" / "test_hpipe_rtl.py").relative_to(ROOT))], ROOT, {"SIM": "icarus"}, timeout=300)
    return r.returncode == 0


@pytest.fixture()
def area():
    d = ROOT / "runs" / f"_pytest_382_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def test_the_good_example_passes_every_check_and_unchanged_blocks_are_not_rerun(area):
    d = _copy(area / "good", on=True)
    first = hier.block_gate(_rt(d))
    assert first["ok"] and first["ran"] == BLOCKS, first
    assert _whole(d)
    assert hier.monitor_violations(d) == []
    ran = json.loads((d / hier.MONITOR_LOG).read_text().splitlines()[0])
    assert ran["monitors"] == 11 and ran["missing"] == []                     # every monitor attached: silence means no violation, not no monitor
    assert hier.block_gate(_rt(d))["ran"] == []
    # a change of one interface re-runs the two blocks that touch it, and only those
    c = d / "contracts.yaml"
    c.write_text(c.read_text().replace("to: summer\n    handshake: valid_ready\n    stall: {who: consumer, max_cycles: null}",
                                       "to: summer\n    handshake: valid_ready\n    stall: {who: consumer, max_cycles: 500}"))
    assert hier.block_gate(_rt(d))["ran"] == ["doubler", "summer"]


#: fault -> (the blocks whose own tests fail, the monitor rules broken in the whole design, today's whole bench fails)
EXPECTED = {
    "in_block_accumulator_not_cleared": (["summer"], set(), True),
    "in_block_backpressure_ignored": (["input_reg"], None, True),
    "in_block_wrong_factor": (["doubler"], set(), True),
    "top_sum_truncated": ([], {"wiring"}, True),
    "top_ready_tied_high": ([], None, True),
    "top_strobe_miswired": ([], {"wiring"}, True),
    "boundary_payload_moves_while_stalled": (["formatter"], {"payload_stable"}, False),
    "boundary_strobe_high_in_reset": (["input_reg"], {"reset"}, True),
}


@pytest.mark.parametrize("fault", list(FAULTS))
def test_planted_fault(area, fault):
    blocks_want, rules_want, today_want = EXPECTED[fault]
    on = _copy(area / "on", on=True)
    plant(on, fault)
    gate = hier.block_gate(_rt(on))
    failed = [b for b, r in gate["blocks"].items() if not r["ok"]]
    hier.clear_monitor_log(on)
    whole = _whole(on)                                                        # what the whole design shows with the monitors on
    broke = hier.monitor_violations(on)
    off = _copy(area / "off", on=False)
    plant(off, fault)
    today = not _whole(off)                                                   # today's method: the whole bench, no contracts, no monitors
    print(f"FAULT {fault}: block tests {failed or '-'}; monitors {sorted({v['iface'] + ':' + v['rule'] for v in broke}) or '-'}; "
          f"whole bench with monitors {'passes' if whole else 'fails'}; today {'catches it' if today else 'MISSES it'}")
    assert failed == blocks_want, gate
    if rules_want is not None:
        assert rules_want <= {v["rule"] for v in broke} if rules_want else not broke, broke
    assert today == today_want
    assert failed or broke or not whole, "nothing caught it"
    for b in failed:
        assert gate["blocks"][b]["owner"] == "rtl", gate["blocks"][b]
    if fault.startswith("top_"):
        assert broke and {v["owner"] for v in broke} == {"rtl"}, broke


# ---- through the graph ----------------------------------------------------------------------------------------------------------

class HierRunner(FakeRunner):
    """The episode's fake runner, with the simulations and the import check run for real (Icarus); lint and the synthesis stay canned."""

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind in ("simulate", "import_check"):
            self.kinds.append(kind)
            return LocalRunner().run(kind, argv, cwd, {**(env or {}), "SIM": "icarus"}, timeout)
        return super().run(kind, argv, cwd, env, timeout)


def _client(seen: list, where: dict, fault: str | None):
    """The stand-in model. ``fault``: the Designer's first stage-2 write carries it; its repair writes the good file."""
    def text(rel: str) -> str:
        return (EX / rel).read_text()

    rtl = {f"/rtl/{p.name}": p.read_text() for p in sorted((EX / "rtl").glob("*.sv"))}
    arch = {"/architecture.yaml": text("architecture.yaml"), "/contracts.yaml": text("contracts.yaml"),
            "/ARCHITECTURE.md": "# hpipe\n\n## Block diagram\n\n```\nin -> [skid] -> [scale] -> [accum] -> [fmt] -> out\n```\n",
            "/build.yaml": text("build.yaml"), "/design.xdc": text("design.xdc")}
    calls: dict[str, int] = {}

    def client(messages, tools=None):
        system = messages[0]["content"]
        user = messages[1]["content"] if len(messages) > 1 else ""
        if "STUB-BLOCKTESTS block=" in system:
            role = "blocktests"
        else:
            role = ("clarify" if has(system, "8632ae844c432880151fc892a53c48a481556271e741731313ffc01e7f820c27:27")
                    else "model" if has(system, "e4be652be8848ef383971d6e8b43066f1a8addd11d31d17bdb6e9a461b909023:20")
                    else "tests" if (has(system, "c1819ba15bddbbf6f654bd0e4e9c0a38a63c3873312c6fdd6dac7e8230a25dce:12")
                                     or has(system, "809582ceaa46bca363cc457baa25c43c06367074989c996d04aa816d74cd2d68:14")) else "rtl")
        if messages[-1]["role"] == "tool":
            return Reply("DONE", [])
        seen.append({"role": role, "user": user, "system": system})
        if role == "clarify":
            todo = {"/spec.yaml": text("spec.yaml")}
        elif role == "model":
            todo = {"/model.py": text("model.py")}
        elif role == "blocktests":
            block = system.split("STUB-BLOCKTESTS block=")[1].split()[0]
            todo = {f"/blocktests/{block}_bench.py": text(f"blocktests/{block}_bench.py")}
        elif role == "tests":
            todo = {"/tests/test_hpipe_rtl.py": text("tests/test_hpipe_rtl.py"), "/verif/testplan.yaml": text("verif/testplan.yaml")}
        elif "STUB-ARCHITECT" in system:
            todo = {k: v.replace("{d}", where["design"]) for k, v in arch.items()}
        else:
            calls["rtl"] = calls.get("rtl", 0) + 1
            todo = dict(rtl)
            if fault and calls["rtl"] == 1:
                rel, old, new = FAULTS[fault]
                todo["/" + rel] = todo["/" + rel].replace(old, new)
        return Reply("", [{"id": f"c{i}", "name": "write_file", "args": {"file_path": p, "content": c}} for i, (p, c) in enumerate(todo.items())],
                     prompt_tokens=100, completion_tokens=20, cost=0.0)
    return client


def _run(monkeypatch, area: Path, fault: str | None):
    monkeypatch.setattr(gr, "RUNS", area)
    monkeypatch.setattr(hier, "_p", lambda name: STUBS[name])
    real = gr.dispatch                # the pin and clock rules of a real board are not what this test is about
    monkeypatch.setattr(gr, "dispatch", lambda s, name, args: {"ok": True, "output": "ok"} if name == "check_constraints" else real(s, name, args))
    spec = area / "spec.md"
    spec.write_text((EX / "spec.md").read_text())
    cfg = gr.Config(spec_md=spec, name="hpipe", review="off", interview="off", stop_after=2, hier="on", verif_level="V2", no_shell=True)
    seen, where = [], {}
    rt = gr.new_runtime(cfg, _client(seen, where, fault), run_id="h", runner=HierRunner())
    where["design"] = str(rt.design.relative_to(ROOT))
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    graph.invoke({"run_id": "h", "stage": 0, "visits": {}, "history": []}, {"configurable": {"thread_id": "h"}, "recursion_limit": 100})
    return rt, graph.get_state({"configurable": {"thread_id": "h"}}).values, seen


def _why(st):
    return str(st.get("detail"))[:2500], [(h["n"], h["passed"]) for h in st.get("history", [])], st.get("fails"), st.get("stop")


def test_four_block_run_to_the_end_of_stage_2(area, monkeypatch):
    rt, st, seen = _run(monkeypatch, area, None)
    assert [(h["n"], h["passed"]) for h in st["history"]] == [(0, True), (1, True), (2, True)], _why(st)
    roles = [x["role"] for x in seen]
    # the Verifier is called a second time by the harness's own self-check (07a2 fix 7); the point here is the order
    assert list(dict.fromkeys(roles)) == ["clarify", "rtl", "model", "blocktests", "tests"] and roles.count("blocktests") == 4 and roles[-1] == "rtl", roles
    assert st["evidence"]["blocks"]["ran"] == BLOCKS and st["evidence"]["contract_violations"] == []
    assert gr.summary(rt, st)["hier"]["requirement_map"]["whole_only"] == ["R6"]
    for x in seen:                                                            # the walls
        if x["role"] == "blocktests":
            assert "endmodule" not in x["user"] and "--- spec.yaml ---" not in x["user"] and "--- model.py ---" not in x["user"]
        if x["role"] == "tests":
            assert "endmodule" not in x["user"] and "--- contracts.yaml ---" not in x["user"] and "--- blocktests/" not in x["user"]
            assert "STUB-INTEGRATION" in x["user"] and "requirements_between_blocks" in x["user"]
    from flow import architecture as am
    assert am.approval_status(rt.design)[0]
    (rt.design / "contracts.yaml").write_text("changed: after approval\n")
    assert not am.approval_status(rt.design)[0]                               # the contracts are part of what was approved


def test_a_block_fault_goes_to_the_designer_and_only_that_block_is_run_again(area, monkeypatch):
    rt, st, seen = _run(monkeypatch, area, "in_block_wrong_factor")
    assert [(h["n"], h["passed"]) for h in st["history"]] == [(0, True), (1, True), (2, False), (2, True)], _why(st)
    assert any("block doubler does not pass alone" in f for f in st["history"][2]["fails"]), st["history"][2]
    second = [x for x in seen if x["role"] == "rtl"][-1]
    assert "[block doubler] fails its own tests" in second["system"] + second["user"]
    assert [x["role"] for x in seen][-1] == "rtl" and sum(x["role"] == "blocktests" for x in seen) == 4   # no bench was rewritten
    assert st["evidence"]["blocks"]["ran"] == ["doubler"]
