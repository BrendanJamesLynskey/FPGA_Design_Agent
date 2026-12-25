"""Brief 390 through the graph: ``--judge on`` with a scripted stand-in for every model, the reader included, and real Icarus simulations.
The four-block pipeline of brief 382 is asked one thing more (a waiting result does not change), which its whole bench does not check. No live
model, no key.

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py`` (the CI python job ignores those and runs this one by name)."""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")
pytest.importorskip("cocotb")
if shutil.which("iverilog") is None:
    pytest.skip("needs Icarus", allow_module_level=True)

from agent.core.session import ROOT  # noqa: E402
from agent.graph import history  # noqa: E402
from agent.graph import judge  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.llm import Reply  # noqa: E402
from agent.tests.prompt_checks import has  # noqa: E402
from agent.tests.test_382_hier_rtl import EX, FAULTS, HierRunner  # noqa: E402

ASKED = "While a result waits to be taken the output word does not change."
FAULT = "boundary_payload_moves_while_stalled"       # the whole bench of the example passes with it (test_382_hier_rtl.EXPECTED)
# stand-ins: the real texts are in the private prompt repository and these tests do not depend on them
STUBS = {"graph/judge/design_system": "STUB-DESIGN-READ", "graph/judge/bench_system": "STUB-BENCH-READ",
         "graph/judge/test_note": "\nSTUB-TESTNOTE id={id} test={test_file} none={notest_file} words=<{statement}>\n",
         "graph/judge/test_fix": "\nSTUB-TESTFIX {test_file}\n{error}\n", "graph/judge/bench_note": "STUB-STATED-NOWHERE\n{findings}"}

HELD_TEST = '''import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

HERE = Path(__file__).resolve()


@cocotb.test()
async def held(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.in_valid.value, dut.in_data.value, dut.out_ready.value = 1, 0, 3, 0
    for _ in range(3):
        await FallingEdge(dut.clk)
    dut.rst.value, dut.in_valid.value = 0, 1
    for _ in range(200):
        await FallingEdge(dut.clk)
        if int(dut.out_valid.value):
            break
    assert int(dut.out_valid.value), "{id}: no result came"
    waiting = int(dut.out_data.value)
    dut.out_ready.value = 1
    await Timer(1, unit="ns")
    taken = int(dut.out_data.value)
    assert taken == waiting, f"{id}: the word changed while it waited: {{waiting}} then {{taken}}"


def test_held():
    from flow import cocotb_run
    design = HERE.parents[1]
    cocotb_run.run("hpipe_{id_low}", "hpipe", sorted((design / "rtl").glob("*.sv")), HERE.stem, HERE.parent, seed=1)
'''


def held_test(cid: str) -> str:
    return HELD_TEST.replace("{id_low}", cid.lower().replace("-", "_")).replace("{id}", cid).replace("{{", "{").replace("}}", "}")


class Reader:
    """The scripted judge. ``design``/``bench``: what each call of that kind does, in order (the last one repeats): a list of
    ``(id, file, line)`` findings, a string returned as it is, or an exception raised."""

    def __init__(self, design=((),), bench=((),)):
        self.design, self.bench, self.calls = list(design), list(bench), []

    def __call__(self, system: str, user: str) -> str:
        kind = "design" if system == "STUB-DESIGN-READ" else "bench"
        self.calls.append((kind, user))
        plan = getattr(self, kind)
        what = plan[min(sum(k == kind for k, _ in self.calls), len(plan)) - 1]
        if isinstance(what, BaseException):
            raise what
        if isinstance(what, str):
            return what
        if kind == "bench":
            return json.dumps({"findings": list(what)})
        ids = [line.split("\t")[0] for line in user.split("=== statements.tsv ===\n")[1].split("\n===")[0].splitlines()[1:] if line]
        bad = {f[0]: f for f in what}
        return json.dumps({"verdicts": [{"id": i, "verdict": "not_followed" if i in bad else "followed", "file": bad.get(i, ("", "", 0))[1],
                                         "line": bad.get(i, ("", "", 0))[2], "reason": "READER-REASON" if i in bad else "ok"} for i in ids]})


