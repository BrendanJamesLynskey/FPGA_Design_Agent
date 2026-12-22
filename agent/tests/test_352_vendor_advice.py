"""Brief 352, item 2: a role working on a board Quartus builds is not told AMD-only advice, and a role on a Vivado board is told exactly what it was.

Every role request of a DE10-Lite run is assembled for stages 0 to 9 (no model, no tool) and read for AMD-only words. A failure message names the stage, the role and
the word, never the text around it: the prompts are private."""
from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from agent.core import prompts as P
from agent.core import tools as T
from agent.core.registry import TOOLS
from agent.core.session import ROOT, Session, family_for_part

#: words that are advice for an AMD part or tool; "no AMD primitive ... or XDC command exists here" is the one sentence that names them on purpose
AMD_ONLY = re.compile(r"xpm|ASYNC_REG|DSP48|MMCM|BUFG|BSCAN|Vivado|XDC|xc7|Xilinx|UG\d{3}|ILA\b|probes\.yaml|hw_checks|CLK100MHZ|MGTREF|IBUFDS|\bLUTs?\b|UltraFast", re.I)
ON_PURPOSE = {"xdc": 2, "lut": 2}          # the rule that an .xdc is an error and that no XDC command exists; `lut` is a key of architecture.yaml, explained as logic elements


def have_prompts() -> bool:
    try:
        P.load("graph/run/quartus_conventions")
        return True
    except P.PromptUnavailable:
        return False


private = pytest.mark.skipif(not have_prompts(), reason="the private prompts are not available here")


def requests_of(board: str, monkeypatch) -> dict[tuple[int, str, int], str]:
    from agent.core.runner import RunResult
    from agent.graph import run as gr
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    monkeypatch.setattr(gr.arch_mod, "approval_status", lambda d: (True, ""))
    flow = type("Flow", (), {"run": lambda self, *a, **k: RunResult(0, "ok", "", 0.0)})()
    rt = gr.new_runtime(gr.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="t1_dimmer_counter", interview="off", board=board),
                        lambda *a, **k: None, runner=flow)
    out: dict[tuple[int, str, int], str] = {}
    at = [0]

    def keep(rt_, role, prompt, allowed=(), repair=False):
        k = sum(1 for x in out if x[:2] == (at[0], role))
        out[(at[0], role, k)] = gr.subagent_plan(rt_, role, prompt, allowed, repair)["system_prompt"]
        return {}

    monkeypatch.setattr(gr, "run_subagent", keep)
    try:
        for n in range(10):
            at[0] = n
            gr.node_work({"run_id": rt.run_id, "stage": n, "visits": {}})
    finally:
        shutil.rmtree(runs, ignore_errors=True)
    return out


@private
def test_no_role_on_a_quartus_board_is_told_amd_only_advice(monkeypatch):
    reqs = requests_of("de10_lite", monkeypatch)
    assert {(1, "rtl"), (2, "rtl"), (2, "tests"), (9, "rtl"), (9, "tests")} <= {k[:2] for k in reqs}
    bad = {}
    for k, text in reqs.items():
        words: dict[str, int] = {}
        for m in AMD_ONLY.finditer(text):
            words[m.group(0).lower()] = words.get(m.group(0).lower(), 0) + 1
        left = {w: c for w, c in words.items() if c > ON_PURPOSE.get(w, 0)}
        if left:
            bad[k] = left
    assert not bad, bad


@private
def test_the_rtl_role_is_told_the_quartus_facts(monkeypatch):
    t = requests_of("de10_lite", monkeypatch)[(2, "rtl", 0)]
    for w in ("design.sdc", "MAX10_CLK1_50", "10M50DAF484C7G", "sync_2ff", "genvar"):
        assert w in t, w


@private
def test_a_vivado_board_gets_the_same_words_as_before(monkeypatch):
    t = requests_of("nexys_a7_100t", monkeypatch)[(2, "rtl", 0)]
    assert "design.xdc" in t and "xpm_cdc_single" in t and "design.sdc" not in t


def test_the_standards_shown_are_the_ones_that_can_be_judged():
    from agent.graph.run import _standards_summary
    q, v = _standards_summary("quartus"), _standards_summary()
    assert "STD-CDC-02" in v and "STD-CDC-02" not in q and "STD-CDC-01" in q and not AMD_ONLY.search(q)
    assert "STD-CLK-01" in q and "PLL" in q


# ---- tools ------------------------------------------------------------------------------------------------------------------------------

