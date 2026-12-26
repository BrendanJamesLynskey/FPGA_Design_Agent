"""Brief 416: the marker of a cut log claims only what is so, and a reading cut mid-sentence says so."""

from __future__ import annotations

import pytest

from agent.core import cut
from agent.graph import requirement_record


# ---- the marker of a cut log -------------------------------------------------------------------------------------------------------------

GATE = "V3: FAIL\n" + "".join(f"    BAD check_{k}: 0.0  (threshold 90)\n" for k in range(11)) + "".join(f"    ok  other_{k}: 1  (threshold 1)\n" for k in range(200))


def test_the_gates_bad_lines_are_failing_lines_and_survive_a_cut() -> None:
    out = cut.log(GATE, 1500)
    assert all(f"BAD check_{k}:" in out for k in range(11)), out
    assert "12 failing lines from before the cut are above" in out and "not shown" not in out


def test_the_marker_counts_the_failing_lines_it_lost() -> None:
    out = cut.log(GATE, 200)
    kept = sum("BAD check_" in x for x in out.splitlines()) + sum(x == "V3: FAIL" for x in out.splitlines())
    assert f"{kept} failing line{'s' if kept != 1 else ''} from before the cut" in out and f"{12 - kept} more failing lines not shown" in out, out
    assert cut.cuts(out)


@pytest.mark.parametrize("line", ["bringup artefacts: NOT READY", "bringup artefacts: probes.yaml does not exist", "Slack (VIOLATED) :  -0.1ns"])
def test_other_failing_forms_of_the_kept_runs_survive(line) -> None:
    assert line in cut.log(line + "\n" + "fine\n" * 500, 400)
    assert "bringup artefacts: ready" not in cut.log("bringup artefacts: ready\n" + "fine\n" * 500, 400)


# ---- a reading that runs over comment lines -------------------------------------------------------------------------------------------

def test_a_reading_is_whole_to_the_end_of_its_sentence_and_a_cut_one_says_so(tmp_path) -> None:
    (tmp_path / "rtl").mkdir()
    (tmp_path / "rtl" / "a.sv").write_text("module a;\n// Assumption: A button held through\n// reset gives no step, since the debouncer keeps\n"
                                           "// tracking it on top of a\n// synchroniser.\nendmodule\n")
    (tmp_path / "model.py").write_text("x = 1\n\n# Assumption: " + "\n# and more of it".join(["a long reading"] + [""] * 8) + "\n")
    got = {r["file"]: r["text"] for r in requirement_record.readings(tmp_path, "")}
    assert got["rtl/a.sv"].endswith("on top of a synchroniser.") and "cut" not in got["rtl/a.sv"], got
    assert cut.cuts(got["model.py"]), got["model.py"]
