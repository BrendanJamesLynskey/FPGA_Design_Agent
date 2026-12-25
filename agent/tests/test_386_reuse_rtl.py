"""Brief 386 with a scripted stand-in for the model and real Icarus simulations: a small stream design that reuses ``pipe_reg`` twice goes
through ``--reuse on`` to the end of stage 2, and planted faults are caught by a named check. No live model, no key.

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py`` (the CI python job ignores those and runs this one by name)."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")
pytest.importorskip("cocotb")
if shutil.which("iverilog") is None:
    pytest.skip("needs Icarus", allow_module_level=True)

from agent.core.runner import LocalRunner  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.graph import hier, reuse as route  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.llm import Reply  # noqa: E402
from agent.tests.prompt_checks import has  # noqa: E402
from agent.tests.test_episode import FakeRunner  # noqa: E402
from flow import reuse  # noqa: E402

EX = Path(__file__).resolve().parent / "fixtures" / "386_stream"
STUBS = {"graph/reuse/architect_note": "\nSTUB-REUSE-ARCHITECT\n", "graph/reuse/rtl_note": "\nSTUB-REUSE-RTL\n"}


class Runner(FakeRunner):
    """The episode's fake runner, with the simulations (the re-tests among them) and the import check run for real; lint stays canned."""

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind in ("simulate", "import_check"):
            self.kinds.append(kind)
            return LocalRunner().run(kind, argv, cwd, {**(env or {}), "SIM": "icarus"}, timeout)
        return super().run(kind, argv, cwd, env, timeout)


@pytest.fixture()
def area():
    d = ROOT / "runs" / f"_pytest_386_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _client(seen: list, where: dict, first_arch: str | None = None):
    """The stand-in model. ``first_arch``: the Designer's first architecture.yaml (a refused declaration); its repair writes the good one.
    At stage 2 it also tries to overwrite the reused block."""
    def text(rel: str) -> str:
        return (EX / rel).read_text()

    calls = {"arch": 0}

    def client(messages, tools=None):
        system = messages[0]["content"]
        role = ("clarify" if has(system, "8632ae844c432880151fc892a53c48a481556271e741731313ffc01e7f820c27:27")
                else "model" if has(system, "e4be652be8848ef383971d6e8b43066f1a8addd11d31d17bdb6e9a461b909023:20")
                else "tests" if (has(system, "c1819ba15bddbbf6f654bd0e4e9c0a38a63c3873312c6fdd6dac7e8230a25dce:12")
                                 or has(system, "809582ceaa46bca363cc457baa25c43c06367074989c996d04aa816d74cd2d68:14")) else "rtl")
        if messages[-1]["role"] == "tool":
            seen.append({"tool": str(messages[-1]["content"])[:2000]})
            return Reply("DONE", [])
        seen.append({"role": role, "system": system})
        if role == "clarify":
            todo = {"/spec.yaml": text("spec.yaml")}
        elif role == "model":
            todo = {"/model.py": text("model.py")}
        elif role == "tests":
            todo = {"/tests/test_rstream_rtl.py": text("tests/test_rstream_rtl.py"), "/verif/testplan.yaml": text("verif/testplan.yaml")}
        elif "STUB-REUSE-ARCHITECT" in system:
            calls["arch"] += 1
            arch = first_arch if first_arch and calls["arch"] == 1 else text("architecture.yaml")
            todo = {"/architecture.yaml": arch, "/build.yaml": text("build.yaml").replace("{d}", where["design"]),
                    "/design.xdc": text("design.xdc"),
                    "/ARCHITECTURE.md": "# rstream\n\n## Block diagram\n\n```\nin -> [pipe_reg] -> [+1] -> [pipe_reg] -> out\n```\n"}
        else:
            todo = {"/rtl/rstream.sv": text("rtl/rstream.sv"), "/rtl/pipe_reg.sv": "module pipe_reg; endmodule\n"}
        return Reply("", [{"id": f"c{i}", "name": "write_file", "args": {"file_path": p, "content": c}} for i, (p, c) in enumerate(todo.items())],
                     prompt_tokens=100, completion_tokens=20, cost=0.0)
    return client


