"""Brief 471: a crossing counts as synchronised only when the design marked its first register.

The timing analyser lists every register that is fed from another clock and feeds one more register as a possible synchroniser. The property: a listed register that nobody
marked never passes as a synchroniser, whatever the netlist looks like, and a report that does not say who marked it is "not judged". The report texts are SYNTHETIC, in
Quartus's layout. The real builds are ``flow/quartus/proof/faults/f45`` to ``f47``; the last test judges them where they exist.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.graph import stages as ST  # noqa: E402
from flow import checks as C  # noqa: E402
from flow.quartus import crossings as X  # noqa: E402
from flow.quartus import gates as QG  # noqa: E402
from flow.quartus import held_data as H  # noqa: E402
from flow.quartus import structure as S  # noqa: E402
from flow.tests import test_458_quartus_crossings as T458  # noqa: E402
from flow.tests import test_460_quartus_settle as T460  # noqa: E402
from flow.tests import test_71b_reset_elab as T71  # noqa: E402

BIG, NONE, LISTED, MARKED = T458.BIG, T458.NONE, T458.LISTED, T458.MARKED
failed, why, build = T458.failed, T458.why, T458.build
BITS = range(4)


def bus(control: bool, how=LISTED) -> dict:
    """A 4-bit value into two rows of registers, all listed as chains, beside a marked one-bit synchroniser s1. ``control``: the value is taken on s2."""
    lines = [*T458.TWO, "XING\tca\tcb\tcut\treq\ts1\t0", "FAN\ts1\ts2", "FIN\ts1\treq", "OUT\tLEDR[0]"]
    for i in BITS:
        lines += [f"XING\tca\tcb\tcut\tv[{i}]\ta[{i}]\t0", f"FAN\ta[{i}]\tb[{i}]", f"FIN\ta[{i}]\tv[{i}]" + ("\ts2" if control else "")]
    return {"lines": lines, "metastability": T458.meta(*[{"s1": BIG, **{f"a[{i}]": NONE for i in BITS}}] * 3, how={f"a[{i}]": how for i in BITS}),
            "clock_transfers": T458.xfer(("ca", "cb"))}


# ---- the mark decides ---------------------------------------------------------------------------------------------------------------------

def test_a_listed_bit_that_nobody_marked_fails_and_both_registers_are_to_be_marked(tmp_path):
    a = T458.crossing(NONE)
    a["metastability"] = T458.meta(*[{"s1": NONE}] * 3, how=LISTED)
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS}
    assert "t_q (ca) to s1 (cb)" in why(r, X.CROSSINGS) and "mark both with " + X.MARK in why(r, X.CROSSINGS)
    ok, fails = ST._stage_pass(r, "post_route")
    assert not ok and X.MARK in fails[0] and ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) == "rtl"      # the role that mends it reads the advice


def test_a_bare_value_in_two_rows_fails_once_and_is_not_told_to_mark_its_bits(tmp_path):
    r = build(tmp_path, **bus(control=False))
    found = r["stages"]["post_route"]["findings"][X.CROSSINGS]
    assert failed(r) == {X.CROSSINGS} and len(found) == 1
    assert "one of 4 bits" in found[0] and "Do not mark its registers" in found[0] and X.MARK not in found[0] and "handshake" in found[0]


def test_every_bit_of_a_bare_value_is_answered_as_failing(tmp_path):
    r = T460.run(tmp_path, *(("D101", f"v[{i}]") for i in BITS), **bus(control=False))
    assert failed(r) == {X.CROSSINGS} and all(f"v[{i}]" in r["not_judged"][S.CDC] for i in BITS)


def test_a_listed_value_behind_a_synchronised_control_goes_to_the_simulation(tmp_path):
    r = build(tmp_path, **bus(control=True))
    assert failed(r) == {X.CROSSINGS} and H.EVIDENCE in why(r, X.CROSSINGS) and "mark" not in why(r, X.CROSSINGS)
    assert r["stages"]["post_route"]["crossings"]["crossings"]["held"] == [f"v[{i}] to a[{i}]" for i in BITS]
    d = tmp_path / "build"
    sha = json.loads((d / "prepare.json").read_text())["sources_sha256"]
    for said, gate in (("held", True), ("moved", False), ("few", False)):
        (d / H.EVIDENCE).write_text(json.dumps({"sources_sha256": sha, "rows": [{"pairs": [f"v[{i}] to a[{i}]" for i in BITS], "verdict": said, "text": "said"}]}))
        r = QG.evaluate(d)
        assert r["gates"][X.CROSSINGS] is gate
        assert r["gates"][X.MTBF] is True                                                      # the value's bits need no mark and no figure


def test_a_control_that_nobody_marked_is_no_synchronised_control(tmp_path):
    a = bus(control=True)
    a["metastability"] = T458.meta(*[{"s1": NONE, **{f"a[{i}]": NONE for i in BITS}}] * 3, how=LISTED)
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS} and not r["stages"]["post_route"]["crossings"]["crossings"]["held"]


def test_marks_in_one_operating_condition_only_are_no_mark(tmp_path):
    a = T458.crossing()
    a["metastability"] = T458.meta({"s1": BIG}) + T458.meta({"s1": NONE}, how=LISTED) + T458.meta({"s1": BIG})
    assert failed(build(tmp_path, **a)) == {X.CROSSINGS}


def test_a_marked_chain_of_one_register_fails(tmp_path):
    a = T458.crossing()
    a["metastability"] = T458.meta(*[{"s1": BIG}] * 3, stages=1)
    r = build(tmp_path, **a)
    assert failed(r) == {X.CROSSINGS} and "has 1 register and needs 2" in why(r, X.CROSSINGS)


@pytest.mark.parametrize("kw", [{"how": None}, {"how": "Something new"}, {"stages": None}])
def test_a_mark_that_cannot_be_read_is_not_judged_and_never_a_pass(tmp_path, kw):
    a = {**T458.crossing(), "metastability": T458.meta(*[{"s1": BIG}] * 3, **kw)}
    r = build(tmp_path, **a)
    assert not failed(r) and X.CROSSINGS not in r["gates"] and X.UNREAD_MARK in r["not_judged"][X.CROSSINGS]
    assert failed(build(tmp_path / "c", **{**a, "lines": [x.replace("FAN\ts1\ts2", "FAN\ts1\ts2\tpeek") for x in a["lines"]]})) == {X.CROSSINGS}      # what can be seen still fails
    r = T460.run(tmp_path / "b", ("D101", "t_q"), **a)
    assert failed(r) == {S.CDC} and X.UNREAD_MARK in T460.named(r)                              # and a finding of Design Assistant stays without an answer


def test_related_clocks_that_are_cut_need_a_marked_synchroniser(tmp_path):
    for n, (how, gate) in enumerate(((MARKED, True), (LISTED, False), (None, None))):
        a = T458.crossing()
        a["lines"][1] = "CLOCK\tcb\tgenerated\tca\tpll|clk[0]"
        a["metastability"] = T458.meta(*[{"s1": BIG}] * 3, how=how)
        r = build(tmp_path / str(n), **a)
        assert r["gates"].get(X.TRANSFERS) is gate and (gate is not None or X.UNREAD_MARK in r["not_judged"][X.TRANSFERS])


# ---- reset synchronisers ------------------------------------------------------------------------------------------------------------------

RESET = "PIN\tSW[0]\nCLR\tSW[0]\tq[0]\tq[1]\nREG\tq[0]\tq[1]\nREG\tq[1]\tuser\nEND\n"


def test_a_reset_synchroniser_without_a_chain_is_named_and_changes_no_verdict(tmp_path):
    sdc = "set_false_path -from [get_ports {SW[0]}]\n"
    r = build(tmp_path, sdc=sdc, net=RESET, **T458.crossing())
    assert not failed(r) and r["gates"][X.MTBF] is True and "SW[0] into q[0]" in r["not_judged"][X.RESET_MTBF] and "q[1]" not in r["not_judged"][X.RESET_MTBF]
    assert r["stages"]["post_route"]["crossings"]["mtbf"]["resets_without_chain"] == ["SW[0] into q[0]"]
    a = {**T458.crossing(), "metastability": T458.meta(*[{"s1": BIG, "q[0]": BIG}] * 3)}
    assert X.RESET_MTBF not in build(tmp_path / "b", sdc=sdc, net=RESET, **a)["not_judged"]


ALTERA = '(* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)'
AMD = '(* ASYNC_REG = "TRUE" *)'


def resets(tmp: Path, rtl: str, board: str) -> list[dict]:
    d = T71._design(tmp, {"rtl/x.sv": rtl + T71.SYNC_TOP, "architecture.yaml": "reset:\n  synchronisers: [syn]\n"})
    b = d / "build.yaml"
    b.write_text("\n".join(x for x in b.read_text().splitlines() if not x.startswith(("board:", "part:"))) + f"\nboard: {board}\n")
    r = C.run_one("resets", d, "rtl", root=d)
    assert r["parts"]["source"] == "ran"
    return [f for f in r["findings"] if f["blocking"]]


@T71.needs_tool
def test_the_reset_rule_takes_alteras_mark_on_a_quartus_board_only(tmp_path):
    right = T71.SYNC_OK.replace(AMD, ALTERA)
    assert right != T71.SYNC_OK
    assert not resets(tmp_path / "a", right, "de10_lite")
    assert {f["rule"] for f in resets(tmp_path / "b", right, "nexys_a7_100t")} == {"HDL-RST-01"}
    for n, wrong in enumerate((T71.SYNC_OK.replace(AMD, ""), right.replace("FORCED_IF_ASYNCHRONOUS", "OFF"), T71.SYNC_DECOY.replace(AMD, ALTERA))):
        assert {f["rule"] for f in resets(tmp_path / f"w{n}", wrong, "de10_lite")} == {"HDL-RST-01"}


# ---- the local builds ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name,gate", [("f45_bus_in_two_rows", X.CROSSINGS), ("f46_synchroniser_not_marked", X.CROSSINGS), ("f47_handshake_value", None)])
def test_local_builds_meet_their_expectation(name, gate):
    assert (T458.FAULTS / name / "build.yaml").is_file()
    d = T458.FAULTS / name / "build" / "base"
    if not (d / "crossings.txt").is_file():
        pytest.skip("no local build")
    if gate is None and not (d / H.EVIDENCE).is_file():
        pytest.skip("flow/quartus/held_data.py has not run on the local build")
    assert failed(QG.evaluate(d)) == ({gate} if gate else set())
