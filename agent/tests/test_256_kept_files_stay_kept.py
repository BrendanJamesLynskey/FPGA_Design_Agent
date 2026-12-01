"""Brief 256 item 2: after a spec return rewinds the run, a role's write to a file the rewind kept is refused (the write tool, i.e. the role jail).

Brief 255 arm C (``results/255_gap_report_reach/records/C_r1``, run 20261130-233334-5687): the rewind to stage 2 listed 13 files as kept and 2 as redone;
``summary.json`` ``requirements.spec_return.kept_files_edited_anyway`` was 2 (``model.py`` and ``rtl/p3_crc_engine_top.sv``), because the lock was only a hash that
was compared afterwards. This replays that rewind with no model: the same keep and redo lists, the same file names."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from agent.core.security import PathJail, SecurityError
from agent.graph import specreturn as S
from agent.graph.roles import RoleJail

REC = Path(__file__).resolve().parents[2] / "results" / "255_gap_report_reach" / "records" / "C_r1"
# the impact record of the rewind (spec_returns.json, event G1, run 20261130-233334-5687)
KEEP = ["ARCHITECTURE.md", "architecture.yaml", "build.yaml", "data/jtag_bus.sv", "design.xdc", "model.py", "rtl/p3_crc_engine_core.sv", "rtl/p3_crc_engine_top.sv",
        "rtl/p3_reset_gen.sv", "rtl/xilinx_sim_stubs.sv", "tests/p3_analysis_links.py", "tests/test_b255_C_p3_r1_rtl.py", "verif/checkers/v_macros.svh"]
REDO = ["tests/p3_bench.py", "verif/testplan.yaml"]


@pytest.fixture()
def design(tmp_path):
    for rel in KEEP + REDO:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        src = REC / rel
        if src.is_file():
            shutil.copy(src, p)
        else:
            p.write_text(f"# stand-in for {rel}\n")
    S.lock_files(tmp_path, KEEP)
    return tmp_path


def jail(design, role):
    return RoleJail(PathJail(design), role)


def test_the_two_edits_of_arm_c_are_refused(design):
    before = {rel: (design / rel).read_bytes() for rel in ("model.py", "rtl/p3_crc_engine_top.sv")}
    with pytest.raises(SecurityError, match="model.py was kept by a spec return"):
        jail(design, "model").resolve("model.py", write=True)
    with pytest.raises(SecurityError, match="p3_crc_engine_top.sv was kept by a spec return"):
        jail(design, "rtl").resolve("rtl/p3_crc_engine_top.sv", write=True)
    assert {rel: (design / rel).read_bytes() for rel in before} == before and S.locked_edits(design) == []


def test_every_kept_file_is_refused_for_the_role_that_owns_it(design):
    for rel in KEEP:
        role = "rtl" if rel.startswith(("rtl/", "arch", "ARCH", "build.yaml", "design.xdc")) else "tests" if rel.startswith(("tests/", "verif/")) else "model" if rel == "model.py" else None
        if role is None:
            continue                                        # data/ is read-only for every role anyway
        with pytest.raises(SecurityError):
            jail(design, role).resolve(rel, write=True)


def test_the_files_the_rewind_lists_as_redone_may_be_written(design):
    for rel in REDO:
        assert jail(design, "tests").resolve(rel, write=True) == (design / rel).resolve()


def test_reads_are_not_affected(design):
    assert jail(design, "rtl").resolve("rtl/p3_crc_engine_top.sv").is_file()
    assert jail(design, "tests").resolve("model.py").is_file()


def test_a_later_rewind_that_lists_the_file_as_redone_frees_it(design):
    S.lock_files(design, [rel for rel in KEEP if rel != "model.py"])        # the next return's keep list replaces the lock
    assert jail(design, "model").resolve("model.py", write=True) == (design / "model.py").resolve()
    with pytest.raises(SecurityError):
        jail(design, "rtl").resolve("rtl/p3_crc_engine_top.sv", write=True)


def test_without_a_rewind_nothing_is_locked(tmp_path):
    (tmp_path / "rtl").mkdir()
    (tmp_path / "rtl" / "a.sv").write_text("x")
    assert jail(tmp_path, "rtl").resolve("rtl/a.sv", write=True)
    (tmp_path / "build" / "requirements").mkdir(parents=True)
    (tmp_path / "build" / "requirements" / "locked_files.json").write_text("not json")
    assert jail(tmp_path, "rtl").resolve("rtl/a.sv", write=True)


def test_the_message_says_how_to_get_the_file_changed(design):
    with pytest.raises(SecurityError) as e:
        jail(design, "rtl").resolve("rtl/p3_crc_engine_core.sv", write=True)
    assert "GAP_REPORT.yaml" in str(e.value) and "redone" in str(e.value)