def _run(monkeypatch, area: Path, first_arch: str | None = None, switch: str = "on"):
    monkeypatch.setattr(gr, "RUNS", area)
    monkeypatch.setattr(route, "_p", lambda name: STUBS[name])
    real = gr.dispatch                # the pin and clock rules of a real board are not what this test is about
    monkeypatch.setattr(gr, "dispatch", lambda s, name, args: {"ok": True, "output": "ok"} if name == "check_constraints" else real(s, name, args))
    spec = area / "spec.md"
    spec.write_text((EX / "spec.md").read_text())
    cfg = gr.Config(spec_md=spec, name="rstream", review="off", interview="off", stop_after=2, reuse=switch, verif_level="V2", no_shell=True)
    seen, where = [], {}
    rt = gr.new_runtime(cfg, _client(seen, where, first_arch), run_id="r", runner=Runner())
    where["design"] = str(rt.design.relative_to(ROOT))
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    graph.invoke({"run_id": "r", "stage": 0, "visits": {}, "history": []}, {"configurable": {"thread_id": "r"}, "recursion_limit": 100})
    return rt, graph.get_state({"configurable": {"thread_id": "r"}}).values, seen


def _why(st):
    return [h.get("fails") for h in st.get("history", []) if not h["passed"]], str(st.get("detail"))[:3000], [(h["n"], h["passed"]) for h in st.get("history", [])], st.get("fails"), st.get("stop")


def test_the_design_that_reuses_a_block_reaches_the_end_of_stage_2(area, monkeypatch):
    rt, st, seen = _run(monkeypatch, area)
    assert [(h["n"], h["passed"]) for h in st["history"]] == [(0, True), (1, True), (2, True)], _why(st)
    d = rt.design
    for f in ("pipe_reg.sv", "pipe_reg_slice.sv"):
        assert (d / "rtl" / f).read_bytes() == (reuse.IP / "pipe_reg" / "rtl" / f).read_bytes()
    assert any("frozen" in x.get("tool", "") for x in seen), "the Designer's write over the block was not refused"
    res = json.loads((d / route.GATE).read_text())
    assert res["ok"] and [(r["parameters"]["W"], r["passed"]) for r in res["retests"]] == [(8, True), (16, True)], res
    note = (d / "BUILD_NOTE.md").read_text()
    assert "library entry pipe_reg 0.1.0" in note and "Not run again" in note
    s = gr.summary(rt, st)
    assert [b["run_again"].endswith("passed") for b in s["reuse"]["blocks"]] == [True, True]
    stage1 = next(x["system"] for x in seen if "STUB-REUSE-ARCHITECT" in x.get("system", ""))
    assert "entry pipe_reg, version 0.1.0" in stage1


def test_a_declaration_at_untested_parameters_is_refused_at_stage_1(area, monkeypatch):
    bad = (EX / "architecture.yaml").read_text().replace("W: 16", "W: 24")
    rt, st, seen = _run(monkeypatch, area, first_arch=bad)
    hist = [(h["n"], h["passed"]) for h in st["history"]]
    assert hist == [(0, True), (1, False), (1, True), (2, True)], _why(st)
    assert any("was not tested at" in f for f in st["history"][1]["fails"]), st["history"][1]


# ---- planted faults ------------------------------------------------------------------------------------------------------------

def _finished(area: Path) -> Path:
    d = area / "d"
    shutil.copytree(EX, d, ignore=shutil.ignore_patterns("__pycache__", "build"))
    rel = d.relative_to(ROOT).as_posix()
    (d / "build.yaml").write_text((EX / "build.yaml").read_text().replace("{d}", rel))
    reuse.apply(d, ROOT)
    return d


def _today(d: Path) -> bool:
    """Today's check of a design: its whole bench against the model. True: it passes (the fault is missed)."""
    r = LocalRunner().run("simulate", [hier.sys_python(), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                                       str((d / "tests" / "test_rstream_rtl.py").relative_to(ROOT))], ROOT, {"SIM": "icarus"}, timeout=300)
    return r.returncode == 0


def _edit(path: Path, old: str, new: str, count: int = 1) -> None:
    t = path.read_text()
    assert t.count(old) >= 1, old
    path.write_text(t.replace(old, new, count))


def test_the_finished_design_passes_both(area):
    d = _finished(area)
    res = reuse.gate(d)
    assert res["ok"] and len(res["retests"]) == 2, res
    assert _today(d)