def _client(seen: list, *, fault: str | None, test_turn=None, bench_extra: str = "", fix_bench: bool = False):
    """The stand-in for the roles. ``test_turn(id, test_file, none_file, attempt) -> {path: content}``: the Verifier's turn for a finding.
    ``bench_extra``: lines put into the first write of the whole bench (an invented limit). ``fix_bench``: the repair removes them."""
    def text(rel: str) -> str:
        return (EX / rel).read_text()

    bench = text("tests/test_hpipe_rtl.py")
    rtl = {f"/rtl/{p.name}": p.read_text() for p in sorted((EX / "rtl").glob("*.sv"))}
    calls: dict[str, int] = {}
    attempts: dict[str, int] = {}

    def client(messages, tools=None):
        system = messages[0]["content"]
        user = messages[1]["content"] if len(messages) > 1 else ""
        role = ("clarify" if has(system, "8632ae844c432880151fc892a53c48a481556271e741731313ffc01e7f820c27:27")
                else "model" if has(system, "e4be652be8848ef383971d6e8b43066f1a8addd11d31d17bdb6e9a461b909023:20")
                else "tests" if (has(system, "c1819ba15bddbbf6f654bd0e4e9c0a38a63c3873312c6fdd6dac7e8230a25dce:12")
                                 or has(system, "809582ceaa46bca363cc457baa25c43c06367074989c996d04aa816d74cd2d68:14")) else "rtl")
        if messages[-1]["role"] == "tool":
            return Reply("DONE", [])
        seen.append({"role": role, "user": user, "system": system})
        if role == "clarify":
            todo = {"/spec.yaml": text("spec.yaml").replace("open_questions: []",
                                                            f'  - {{id: R7, text: "{ASKED[:-1]}", proof: [simulation], from: [CUST-05]}}\nopen_questions: []')}
        elif role == "model":
            todo = {"/model.py": text("model.py")}
        elif role == "tests" and "STUB-TESTNOTE" in system:
            cid = system.split("STUB-TESTNOTE id=")[1].split()[0]
            test = system.split(" test=")[1].split()[0]
            none = system.split(" none=")[1].split()[0]
            attempts[cid] = attempts.get(cid, 0) + 1
            todo = {"/" + k: v for k, v in test_turn(cid, test, none, attempts[cid]).items()}
        elif role == "tests":
            calls["tests"] = calls.get("tests", 0) + 1
            body = bench
            told = calls["told"] = calls.get("told") or ("STUB-STATED-NOWHERE" in system)     # once told, the bench stays mended
            if bench_extra and not (fix_bench and told):
                body = body.replace('    assert want, "no result was due"', bench_extra + '\n    assert want, "no result was due"')
            todo = {"/tests/test_hpipe_rtl.py": body, "/verif/testplan.yaml": text("verif/testplan.yaml")}
        elif not any(s["role"] == "model" for s in seen):
            todo = {"/architecture.yaml": text("architecture.yaml"),
                    "/ARCHITECTURE.md": "# hpipe\n\n## Block diagram\n\n```\nin -> [skid] -> [scale] -> [accum] -> [fmt] -> out\n```\n",
                    "/build.yaml": text("build.yaml").replace("{d}", client.design), "/design.xdc": text("design.xdc")}
        else:
            calls["rtl"] = calls.get("rtl", 0) + 1
            todo = dict(rtl)
            todo["/rtl/skid.sv"] = "// AUTHOR-NOTE: this meets the request\n" + todo["/rtl/skid.sv"]
            if fault and calls["rtl"] == 1:
                d = client.root / "planted"
                shutil.copytree(EX / "rtl", d / "rtl")
                from agent.tests.test_382_hier_rtl import plant
                plant(d, fault)
                rel = FAULTS[fault][0]
                todo["/" + rel] = (d / rel).read_text()
                shutil.rmtree(d)
        return Reply("", [{"id": f"c{i}", "name": "write_file", "args": {"file_path": p, "content": c}} for i, (p, c) in enumerate(todo.items())],
                     prompt_tokens=100, completion_tokens=20, cost=0.0)
    return client