def test_tool_descriptions_follow_the_board():
    from agent.core.registry import tool_list
    from agent.graph.run import FLOW_TOOLS
    for t in tool_list(vendor="quartus"):
        if t["name"] not in FLOW_TOOLS or t["name"] in ("ip_lookup", "load_skill", "search_docs"):       # not offered in a run, refused here, or a list of the bank's section ids
            continue
        assert not AMD_ONLY.search(t["description"].replace(".xdc", "")), t["name"]
    assert tool_list() == tool_list(vendor="vivado")
    assert "Quartus" in next(t for t in tool_list(vendor="quartus") if t["name"] == "build")["description"]


def test_reports_with_quartus_names_can_be_read(tmp_path):
    b = tmp_path / "build" / "base"
    b.mkdir(parents=True)
    (b / "top.map.rpt").write_text("map text")
    assert T.report(Session(design=tmp_path, board="de10_lite"), "map.rpt")["output"] == "map text"
    assert not T.report(Session(design=tmp_path, board="nexys_a7_100t"), "map.rpt")["ok"]          # a Vivado board: as before


def test_check_starts_no_vivado_session_and_says_what_it_left_out(tmp_path, monkeypatch):
    from flow import checks as C
    got = {}

    def fake(design, names, scope, level, variant, **kw):
        got.update(names=names, scope=scope, vivado=kw["vivado"])
        return {"pass": True, "digest": "digest", "report_path": "r", "scope": scope, "checks": []}
    monkeypatch.setattr(C, "run", fake)
    s = Session(design=tmp_path, board="de10_lite")
    r = T.check(s, ["all"])
    assert got["vivado"] is None and got["scope"] == "rtl" and "lint" in got["names"] and "methodology" not in got["names"] and "xpm_sim" not in got["names"]
    assert "not available on this board" in r["output"]
    assert not T.check(s, ["methodology"])["ok"]
    T.check(Session(design=tmp_path, board="nexys_a7_100t"), ["all"])
    assert got["names"] == ["all"] and got["scope"] == "auto" and got["vivado"] is not None


def test_the_ip_library_is_not_offered_as_if_it_fitted(tmp_path):
    r = T.ip_lookup(Session(design=tmp_path, board="de10_lite"), action="search", query="fifo")
    assert not r["ok"] and "not available" in r["output"]


# ---- the bank ---------------------------------------------------------------------------------------------------------------------------

def test_the_family_follows_the_board_before_there_is_a_build_file(tmp_path):
    assert family_for_part("10M50DAF484C7G") == "max10"
    s = Session(design=tmp_path, board="de10_lite")
    assert s.family == "max10" and s.part == "10M50DAF484C7G"
    a = Session(design=tmp_path, board="nexys_a7_100t")
    assert a.family == "artix7" and a.part is None                      # unchanged


def bank():
    from agent.core.bank import DEFAULT_BANK, LocalBank
    if not (Path(DEFAULT_BANK) / "family" / "max10").is_dir():
        pytest.skip("the knowledge bank with the max10 layer is not here")
    return LocalBank()


def test_a_max10_session_gets_its_own_family_first_and_no_amd_unit():
    b = bank()
    rows = b.skills("de10_lite", "max10", ["cdc", "clocking", "timing-concepts"], part="10M50DAF484C7G")
    assert rows[0]["path"].startswith("family/max10/")
    cat = b.catalogue("de10_lite", "max10", part="10M50DAF484C7G")
    for r in rows + cat:
        assert not r["path"].startswith(("family/artix7", "family/zynq", "vendor/amd_", "vendor/ross", "vendor/vivado")), r["path"]
    old = b.skills("nexys_a7_100t", "artix7", ["cdc"], part="xc7a100tcsg324-1")
    assert not any("max10" in r["path"] for r in old)


def test_generic_notes_come_with_a_vendor_note(tmp_path):
    s = Session(design=tmp_path, board="de10_lite", bank=bank())
    assert "do not apply" in T.load_skill(s, sections=["cdc"])["output"][:600]
    s2 = Session(design=tmp_path, board="nexys_a7_100t", bank=s.bank)
    assert "do not apply on this board" not in T.load_skill(s2, sections=["cdc"])["output"][:600]


def test_the_architecture_check_names_no_macro_on_a_quartus_board():
    from flow.architecture import cdc_primitives
    q = cdc_primitives("quartus")
    assert "sync_2ff" in q and not [x for x in q if x.startswith("xpm_")] and "xpm_cdc_single" in cdc_primitives()
