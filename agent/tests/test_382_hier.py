"""Brief 382 without a simulator: the contract checker, the role walls, what the routing does with a broken contract, and that a design without ``--hier on``
is untouched. The simulations are in ``test_382_hier_rtl.py``."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml

from agent.core.security import PathJail, SecurityError
from agent.graph import hier
from agent.graph.roles import RoleJail, tools_of
from agent.graph.stages import MACHINE, classify, exit_check
from flow import architecture, contracts

EX = Path(__file__).resolve().parent / "fixtures" / "382_hpipe"
GOOD = contracts.load(EX)
SPEC = yaml.safe_load((EX / "spec.yaml").read_text())
ARCH = yaml.safe_load((EX / "architecture.yaml").read_text())
IDS = contracts.requirement_ids(SPEC)


def _errors(change) -> str:
    d = copy.deepcopy(GOOD)
    change(d)
    return "\n".join(contracts.check_contracts(d, ARCH, IDS))


def _iface(d, name):
    return next(f for f in d["interfaces"] if f["name"] == name)


def test_the_example_contract_is_accepted():
    assert contracts.check_contracts(GOOD, ARCH, IDS) == []


@pytest.mark.parametrize("change, says", [
    (lambda d: _iface(d, "s0").pop("handshake"), "'handshake' must be"),
    (lambda d: _iface(d, "s0")["signals"][0].pop("width"), "'width' must be"),
    (lambda d: _iface(d, "s0")["signals"][0].pop("driver"), "'driver'"),
    (lambda d: _iface(d, "s0")["signals"][0].pop("reset"), "'reset' must be the value"),
    (lambda d: _iface(d, "s0")["signals"][2].update(reset=999), "does not fit"),
    (lambda d: _iface(d, "s0").pop("stall"), "who may stall"),
    (lambda d: _iface(d, "s0").pop("ordering"), "'ordering' must be"),
    (lambda d: _iface(d, "s0").pop("errors"), "'errors' must be"),
    (lambda d: _iface(d, "s0").update(errors={"behaviour": "flag"}), "needs 'signal'"),
    (lambda d: _iface(d, "s0").update(stall={"who": "none"}), "contradicts 'stall.who"),
    (lambda d: _iface(d, "s0")["signals"].pop(1), "needs a signal with role ready"),
    (lambda d: _iface(d, "s0")["signals"][1].update(driver="from"), "driven by 'to'"),
    (lambda d: _iface(d, "beat").update(signals=_iface(d, "beat")["signals"] + [{"name": "rdy", "role": "ready", "width": 1, "driver": "to", "reset": "any"}]),
     "contradicts a signal with role ready"),
    (lambda d: _iface(d, "s0").update(to="nobody"), "must be a block"),
    (lambda d: d["interfaces"].remove(_iface(d, "s1")), "has no contract"),
    (lambda d: _iface(d, "s1").update(to="formatter"), "architecture.yaml joins"),
    (lambda d: _iface(d, "s2")["ports"]["to"].update(data="beat"), "already driven"),
    (lambda d: d["blocks"][0].update(requirements=["R9"]), "R9 is not in spec.yaml"),
    (lambda d: d["blocks"].pop(), "has no contract block"),
    (lambda d: d["blocks"][0].update(files=["../x.sv"]), "under rtl/"),
    (lambda d: (d["blocks"][1].update(domain="other"), None)[1], "cannot cross clock domains"),
])
def test_a_missing_or_contradictory_contract_is_refused(change, says):
    assert says in _errors(change)


def test_the_requirement_map_lists_what_no_block_holds():
    d = copy.deepcopy(GOOD)
    d["blocks"][0]["requirements"] = []
    m = contracts.requirement_map(d, SPEC)
    assert m["whole_only"] == ["R6"] and m["no_block_and_not_whole"] == ["R1"]


def test_a_block_packet_has_the_block_s_slice_and_nothing_else():
    text = contracts.block_packet(GOOD, SPEC, "summer")
    p = yaml.safe_load(text)
    assert [f["name"] for f in p["interfaces"]] == ["s1", "s2"] and [r["id"] for r in p["requirements"]] == ["R3"]
    assert {s["port"]: s["direction"] for s in p["interfaces"][1]["signals"]} == {"m_valid": "output", "m_ready": "input", "m_sum": "output"}
    assert "rtl/" not in text and "formatter" not in text
    rest = yaml.safe_load(contracts.integration_packet(GOOD, SPEC))
    assert [r["id"] for r in rest["requirements_between_blocks"]] == ["R6"] and "rtl/" not in contracts.integration_packet(GOOD, SPEC)


def test_monitors_cover_every_block_end_and_link(tmp_path):
    mons, wires = contracts.monitor_plan(GOOD, "hpipe")
    assert len(mons) == 11 and [f["name"] for f in wires] == ["s0", "s1", "s2", "beat"]
    assert [f["name"] for f, _, _ in contracts.monitor_plan(GOOD, "accum")[0]] == ["s1", "s2"]
    assert contracts.monitor_plan(GOOD, "some_other_top") == ([], [])
    assert contracts.monitor_sources(EX, "hpipe", "icarus", tmp_path) == ([], [], [])        # no marker: nothing added


def test_violations_are_read_and_owned():
    log = ("x\nFDA_CONTRACT error: violation iface=s1 side=to at=summer rule=payload_stable signal=data time=1\n"
           "FDA_CONTRACT error: violation iface=cmd side=to at=input_reg rule=held signal=valid time=2\n")
    a, b = contracts.violations(log)
    assert contracts.owner_of(GOOD, a) == ("rtl", "doubler")                  # the producer's data, whichever end saw it move
    assert contracts.owner_of(GOOD, a, under_test="summer") == ("bench", "summer")
    assert contracts.owner_of(GOOD, b) == ("tests", None)                     # the whole design's bench drives the top's inputs
    assert contracts.owner_of(GOOD, {**a, "rule": "wiring"}) == ("rtl", None)


def test_routing_names_a_block_or_an_interface_and_drops_the_whole_bench_s_guess():
    ev = {"lint": {"ok": True}, "contract": {"ok": True}, "simulate": {"ok": False, "kind": "blocks"}, "verif": {}, "constants": {"findings": []},
          "blocks": {"ok": False, "blocks": {"doubler": {"ok": False, "block": "doubler", "owner": "rtl", "why": "t: wrong", "log": "", "tags": ["x"]},
                                             "summer": {"ok": False, "block": "summer", "owner": "bench", "why": "asserts nothing", "log": "", "tags": ["y"]}}}}
    owners, sig = hier.stage2_owners(ev)
    assert set(owners) == {"rtl", "blocktests"} and owners["blocktests"][0].startswith("[block summer]") and "rtl:block:doubler" in sig
    stage2 = MACHINE[2]
    lines = hier.gate_lines(ev)
    assert len(lines) == 2 and classify(stage2, lines) == "rtl"
    assert not exit_check(stage2, {**ev, "stage_rtl": {}})[0]


def test_stage_1_refuses_a_bad_contract_and_a_run_without_the_switch_has_no_such_line():
    ev = {"contracts": {"ok": False, "errors": ["interface s0 has no contract"]}}
    assert any(x.startswith("interface contract:") for x in exit_check(MACHINE[1], ev)[1])
    assert not any("contract:" in x for x in exit_check(MACHINE[1], {})[1])


def test_walls(tmp_path):
    d = tmp_path / "design"
    for f in ("rtl/a.sv", "blocktests/doubler_bench.py", "blocktests/summer_bench.py", "spec.yaml", "build/hier/block_packet.yaml"):
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text("x\n")
    (d / "build/hier/current_block").write_text("doubler")
    base = PathJail(d)
    author, verifier, designer = (RoleJail(base, r) for r in ("blocktests", "tests", "rtl"))
    author.resolve("build/hier/block_packet.yaml")
    author.resolve("blocktests/doubler_bench.py", write=True)
    for rel, write in (("rtl/a.sv", False), ("spec.yaml", False), ("blocktests/summer_bench.py", False), ("blocktests/x.py", True), ("rtl/a.sv", True)):
        with pytest.raises(SecurityError):
            author.resolve(rel, write)
    for rel, write in (("blocktests/doubler_bench.py", False), ("blocktests/doubler_bench.py", True), ("rtl/a.sv", False), ("contracts.yaml", True)):
        with pytest.raises(SecurityError):
            verifier.resolve(rel, write)
    with pytest.raises(SecurityError):
        designer.resolve("blocktests/doubler_bench.py", write=True)
    with pytest.raises(SecurityError):
        designer.resolve("contracts.yaml", write=True)                        # not a --hier on design: refused as before
    hier.mark(d)
    designer.resolve("contracts.yaml", write=True)
    (d / "build/approvals").mkdir(parents=True)
    (d / "build/approvals/architecture.json").write_text("{}")
    with pytest.raises(SecurityError):
        designer.resolve("contracts.yaml", write=True)                        # approved: frozen with the architecture
    assert tools_of("blocktests") == {"read_file", "write_file"}


def test_without_the_switch_the_approval_digest_is_what_it_was(tmp_path):
    shutil.copytree(EX, tmp_path / "d", ignore=shutil.ignore_patterns("build", "__pycache__"))
    d = tmp_path / "d"
    before = architecture.digest(d)
    (d / "contracts.yaml").write_text("anything\n")
    assert architecture.digest(d) == before and architecture.approved_files(d) == architecture.FILES
    hier.mark(d)
    assert architecture.digest(d) != before


def test_the_switch_is_off_by_default_and_refuses_what_it_cannot_do(monkeypatch):
    from types import SimpleNamespace

    from agent.graph import run as gr
    assert gr.Config.__dataclass_fields__["hier"].default == "off"
    monkeypatch.setattr(hier, "_p", lambda name: "stub")
    cfg = SimpleNamespace(hier="on", services=("req", "design", "verif"), hdl="sv", concurrency="off")
    assert hier.refusals(cfg) == []
    cfg.hdl, cfg.concurrency, cfg.services = "vhdl", "on", ("design",)
    assert len(hier.refusals(cfg)) == 3
    assert hier.refusals(SimpleNamespace(hier="off", services=(), hdl="vhdl", concurrency="on")) == []


def test_the_real_tool_server_starts_for_the_block_author(tmp_path):
    """The Claude Code arm starts a tool server process per role: it must accept the new role and hold the same wall (brief 375's lesson)."""
    import os
    import sys

    anyio = pytest.importorskip("anyio")
    pytest.importorskip("mcp")
    from mcp import Client
    from mcp.client.stdio import StdioServerParameters, get_default_environment

    from agent import access
    from agent.core.replay import make_workdir
    from agent.core.session import ROOT
    key = os.environ.get("FDA_ACCESS_KEY") or access.read_dotenv(access.ENV_FILE)
    if access.load_entries(None) is not None and not key:
        pytest.skip("access gate armed and no FDA_ACCESS_KEY here")
    wd = make_workdir(tmp_path / "root", "t1_dimmer_counter")
    (wd / "build" / "hier").mkdir(parents=True, exist_ok=True)
    (wd / "build" / "hier" / "block_packet.yaml").write_text("block: doubler\n")
    (wd / "build" / "hier" / "current_block").write_text("doubler")
    env = {**get_default_environment(), "FDA_ALLOW_HOST_SANDBOX": "1", **({"FDA_ACCESS_KEY": key} if key else {}), **({"FDA_KNOWLEDGE": os.environ["FDA_KNOWLEDGE"]} if os.environ.get("FDA_KNOWLEDGE") else {})}

    async def go():
        params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env=env,
                                       args=["-m", "agent.mcp_server", "--by-hand", "--design", str(wd), "--role", "blocktests", "--stage", "rtl-design-creation",
                                             "--tools", "read_file,write_file"])
        async with Client(params) as c:
            names = [t.name for t in (await c.list_tools()).tools]
            ok = await c.call_tool("read_file", {"path": "build/hier/block_packet.yaml"})
            no = await c.call_tool("read_file", {"path": "spec.yaml"})
            return names, str(ok.content), str(no.content)

    names, ok, no = anyio.run(go)
    assert sorted(names) == ["read_file", "write_file"] and "block: doubler" in ok and "may not read" in no