@pytest.fixture()
def area():
    d = ROOT / "runs" / f"_pytest_390_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture()
def run(area, monkeypatch):
    def go(reader: Reader | None, *, judge_on: str = "on", limits: dict | None = None, **kw):
        monkeypatch.setattr(gr, "RUNS", area)
        monkeypatch.setattr(judge, "_p", lambda name: STUBS[name])
        real = gr.dispatch            # the pin and clock rules of a real board are not what this test is about
        monkeypatch.setattr(gr, "dispatch", lambda s, name, args: {"ok": True, "output": "ok"} if name == "check_constraints" else real(s, name, args))
        spec = area / "spec.md"
        spec.write_text((EX / "spec.md").read_text() + ASKED + "\n")
        cfg = gr.Config(spec_md=spec, name="hpipe", review="off", interview="off", stop_after=2, judge=judge_on, verif_level="V2", no_shell=True)
        if limits:
            cfg.run_limits.update(limits)
        seen: list = []
        client = _client(seen, **{"fault": None, **kw})
        rt = gr.new_runtime(cfg, client, run_id="j", runner=HierRunner())
        client.design, client.root = str(rt.design.relative_to(ROOT)), area
        rt.judge_llm = reader
        graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
        graph.invoke({"run_id": "j", "stage": 0, "visits": {}, "history": []}, {"configurable": {"thread_id": "j"}, "recursion_limit": 100})
        return rt, graph.get_state({"configurable": {"thread_id": "j"}}).values, seen
    return go


def stage2(st) -> list[bool]:
    return [h["passed"] for h in st["history"] if h["n"] == 2]


def why(st):
    return str(st.get("detail"))[-2500:], [(h["n"], h["passed"]) for h in st.get("history", [])], st.get("fails"), st.get("stop")


def listing(top) -> list[str]:
    return sorted(str(p.relative_to(top)) for p in top.rglob("*") if p.is_file())