def _stale(d, monkeypatch):
    rec = json.loads(json.dumps(reuse.library_record("pipe_reg")))
    rec["files"]["ip_lib/pipe_reg/rtl/pipe_reg_slice.sv"] = "0" * 64
    monkeypatch.setattr(reuse, "library_record", lambda e: rec)


def _outside(d, monkeypatch):
    _edit(d / "rtl" / "rstream.sv", ".W(16), .N(1)", ".W(16), .N(3)")


def _edited(d, monkeypatch):
    _edit(d / "rtl" / "pipe_reg_slice.sv", "if (rst) m_valid <= 1'b0;", "if (1'b0) m_valid <= 1'b0;")      # a mode this design does not use


def _swapped(d, monkeypatch):
    f = d / "rtl" / "pipe_reg_slice.sv"
    f.write_text("// pipe_reg 0.0.9\n" + f.read_text())


def _reset(d, monkeypatch):
    _edit(d / "rtl" / "rstream.sv", ".aresetn(~rst),", ".aresetn(rst),", count=2)


def _neighbour(d, monkeypatch):
    _edit(d / "rtl" / "rstream.sv", ".m_axis_tready(a_ready),", ".m_axis_tready(out_ready),")


#: fault -> (how it is planted, the reuse checks that name it, today's whole bench passes (misses) it)
FAULTS = {
    "stale_record": (_stale, ["reuse-record-stale"], True),
    "parameters_outside_the_record": (_outside, ["reuse-parameters"], True),
    "edited_copy": (_edited, ["reuse-digest"], True),
    "block_swapped_for_another_version": (_swapped, ["reuse-digest"], True),
    "reset_polarity_wired_wrongly": (_reset, [], False),             # named check: the whole-design simulation, as today
    "stream_port_on_the_wrong_neighbour": (_neighbour, [], False),   # the same
}


@pytest.mark.parametrize("fault", list(FAULTS))
def test_planted_fault(area, monkeypatch, fault):
    plant, checks, today_misses = FAULTS[fault]
    d = _finished(area)
    plant(d, monkeypatch)
    res = reuse.gate(d)
    today = _today(d)
    got = [p["check"] for p in res["problems"]]
    print(f"FAULT {fault}: reuse checks {got or '-'}; whole-design bench {'passes' if today else 'fails'}")
    assert got == checks, res
    assert today == today_misses
    assert got or not today, "nothing caught it"


# ---- a frozen block must not fail the design's lint (no role could repair it): warnings inside the copies are waived --------------------------------------------------------

@pytest.mark.skipif(shutil.which("verilator") is None, reason="needs Verilator")
@pytest.mark.parametrize("entry", reuse.recorded_entries())
def test_the_block_lints_clean_at_every_tested_parameter_set(entry, tmp_path):
    import subprocess

    from agent.core.tools import LINT_OFF
    probe = tmp_path / "probe.sv"
    probe.write_text("module probe; endmodule\n")
    off = [f for f in LINT_OFF
           if subprocess.run(["verilator", "--lint-only", f, str(probe)], capture_output=True).returncode == 0]    # an older Verilator
    rec = reuse.library_record(entry)
    d = tmp_path / "d"                                  # a design holding the copies, waived as the lint tool waives them
    (d / "rtl").mkdir(parents=True)
    y = reuse.iv._yaml(entry)
    (d / "build.yaml").write_text("top: x\n")
    (d / "architecture.yaml").write_text(
        f"blocks:\n  - {{name: b, purpose: p, reuse: {{entry: {entry}, version: {rec['version']}, parameters: {{}}}}}}\n")
    files = reuse.apply(d, tmp_path)["files"]
    vlt = tmp_path / "waivers.vlt"
    vlt.write_text(reuse.lint_waivers(d))
    bad = []
    for point in rec["parameters_tested"]:
        params = reuse.full_params(entry, point)
        g = [f'-G{k}="{v}"' if isinstance(v, str) else f"-G{k}={v}" for k, v in params.items()]
        argv = ["verilator", "--lint-only", "-Wall", *off, "--top-module", y["top"], *g, str(vlt), *[str(d / f) for f in files]]
        r = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        if r.returncode:
            bad.append((point, (r.stdout + r.stderr)[-800:]))
    assert not bad, f"{len(bad)} points fail; first: {bad[0][0]}\n{bad[0][1]}"
