"""Brief 356 B: which end of an indexed row (seven-segment digits, LEDs, switches) is on the left is a fact of the board. It is in ``board.yaml``
(``left_to_right``) with the page or figure it was read from, and every role that writes the specification, the model, the tests or the RTL is given it.
Offline: no model is called; every call is caught at ``run_subagent``."""
from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core import boards
from agent.core.runner import RunResult
from agent.core.session import ROOT
from flow import board_catalogue as cat

T1 = ROOT / "designs" / "t1_dimmer_counter"
CAT = cat.load()
WITH = [b for b in CAT if (yaml.safe_load((ROOT / "boards" / b / "board.yaml").read_text()) or {}).get("left_to_right")]


def board_ports(b: str) -> set[str]:
    from agent.core.constraints import parse_xdc
    y = yaml.safe_load((ROOT / "boards" / b / "board.yaml").read_text())
    if y.get("master_pins"):
        from flow.quartus import project as qp
        return set(qp.board_pins(b))
    return set(parse_xdc((ROOT / "boards" / b / y["master_xdc"]).read_text())[0]) if y.get("master_xdc") else set()


def test_the_left_digit_of_the_nexys_a7_is_an7_and_the_figure_is_named() -> None:
    row = next(r for r in boards.left_to_right("nexys_a7_100t")["rows"] if r["left"].startswith("AN"))
    assert (row["left"], row["right"]) == ("AN[7]", "AN[0]") and "Figure 9.1" in row["from"] and "Reference Manual" in row["from"]


def test_every_board_states_its_rows_or_lists_what_is_not_stated() -> None:
    """A board with an indexed row of LEDs, switches, buttons or digits either gives its order with a source or lists it as not stated."""
    for b in CAT:
        rows = {re.sub(r"\[?\d+\]?$|\d+\[\d+\]$", "", p) for p in board_ports(b) if re.fullmatch(r"(?i)(led|ledr|ld|sw|btn|key|an)\[\d+\]|HEX\d\[0\]", p)}
        po = boards.left_to_right(b)
        named = {re.sub(r"\[?\d+\]?$", "", r["left"]) for r in po.get("rows", [])} | {n["row"] for n in po.get("not_stated", [])}
        assert rows <= named, f"{b}: no physical order, and not listed as not stated: {sorted(rows - named)}"


@pytest.mark.parametrize("b", WITH)
def test_the_rows_are_real_ports_with_a_source(b: str) -> None:
    ports = board_ports(b)
    for r in boards.left_to_right(b).get("rows", []):
        for end in (r["left"], r["right"]):
            assert end in ports or f"{end}[0]" in ports, f"{b}: {end} is not a port of the board"
        assert re.search(r"(?i)figure|photograph|page", r["from"]) and r["what"], r
        assert re.sub(r"\d+", "", r["left"]) == re.sub(r"\d+", "", r["right"]) and r["left"] != r["right"], r
    for n in boards.left_to_right(b).get("not_stated", []):
        assert n["reason"]


def test_a_board_with_no_record_adds_nothing() -> None:
    assert boards.left_to_right_note("no_such_board") == "" and boards.left_to_right_note("adalm_pluto") == ""


def test_the_note_says_which_end_is_left_and_what_is_not_known() -> None:
    n = boards.left_to_right_note("nexys_a7_100t")
    assert "leftmost AN[7], rightmost AN[0]" in n and "Figure 9.1" in n
    n = boards.left_to_right_note("pynq_z2")
    assert "leftmost" not in n and "does not say" in n and "led" in n


# --- every role is given it ---------------------------------------------------------------------------------------------------------------------

class OkRunner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, f"{kind}: ok", "", 0.0)


@pytest.fixture
def runtime(monkeypatch):
    from agent.graph import run as gr
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    from flow import architecture as am
    monkeypatch.setattr(am, "approval_status", lambda d: (True, ""))

    def make(board: str):
        return gr, gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", board=board), lambda *a, **k: None, runner=OkRunner())
    yield make
    shutil.rmtree(runs, ignore_errors=True)


def requests(gr, rt, monkeypatch) -> dict[str, list[str]]:
    seen: dict[str, list[str]] = {}

    def fake(rt_, role, prompt, allowed=(), repair=False):
        seen.setdefault(role, []).append(prompt)
        return {}
    monkeypatch.setattr(gr, "run_subagent", fake)
    for role, stage in (("clarify", 0), ("model", 2), ("tests", 2), ("rtl", 1), ("rtl", 2)):
        rt.session.stage = gr.MACHINE[stage].name
        gr.run_role(rt, role, f"REQUEST OF {role}", gr.role_allowed(role, stage))
    return seen


def test_the_text_arrives_in_every_roles_request(runtime, monkeypatch) -> None:
    gr, rt = runtime("nexys_a7_100t")
    seen = requests(gr, rt, monkeypatch)
    assert set(seen) == {"clarify", "model", "tests", "rtl"}
    for role, prompts in seen.items():
        for p in prompts:
            assert p.startswith(f"REQUEST OF {role}") and p.count("leftmost AN[7], rightmost AN[0]") == 1, role


def test_another_board_gets_its_own_order(runtime, monkeypatch) -> None:
    gr, rt = runtime("de10_lite")
    for prompts in requests(gr, rt, monkeypatch).values():
        assert all("leftmost HEX5, rightmost HEX0" in p and "AN[7]" not in p for p in prompts)


def test_a_whole_stage_two_visit_gives_it_to_all_three_writers(runtime, monkeypatch) -> None:
    """Through ``node_work``, not a direct call: the model, tests and RTL writers of stage 2, and the Clarifier of stage 0."""
    gr, rt = runtime("nexys_a7_100t")
    seen: dict[str, str] = {}
    monkeypatch.setattr(gr, "run_subagent", lambda r, role, prompt, allowed=(), repair=False: seen.__setitem__(role, prompt) or {})
    monkeypatch.setattr(gr, "_rt", lambda state: rt)
    shutil.copy(T1 / "spec.yaml", rt.design / "spec.yaml")
    for stage in (0, 2):
        gr.node_work({"stage": stage, "visits": {}, "design": str(rt.design)})
    assert set(seen) >= {"clarify", "model", "tests", "rtl"}
    assert all("leftmost AN[7], rightmost AN[0]" in p for p in seen.values()), {k: "leftmost AN[7]" in v for k, v in seen.items()}


def test_the_block_is_not_read_as_an_ethernet_phy(tmp_path) -> None:
    """The settings interview proposes every board key with "phy" in its name as a PHY; the block's first name, "physical" order, was one."""
    from agent.graph import settings
    f = tmp_path / "pkg"
    f.mkdir()
    assert settings.propose(f, "nexys_a7_100t")["settings"]["phys"]["value"] is None