def test_a_true_finding_becomes_a_failing_test_and_the_design_is_repaired(run):
    reader = Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)], []])
    rt, st, seen = run(reader, fault=FAULT, test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    assert stage2(st) == [False, True], why(st)
    failed = next(h for h in history.view(st) if h["n"] == 2)     # brief 395: the route is appended beside the entry
    assert failed["cause"] is None or failed["cause"] == "rtl"
    f = judge.load_state(rt)["findings"]
    assert [(x["id"], x["status"]) for x in f] == [("CUST-05", judge.REPAIRED)], f
    assert (rt.design / f[0]["test"]).read_text() == held_test("CUST-05")                     # kept, as the record
    repair = [x for x in seen if x["role"] == "rtl"][-1]
    assert "CUST-05" in repair["system"] + repair["user"] and "the word changed while it waited" in repair["system"] + repair["user"]
    # the Verifier was given the customer's words and nothing of the read's
    turn = next(x for x in seen if "STUB-TESTNOTE" in x["system"])
    assert f"words=<{ASKED}>" in turn["system"]
    for text in (turn["system"], turn["user"]):
        assert "READER-REASON" not in text and "rtl/fmt.sv" not in text and "endmodule" not in text
    # two design reads: the faulty design, then the repaired one
    assert [r["kind"] for r in judge.load_state(rt)["reads"]].count("design") == 2
    assert gr.summary(rt, st)["judge"]["findings"][0]["status"] == judge.REPAIRED


def test_the_read_is_given_a_folder_with_no_plan_no_tests_and_no_gate_result(run):
    reader = Reader()
    rt, st, seen = run(reader)
    assert stage2(st) == [True], why(st)
    top = judge.folder(rt)
    assert listing(top / "design_r1") == ["design.xdc", "request.md", "rtl/accum.sv", "rtl/fmt.sv", "rtl/hpipe.sv", "rtl/scale.sv",
                                          "rtl/skid.sv", "statements.tsv"]
    assert listing(top / "bench_r1") == ["model.py", "questions.txt", "request.md", "statements.tsv", "tests/test_hpipe_rtl.py", "verif/checkers/v_macros.svh"]
    design = next(u for k, u in reader.calls if k == "design")
    assert [line.split()[1] for line in design.splitlines() if line.startswith("=== ")] == listing(top / "design_r1")
    for absent in ("AUTHOR-NOTE", "cocotb", "Four-block", "Block diagram", "schema: fpga-design-agent", "Numbers each result"):
        assert absent not in design, absent
    bench = next(u for k, u in reader.calls if k == "bench")
    assert "endmodule" not in bench and "create_clock" not in bench and "Whole-design bench of hpipe" not in bench


def test_a_false_finding_is_closed_by_its_passing_test(run):
    reader = Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)]])
    rt, st, seen = run(reader, test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    assert stage2(st) == [True], why(st)                                                       # no visit was spent and no repair made
    f = judge.load_state(rt)["findings"]
    assert [x["status"] for x in f] == [judge.CLOSED] and (rt.design / f[0]["test"]).is_file()
    assert sum(x["role"] == "rtl" for x in seen) == 2                                           # the architecture and the first write
    assert judge.open_findings(judge.load_state(rt)) == []
    page = (rt.design / "build" / "review" / "review_index.html").read_text()
    assert "A second read of the request" in page and "followed" not in page.split("A second read")[1].replace("not followed", "")


def test_a_finding_no_test_can_express_goes_to_the_person_with_its_place(run):
    reader = Reader(design=[[("CUST-01", "rtl/hpipe.sv", 3)]])
    rt, st, _ = run(reader, test_turn=lambda cid, t, n, a: {n: "A pipeline being small is not a signal.\n"})
    assert stage2(st) == [True], why(st)
    f = judge.load_state(rt)["findings"][0]
    assert f["status"] == judge.NO_TEST and "test" not in f
    assert not list((rt.design / "tests").glob("test_judge_*"))
    for page in (judge.folder(rt) / "findings.html", rt.design / "build" / "review" / "review_index.html"):
        assert "rtl/hpipe.sv line 3" in page.read_text()


@pytest.mark.parametrize("answer, words", [
    (subprocess.TimeoutExpired("claude -p", 900), "the reader did not answer: no answer within"),
    (RuntimeError("service unavailable"), "the reader did not answer: RuntimeError"),
    ("", "the reader did not answer: an empty reply"),
    ("The design looks right to me.", "malformed answer"),
    (json.dumps({"verdicts": [{"id": "CUST-01", "verdict": "followed"}]}), "malformed answer"),
])
def test_a_reader_that_does_not_answer_is_not_judged_and_the_run_goes_on(run, answer, words):
    rt, st, _ = run(Reader(design=[answer], bench=[answer]))
    assert stage2(st) == [True] and st["stop"] == "done", why(st)
    reads = judge.load_state(rt)["reads"]
    assert [(r["kind"], r["status"]) for r in reads] == [("bench", "not judged"), ("design", "not judged")]
    assert all(words in r["why"] for r in reads), reads
    page = (rt.design / "build" / "review" / "review_index.html").read_text()
    assert page.count("<b>not judged</b>") == 2
    assert [r["status"] for r in gr.summary(rt, st)["judge"]["reads"]] == ["not judged"] * 2


def test_a_test_that_weakens_the_bench_is_undone_and_a_test_that_does_not_run_is_removed(run):
    def turn(cid, t, n, a):
        return {t: "import cocotb\n\nasync def x(dut):\n    assert dut.nothing_called_this\n\ndef test_x():\n    raise RuntimeError('broken')\n",
                "tests/test_hpipe_rtl.py": "def test_hpipe():\n    pass\n"}
    rt, st, seen = run(Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)]]), test_turn=turn)
    assert stage2(st) == [True], why(st)
    assert (rt.design / "tests" / "test_hpipe_rtl.py").read_text() == (EX / "tests" / "test_hpipe_rtl.py").read_text()
    f = judge.load_state(rt)["findings"][0]
    assert f["status"] == "not tested: its test did not run: for you to check"
    assert sum("STUB-TESTNOTE" in x["system"] for x in seen) == 2                               # one repair of the test, then no more
    assert "STUB-TESTFIX" in [x for x in seen if "STUB-TESTNOTE" in x["system"]][-1]["system"]
    assert not list((rt.design / "tests").glob("test_judge_*")) and list((judge.folder(rt) / "rejected").glob("test_judge_*"))


