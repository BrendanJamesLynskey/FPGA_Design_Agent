"""Brief 299: build.yaml ``place_directive`` (the -directive of place_design). The default, a build without the key, is the build as it was."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from flow import gates, manifest, prepare

ROOT = Path(__file__).resolve().parents[2]
DESIGN = "designs/t1_dimmer_counter"


def _prepare(tmp: Path, capsys: pytest.CaptureFixture[str], design: str = DESIGN) -> dict:
    assert prepare.main([design, "--variant", "base", "--out", str(tmp)]) == 0
    return json.loads(capsys.readouterr().out)


def test_absent_or_empty_key_is_the_plain_command() -> None:
    assert prepare.place_directive({}) == "" and prepare.place_directive({"place_directive": None}) == "" and prepare.place_directive({"place_directive": ""}) == ""


@pytest.mark.parametrize("name", prepare.PLACE_DIRECTIVES)
def test_listed_names_pass(name: str) -> None:
    assert prepare.place_directive({"place_directive": name}) == name


@pytest.mark.parametrize("bad", ["explore", "AggressiveExplore", "Explore; exec rm x", "Explore -no_psip", 3, ["Explore"]])
def test_other_values_are_refused(bad: object) -> None:
    with pytest.raises(SystemExit):
        prepare.place_directive({"place_directive": bad})


def test_default_build_has_no_directive_line_and_the_old_inputs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rec = _prepare(tmp_path, capsys)
    text = (tmp_path / "inputs.tcl").read_text()
    assert "place_directive" not in text and rec["place_directive"] is None
    assert text.rstrip().splitlines()[-1].startswith("set ") and "set timing_margin_ns 0" in text


def test_key_gives_the_tcl_line_and_the_record(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = ROOT / "designs" / "_t299_place_directive"
    try:
        shutil.copytree(ROOT / DESIGN, d, ignore=shutil.ignore_patterns("build", "__pycache__"))
        b = d / "build.yaml"
        b.write_text(b.read_text() + "place_directive: Explore\n")
        rec = _prepare(tmp_path / "x", capsys, "designs/_t299_place_directive")
        assert rec["place_directive"] == "Explore"
        assert "set place_directive {Explore}" in (tmp_path / "x" / "inputs.tcl").read_text().splitlines()
        # the flow key of the build cache and the build ID hash inputs.tcl, so the directive is part of the build's identity
        lines = manifest.normalise_tcl((tmp_path / "x" / "inputs.tcl").read_text(), ROOT, tmp_path / "x")
        assert "set place_directive {Explore}" in lines
        cmds = manifest.impl_commands(ROOT / "flow" / "build.tcl")
        assert manifest.directives(cmds, lines)["place_design"] == "Explore"
        assert manifest.directives(cmds, [l for l in lines if "place_directive" not in l])["place_design"] == "Default"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_build_tcl_passes_the_directive_only_when_set() -> None:
    t = (ROOT / "flow" / "build.tcl").read_text()
    assert "place_design -directive $place_directive" in t and "[info exists place_directive]" in t
    assert t.count("\n        place_design\n") == 1       # the plain command is still there, unchanged, for a build without the key


def test_gates_read_the_recorded_directive(tmp_path: Path) -> None:
    assert gates._place_directive(tmp_path) is None
    (tmp_path / "place_directive.txt").write_text("place_directive AltSpreadLogic_high\n")
    assert gates._place_directive(tmp_path) == "AltSpreadLogic_high"
