"""Brief 318: the know-how maps (M1 feature map, M2 failure map): derivation, lookup and validation on a small synthetic bank. No bank, no model."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from agent.core import know_how_maps as km


def _e(name, section, text, also=(), desc=""):
    return SimpleNamespace(name=name, path=f"x/{section}/{name}/SKILL.md", section=section, also=list(also), description=desc, text=text)


ENTRIES = [
    _e("xdc-exceptions", "constraints", "EXC-IGNORED means an exception was overridden. TIMING-6/7/8 are clocks timed together. TIMING-24, TIMING-24 and TIMING-24 again."),
    _e("clock-crossing", "cdc", "A Gray-coded pointer crosses clocks.", desc="asynchronous FIFO and synchroniser design"),
    _e("clock-mux", "clocking", "TIMING-24 and CLKMUX-NO-GROUPS are mux checks.", desc="Use when a clock mux (BUFGCTRL) must be constrained"),
    _e("noise", "usb", "nothing relevant here"),
]


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/debug_playbook.md").write_text(
        "| Gate | Report | IDs |\n|---|---|---|\n"
        "| `post_synth_exceptions_clean`, `exceptions_clean` | `x.rpt` | EXC-IGNORED, TIMING-24/29 |\n"
        "| `methodology_no_critical` | `m.rpt` | TIMING-n, XDC* |\n")
    (tmp_path / "docs/other.md").write_text("Codes: TIMING-6, TIMING-7, TIMING-8, CLKMUX-NO-GROUPS, STD-CLK-01, UTF-8, SHA-256.")
    return tmp_path


def test_codes_expand_ranges_and_ignore_other_dashes():
    assert km.expand_codes("TIMING-6/7/8 and EXC-IGNORED-DEBUG-IP, UTF-8, REQ-STYLE") == ["TIMING-6", "TIMING-7", "TIMING-8", "EXC-IGNORED-DEBUG-IP", "REQ-STYLE"]
    assert km.expand_codes("EXC-IGNORED position 9") == ["EXC-IGNORED"]


def test_vocabulary_and_playbook_table(tmp_path):
    repo = _repo(tmp_path)
    v = km.code_vocabulary(repo)
    assert {"EXC-IGNORED", "TIMING-24", "TIMING-29", "TIMING-6", "CLKMUX-NO-GROUPS", "STD-CLK-01"} <= set(v) and "UTF-8" not in v
    assert km.playbook_gates(repo)["exceptions_clean"] == ["EXC-IGNORED", "TIMING-24/29"]
    assert "exceptions_clean" in km.gate_vocabulary(repo)


def test_m2_is_derived_from_skill_text_and_looked_up_by_key(tmp_path):
    repo = _repo(tmp_path)
    m2 = km.build_m2(ENTRIES, repo)
    assert [s["name"] for s in m2["codes"]["TIMING-24"]["skills"]] == ["xdc-exceptions", "clock-mux"]      # 3 mentions, then 1
    assert [s["name"] for s in m2["codes"]["TIMING-7"]["skills"]] == ["xdc-exceptions"]                   # inside the range TIMING-6/7/8
    assert "STD-CLK-01" not in m2["codes"]                                                                # no skill names it: no entry, not an invented one
    assert m2["codes"]["EXC-IGNORED"]["owner"] == "constraints" and m2["codes"]["EXC-IGNORED"]["owner_source"]
    # a gate row: its codes, then skills by how many of them name the skill
    assert m2["gates"]["exceptions_clean"]["codes"] == ["EXC-IGNORED", "TIMING-24"]
    got = km.lookup_failure("post_synth:post_synth_exceptions_clean (EXC-IGNORED design.xdc:14 set_max_delay)", m2)
    assert got[0] == "xdc-exceptions" and "noise" not in got
    assert km.lookup_failure("post synth exceptions clean", m2)[0] == "xdc-exceptions"                     # spaces read as underscores
    assert km.lookup_failure("nothing known here", m2) == []
    assert km.lookup_failure("TIMING-24", m2, allowed={"clock-mux"}) == ["clock-mux"]                      # the board's catalogue filters
    assert km.lookup_failure("TIMING-24", m2, k=1) == ["xdc-exceptions"]
    assert km.lookup_failure("EXC-IGNORED TIMING-24", m2, by_evidence=False)[0] == "xdc-exceptions"
    assert km.owner_of("EXC-IGNORED x", m2) == "constraints" and km.owner_of("none", m2) is None


def test_m1_matches_features_and_ranks_by_evidence():
    secs = {"cdc": {}, "fifo": {}, "clocking": {}}
    m1 = km.build_m1(ENTRIES, secs)
    spec = "An asynchronous FIFO crosses between two clocks. A clock mux switches the clock."
    feats = km.features_in(spec, m1)
    assert "async_fifo" in feats and "clock_mux" in feats and "dma" not in feats
    got = km.lookup_features(spec, m1)
    assert got[0] == "clock-crossing" and "clock-mux" in got and "noise" not in got
    assert all(r["source"] and r["via"] for f in m1["features"].values() for r in f["skills"])


def test_validate_names_every_unknown(tmp_path):
    repo = _repo(tmp_path)
    m1, m2 = km.build_m1(ENTRIES, {}), km.build_m2(ENTRIES, repo)
    names, secs = {e.name for e in ENTRIES}, {f for x in km.FEATURES for f in x["sections"]}
    args = (names, secs, km.code_vocabulary(repo), km.gate_vocabulary(repo))
    assert km.validate(m1, m2, *args) == []
    m2["codes"]["TIMING-99"] = {"doc_source": "docs/x.md", "skills": [{"name": "ghost", "mentions": 1, "source": "p"}]}
    m1["features"]["async_fifo"]["sections"].append("not-a-section")
    m2["codes"]["EXC-IGNORED"]["skills"][0].pop("source")
    m2["gates"]["made_up_gate"] = {"codes": ["EXC-NOPE"], "skills": [{"name": "xdc-exceptions", "evidence": 1, "source": "p"}]}
    errs = " | ".join(km.validate(m1, m2, *args))
    for want in ("TIMING-99", "unknown skill 'ghost'", "not-a-section", "no source", "made_up_gate", "EXC-NOPE"):
        assert want in errs, want


def test_detectors_compile_and_sections_are_known_names():
    import re
    ids = [f["id"] for f in km.FEATURES]
    assert len(ids) == len(set(ids))
    for f in km.FEATURES:
        re.compile(f["detect"])
        assert f["sections"] and f["terms"]