def test_with_no_stage_2_visit_left_a_finding_is_listed_and_the_run_is_not_lost(run):
    rt, st, seen = run(Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)]]), fault=FAULT, limits={"visits_per_stage": 1},
                       test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    assert stage2(st) == [True] and st["stop"] == "done", why(st)
    assert judge.load_state(rt)["findings"][0]["status"].startswith("not tested: no stage-2 visit is left")
    assert not any("STUB-TESTNOTE" in x["system"] for x in seen)


INVENTED = {"kind": "beyond_request", "file": "tests/test_hpipe_rtl.py", "line": 70, "what": "the first result within 3 cycles",
            "statement_id": "CUST-03", "reason": "no time is stated"}
TOO_TIGHT = '    assert sent < 3, "a limit the request does not state"'


def test_a_limit_the_bench_invented_goes_to_the_verifier_and_never_to_the_designer(run):
    rt, st, seen = run(Reader(bench=[[INVENTED, {**INVENTED, "kind": "unsettled_guess", "what": "which byte comes first"}], []]),
                       bench_extra=TOO_TIGHT, fix_bench=True)
    assert stage2(st)[0] is False and stage2(st)[-1] is True, why(st)
    got = [x for x in seen if "STUB-STATED-NOWHERE" in x["system"] + x["user"]]
    assert got and {x["role"] for x in got} == {"tests"}
    assert "the first result within 3 cycles" in got[0]["system"] + got[0]["user"]
    for x in seen:
        if x["role"] != "tests":
            assert "3 cycles" not in x["system"] + x["user"] and "which byte comes first" not in x["system"] + x["user"]
    bench = judge.load_state(rt)["bench"]
    assert [(b["kind"], b["delivered"]) for b in bench] == [("beyond_request", True), ("unsettled_guess", False)]
    page = (judge.folder(rt) / "findings.html").read_text()
    assert "Questions" in page and "which byte comes first" in page and "sent to the Verifier" in page
    for p in (rt.design / "build").rglob("*.html"):                        # nothing of the bench read is inside the design, where the Designer reads
        assert "3 cycles" not in p.read_text(), p


def test_the_switch_off_reads_nothing(run):
    reader = Reader(design=[[("CUST-05", "rtl/fmt.sv", 21)]])
    rt, st, seen = run(reader, judge_on="off", fault=FAULT)
    assert stage2(st) == [True], why(st)
    assert reader.calls == [] and not judge.folder(rt).exists() and "judge" not in gr.summary(rt, st) and "judge" not in st["evidence"]
    assert not any(stub.strip().split()[0] in x["system"] for x in seen for stub in STUBS.values()), [x["system"][x["system"].find("STUB"):][:200] for x in seen if "STUB" in x["system"]]
    assert "A second read" not in (rt.design / "build" / "review" / "review_index.html").read_text()
