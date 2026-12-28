"""Brief 465: the timing exceptions a reused block needs are looked for in the build's own report (flow/reuse.py constraints_gate), and what a container
runner is given to read of the library. No tool runs; the reports are Vivado's (results/251_ce_sync/raw)."""

from __future__ import annotations

from pathlib import Path

import pytest

from flow import reuse

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "results" / "251_ce_sync" / "raw"
REAL = (RAW / "ce_2_2_2.000" / "exceptions_synth.rpt").read_text()


def _table(rows: list[tuple[str, ...]], width: int = 60) -> str:
    """The rows as report_exceptions prints them: fixed columns, a long cell broken anywhere."""
    names = ("Position", "From", "Through", "To", "Setup", "Hold", "Status")
    w = (8, width, 7, width, 14, 14, 6)
    out = ["  ".join(n.ljust(k) for n, k in zip(names, w)), "  ".join("-" * k for k in w)]
    for r in rows:
        cells = [[c[i:i + k] for i in range(0, len(c), k)] or [""] for c, k in zip(r, w)]
        for i in range(max(map(len, cells))):
            out.append("  ".join((c[i] if i < len(c) else "").ljust(k) for c, k in zip(cells, w)))
    return "\n".join(out) + "\n\n"


def _of(insts: list[str], m: int = 2, width: int = 60) -> list[tuple[str, ...]]:
    rows = []
    for u in insts:
        a, b = (f"[get_cells {{{' '.join(f'{u}/gen_stage[{i}].{g}.st_reg[{k}]' for k in range(3))}}}]" for i, g in ((0, "g_first"), (1, "g_next")))
        rows += [("3", "*", "*", f"[get_pins -quiet -of_objects {{{a[11:-1]}}} -filter {{REF_PIN_NAME == D}}]", "false", "false", ""),
                 ("4", a, "*", b, f"cycles={m}", "-", ""), ("5", a, "*", b, "-", f"cycles={m - 1}", "")]
    return rows


def test_vivados_report_is_read():
    rows = reuse.exception_rows(REAL)
    assert len(rows) == 3 and rows[0]["To"].endswith("-filter {REF_PIN_NAME == D}]")
    assert reuse._ce_sync_missing(rows, [{"M": 2}]) == ""
    assert "0 of 1" in reuse._ce_sync_missing(reuse.exception_rows((RAW / "xpm_2_1_2.000" / "exceptions_synth.rpt").read_text()), [{"M": 2}])
    assert reuse.exception_rows("no table here") == []


@pytest.mark.parametrize("width", range(20, 90, 7))
def test_the_instances_are_counted_wherever_a_cell_breaks(width):
    rows = reuse.exception_rows(_table(_of(["u_a", "u_top/g_sw.u_b"]), width))
    assert reuse._ce_sync_missing(rows, [{"M": 2}, {"M": 2}]) == ""
    assert "2 of 3 instances" in reuse._ce_sync_missing(rows, [{"M": 2}] * 3)


@pytest.mark.parametrize("drop, says", [(0, "false path"), (1, "multicycle"), (2, "multicycle")])
def test_each_missing_exception_is_named(drop, says):
    rows = _of(["u_a"])
    del rows[drop]
    got = reuse._ce_sync_missing(reuse.exception_rows(_table(rows)), [{"M": 2}])
    assert says in got and "0 of 1" in got


def test_a_wrong_count_of_clocks_is_missing_and_m_1_needs_no_multicycle():
    assert "M=2" in reuse._ce_sync_missing(reuse.exception_rows(_table(_of(["u_a"], m=3))), [{"M": 2}])
    assert reuse._ce_sync_missing(reuse.exception_rows(_table(_of(["u_a"])[:1])), [{"M": 1}]) == ""


def test_the_designer_is_told_what_the_build_writes():
    note, = reuse.constraint_notes(["pipe_reg", "ce_sync", "ce_sync"])
    assert note.startswith("ce_sync: the build") and "Do not write them" in note
    assert "timing exceptions" not in " ".join(reuse.inputs("ce_sync")["known_limits"])


def test_the_library_paths_of_a_design_are_those_of_its_own_blocks():
    got = reuse.library_paths({"blocks": [{"entry": "ce_sync"}, {"entry": "ce_sync"}, {"entry": "pipe_reg"}]})
    assert got[0] == reuse.IP / "ce_sync" and reuse.IP / "pipe_reg" in got and reuse.IP / "fir" not in got and len(got) == len(set(got))
    assert reuse.library_paths({}) == []


def test_a_false_path_that_the_designs_own_covers_counts(tmp_path, monkeypatch):
    """The first real build (fixtures/465_ce_sync): the XDC has a false path from the switches, so Vivado lists the block's own as overridden by it."""
    fix = ROOT / "flow" / "tests" / "fixtures" / "465_ce_sync"
    monkeypatch.setattr(reuse, "load_record", lambda d: {"blocks": [{"entry": "ce_sync"}]})
    monkeypatch.setattr(reuse, "instances", lambda d, r: ([("u_sync", "ce_sync", {"W": 8, "STAGES": 2, "M": 2, "INIT": 0})], ""))
    for f in fix.glob("*.rpt"):
        (tmp_path / f.name).write_text(f.read_text())
    assert reuse.constraints_gate(tmp_path, tmp_path) == []
    ign = tmp_path / "exceptions_ignored_synth.rpt"
    text = ign.read_text()
    for other in (text.replace("overridden path by FP 3", "overridden path by MCP 3"), text.replace("Totally overridden path by FP 3", "Non-existent path             "), None):
        ign.unlink() if other is None else ign.write_text(other)
        got = reuse.constraints_gate(tmp_path, tmp_path)
        assert got and "false path" in got[0]["why"] and "multicycle path between the stages (" not in got[0]["why"], got


def test_the_exceptions_gate_lists_that_row_and_fails_every_other():
    from flow import exceptions_check as ec
    rows = reuse.exception_rows((ROOT / "flow" / "tests" / "fixtures" / "465_ce_sync" / "exceptions_ignored_synth.rpt").read_text())
    assert len(rows) == 1
    row = {**rows[0], "position": int(rows[0]["Position"])}
    assert ec.is_ce_sync_first_stage(row, 5, {6})
    for bad in ({**row, "Status": "Non-existent path"}, {**row, "Status": "Totally overridden path by CG 3"}, {**row, "From": "[get_ports {SW[*]}]"},
                {**row, "To": row["To"].replace("gen_stage[0].g_first.st_reg[7]", "gen_stage[1].g_next.st_reg[7]")},
                {**row, "To": "[get_pins {u_x/q_reg/D}]"}, {**row, "Setup": "cycles=2"}):
        assert not ec.is_ce_sync_first_stage(bad, 5, {6}), bad
    assert not ec.is_ce_sync_first_stage(row, 6, {6}), "a line of the design's own XDC"
    assert not ec.is_ce_sync_first_stage(row, 5, {3, 6}), "the row that covers it is itself ignored"
