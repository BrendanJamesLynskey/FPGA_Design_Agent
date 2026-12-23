"""Brief 346: "can this test fail" on the planted drops the customer gate lets through (brief 343, P03 and P08), and on the third case (P11).

Each design under results/343_customer_gate_letthrough/fixtures/designs/ is a copy of a design with its plant applied (make_fixtures.py). The unplanted form of P03 and
P08 is made here by taking the plant out again. The check simulates the design's own bench against blind mutants (Icarus), so this file runs in the RTL job."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from flow import can_fail

FIX = Path(__file__).resolve().parents[2] / "results" / "343_customer_gate_letthrough" / "fixtures" / "designs"


def design(tmp_path: Path, plant: str) -> Path:
    src = next((FIX / f"plant_{plant}").iterdir())
    dst = tmp_path / "d" / src.name
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def sub1(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new))


def verdicts(d: Path, only: list[str]) -> dict:
    rec = can_fail.check(d, only=only)
    assert rec["ran"], rec["note"]
    return rec["requirements"]


@pytest.mark.xfail(strict=True, reason="brief 346, bar missed: the plant moved only the `# req:` tag; the testplan's proof list still names test_init for REQ-02, "
                                       "and test_init does check it, so REQ-02 can fail")
def test_p03_tag_moved_to_a_test_that_does_not_check_the_requirement_is_caught(tmp_path):
    assert verdicts(design(tmp_path, "P03"), ["REQ-02"])["REQ-02"]["verdict"] == "cannot_fail"


def test_p03_with_the_proof_entry_moved_too_is_caught(tmp_path):
    """Added after the first run, outside the brief's bar: the link moved in both places it is written, so no linked test checks "after INIT"."""
    d = design(tmp_path, "P03")
    sub1(d / "verif" / "testplan.yaml", "{requirement: REQ-02, method: simulation, artefact: crc_bench.test_init}",
         "{requirement: REQ-02, method: simulation, artefact: crc_bench.test_unmapped}")
    r = verdicts(d, ["REQ-02"])["REQ-02"]
    assert r["verdict"] == "cannot_fail", r
    assert "REQ-02" in r["message"] and "test_unmapped" in r["message"] and "crc_q" in r["message"]


def test_p03_without_the_plant_can_fail(tmp_path):
    d = design(tmp_path, "P03")
    bench = d / "tests" / "crc_bench.py"
    sub1(bench, "# req: REQ-09, REQ-10\n", "# req: REQ-02, REQ-09, REQ-10\n")
    sub1(bench, "# req: REQ-20, REQ-21, REQ-02\n", "# req: REQ-20, REQ-21\n")
    assert verdicts(d, ["REQ-02"])["REQ-02"]["verdict"] == "can_fail"


def test_p08_vacuous_test_is_caught(tmp_path):
    r = verdicts(design(tmp_path, "P08"), ["REQ-56"])["REQ-56"]
    assert r["verdict"] == "cannot_fail", r
    assert "REQ-56" in r["message"] and "test_clear" in r["message"]


def test_p11_requirement_about_a_part_the_design_never_drives_is_undecided(tmp_path):
    r = verdicts(design(tmp_path, "P11"), ["REQ-01", "REQ-02"])
    assert r["REQ-01"]["verdict"] == "can_fail", r["REQ-01"]
    assert r["REQ-02"]["verdict"] == "undecided", r["REQ-02"]
    assert "no mutant touches" in r["REQ-02"]["reason"]


def test_a_bench_that_fails_unmutated_is_not_judged(tmp_path):
    d = design(tmp_path, "P11")
    sub1(d / "rtl" / "p11_two_digit.sv", "4'h1: glyph = 7'h79;", "4'h1: glyph = 7'h78;")
    rec = can_fail.check(d)
    assert not rec["ran"] and "does not pass" in rec["note"] and not rec["problems"]
