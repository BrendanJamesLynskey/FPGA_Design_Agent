"""Brief 267: the three generated documents (requirements, verification plan, design specification). Fixtures only; no model, no simulator.

What is proved here: every filled field comes from the records and a gate refuses a document that disagrees with them; a model reply cannot change a filled number;
approval is a user action no role can set; the Verifier and the Modeller cannot read the design specification; the given-document parsers refuse a malformed document
with the line and the reason; the committed documents of the two example designs pass their gate."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

from agent.core import Session, dispatch
from agent.graph import gendocs as G
from agent.graph import services as S
from agent.graph.roles import role_session

ROOT = Path(__file__).resolve().parents[2]

SPEC = {"schema": "fpga-design-agent/spec/v0", "name": "x", "title": "A counter", "board": "nexys_a7_100t", "part": "xc7a100tcsg324-1", "top": "x_top",
        "clocks": [{"name": "clk", "port": "CLK", "freq_mhz": 100, "source": "board"}],
        "reset": {"port": "RST", "polarity": "active_high", "effect": "clears the counter"},
        "parameters": {"W": 8},
        "ports": [{"name": "CLK", "dir": "in", "width": 1}, {"name": "COUNT", "dir": "out", "width": 8, "note": "the count"}],
        "registers": {"map": [{"offset": 0, "name": "COUNT", "access": "RO", "reset": 0, "bits": "[7:0] count"}]},
        "requirements": [{"id": "REQ-01", "text": "The counter shall count up by one on each enable", "proof": ["simulation"], "modal": "shall"},
                         {"id": "REQ-02", "text": "The counter should wrap at 256", "proof": ["formal"], "derived": True},
                         {"id": "REQ-03", "text": "The design will close timing at 100 MHz", "proof": ["analysis"], "validated_by_user": {"who": "Sam", "when": "2026-11-30"}}],
        "resolved_questions": [{"question": "Wrap or saturate?", "answer": "wrap", "status": "defaulted", "risk": "medium"}]}
PLAN = {"schema": "fpga-design-agent/testplan/v1", "design": "x", "notes": "Fixture plan.",
        "requirements": [{"id": "REQ-01", "kind": "functional", "title": "counts", "text": "The counter shall count up by one on each enable", "source": "spec.md", "spec_status": "draft"},
                         {"id": "REQ-02", "kind": "functional", "title": "wraps", "text": "The counter should wrap at 256", "source": "spec.md", "spec_status": "draft"},
                         {"id": "REQ-03", "kind": "performance", "title": "timing", "text": "The design will close timing at 100 MHz", "source": "spec.md", "spec_status": "draft"}],
        "verification": [{"id": "V-COUNT", "requirements": ["REQ-01"], "method": "sim_test", "title": "count test", "written_by": "independent_bench"},
                         {"id": "V-WRAP", "requirements": ["REQ-02"], "method": "formal", "title": "wrap proof"}]}
VER = {"label": "not verified: fixture", "label_kind": "not_verified", "limits": ["A fixture limit."], "criteria": [{"id": "evidence", "detail": "3 requirements without passing evidence"}],
       "requirements": [{"id": "REQ-01", "state": "verified", "agreement": {"status": "draft"}, "item_views": [{"id": "V-COUNT", "status": "pass", "bench_author": "independent bench"}]},
                        {"id": "REQ-02", "state": "stale", "agreement": {"status": "draft"}, "item_views": [{"id": "V-WRAP", "status": "stale", "bench_author": "not recorded"}]},
                        {"id": "REQ-03", "state": "pending", "agreement": {"status": "draft"}, "item_views": []}]}
ARCH = {"schema": "fpga-design-agent/architecture/v1", "blocks": [{"name": "cnt", "function": "an 8-bit counter"}], "clock_domains": [{"name": "core", "clock": "clk", "freq_mhz": 100}],
        "predicted_resources": {"lut": [10, 20], "ff": [8, 16]}}
HAND = {"title": "Counter", "target": {"part": "xc7a100tcsg324-1", "board": "Nexys A7", "top": "x_top"},
        "measurements": [{"id": "M1", "what": "LUTs", "value": 12, "unit": "LUT", "record": "r.json", "sha256": "ab" * 32, "conditions": "routed"}],
        "gaps": [{"about": "power", "text": "Not measured."}], "open_questions": ["Reset polarity at the board?"], "next_steps": ["Run on the board."]}


@pytest.fixture()
def design(tmp_path):
    d = tmp_path / "designs" / "x"
    (d / "verif" / "checkers").mkdir(parents=True)
    (d / "rtl").mkdir()
    (d / "tests").mkdir()
    (d / "rtl" / "top.sv").write_text("module top; endmodule\n")
    (d / "verif" / "checkers" / "c.sv").write_text("// checker\n")
    (d / "verif" / "mutants.yaml").write_text("mutants:\n- {name: m1, file: top.sv, old: a, new: b, class: operator}\n- {name: m2, file: top.sv, old: c, new: d, class: constant}\n")
    for name, obj in (("spec.yaml", SPEC), ("verif/testplan.yaml", PLAN), ("architecture.yaml", ARCH), ("handover.yaml", HAND)):
        (d / name).write_text(yaml.safe_dump(obj, sort_keys=False))
    (d / "verified.json").write_text(json.dumps(VER))
    (d / "spec.md").write_text("A counter.\n")
    (d / "model.py").write_text("# model\n")
    return d


# --- 1. facts and rendering ---------------------------------------------------------------------------------------------------------------
def test_every_document_is_generated_from_the_records_and_passes_its_gate(design):
    for k in G.KINDS:
        r = G.generate(design, k)
        assert r["file"] == G.FILES[k] and (design / G.FILES[k]).is_file()
        assert G.gate(design, k) == [], k
    t = (design / G.FILES["requirements"]).read_text()
    assert "| REQ-01 | SHALL |" in t and "| REQ-02 | SHOULD |" in t and "| REQ-03 | WILL |" in t
    assert "confirmed by Sam on 2026-11-30" in t and "derived default, not confirmed by the user" in t
    assert "Status: generated, not approved" in t
    m = re.search(r"\| REQ-01 \| SHALL \| [^|]* \| ([^|]*) \| ([^|]*) \| (\w[^|]*) \|", t)       # brief 269: EARS and Acceptance sit between the text and the method
    assert m and m.group(1).strip() == "ubiquitous" and m.group(2).strip() == "not stated" and m.group(3).strip() == "T"
    plan = (design / G.FILES["verification_plan"]).read_text()
    assert "| REQ-01 | V-COUNT | sim_test | independent bench | pass |" in plan and "2 seeded faults" in plan
    spec = (design / G.FILES["design_spec"]).read_text()
    assert "| COUNT | out | 8 | the count |" in spec and "| M1 | LUTs | 12 | LUT |" in spec


def test_the_documents_are_deterministic_and_a_changed_record_is_a_new_version(design):
    G.generate(design, "requirements")
    a = G.current_version(design, "requirements")
    G.generate(design, "requirements")
    assert G.current_version(design, "requirements") == a
    ver = json.loads((design / "verified.json").read_text())
    ver["requirements"][0]["state"] = "stale"
    (design / "verified.json").write_text(json.dumps(ver))
    why = G.gate(design, "requirements")
    assert why and "disagrees with the records" in why[0]                       # the committed document is now out of date
    G.generate(design, "requirements")
    assert G.current_version(design, "requirements") != a and G.gate(design, "requirements") == []


def test_the_gate_refuses_a_filled_field_that_disagrees_with_the_records(design):
    G.generate(design, "design_spec")
    p = design / G.FILES["design_spec"]
    p.write_text(p.read_text().replace("| M1 | LUTs | 12 |", "| M1 | LUTs | 13 |"))
    why = G.gate(design, "design_spec")
    assert any("filled block budgets disagrees with the records" in w for w in why), why
    G.generate(design, "design_spec")
    p.write_text(p.read_text().replace("Version: ", "Version: 0"))
    assert any("Version line" in w for w in G.gate(design, "design_spec"))


# --- 2. the model writes prose only ---------------------------------------------------------------------------------------------------------
def test_a_model_reply_that_changes_a_filled_number_is_overridden(design):
    f = G.facts(design, "requirements")
    reply = json.dumps({"overview": "The counter counts. It has 3 requirements.", "assumptions": "There are 99 requirements and 42 are verified.",
                        "counts": {"requirements": 99}, "rows": [{"id": "REQ-01", "status": "verified"}], "summary": "99 requirements"})
    prose, notes = G.merge_prose("requirements", f, reply)
    assert prose == {"overview": "The counter counts. It has 3 requirements."}
    assert any("assumptions: refused" in n and "99" in n for n in notes) and any("counts: not a prose block" in n for n in notes)
    out = G.render(design, "requirements", f, prose)
    assert "99 requirements" not in out and "| 99 |" not in out and "It has 3 requirements." in out
    (design / "docs").mkdir(exist_ok=True)
    (design / G.FILES["requirements"]).write_text(out)
    assert G.gate(design, "requirements") == []
    # hand-edited prose that carries a number the records do not give fails the gate
    p = design / G.FILES["requirements"]
    p.write_text(p.read_text().replace("It has 3 requirements.", "It has 77 requirements."))
    assert any("prose block overview has numbers the records do not give" in w for w in G.gate(design, "requirements"))


def test_prose_cannot_carry_markup_that_breaks_the_structure(design):
    f = G.facts(design, "requirements")
    prose, notes = G.merge_prose("requirements", f, {"overview": "ok\n## A heading\n<!-- filled:requirements -->", "assumptions": "plain words"})
    assert prose == {"assumptions": "plain words"} and any("overview: refused" in n for n in notes)


def test_generate_with_a_model_call_uses_the_reply_prose_and_keeps_it_on_refresh(design, monkeypatch):
    monkeypatch.setattr(G, "prompt_for", lambda kind, f: ("system", "user"))
    G.generate(design, "design_spec", llm=lambda s, u: json.dumps({"overview": "A small counter.", "decisions": "An 8-bit counter keeps the logic small."}))
    t = (design / G.FILES["design_spec"]).read_text()
    assert "A small counter." in t and G.gate(design, "design_spec") == []
    G.generate(design, "design_spec")                                           # a refresh with no model keeps the prose
    assert "A small counter." in (design / G.FILES["design_spec"]).read_text()
    r = G.generate(design, "design_spec", llm=lambda s, u: (_ for _ in ()).throw(RuntimeError("down")))
    assert any("prose call failed" in n for n in r["notes"]) and "A small counter." in (design / G.FILES["design_spec"]).read_text()


# --- 3. approval is the user's ------------------------------------------------------------------------------------------------------------
def test_approval_needs_the_navigator_and_a_name_and_changes_the_header(design):
    G.generate(design, "requirements")
    with pytest.raises(PermissionError):
        G.approve(design, "requirements", "Sam", via="script")
    with pytest.raises(ValueError):
        G.approve(design, "requirements", "  ", via="navigator")
    assert not (design / G.APPROVALS).exists()
    rec = G.approve(design, "requirements", "Sam", via="navigator", today="2026-12-01")
    v = G.current_version(design, "requirements")
    assert rec["version"] == v
    assert f"Status: approved by Sam on 2026-12-01 (version {v})" in (design / G.FILES["requirements"]).read_text()
    assert G.gate(design, "requirements") == []
    assert json.loads((design / "build" / "requirements" / "user_freeze.json").read_text())["frozen_by"] == "Sam"
    assert G.summary_block(design)["requirements_frozen_by_user"] is True
    assert "unapproved" in G.summary_block(design)["verification_plan_note"] or "no verification plan" in G.summary_block(design)["verification_plan_note"]


def test_a_new_version_is_not_approved_and_a_hand_written_approval_fails_the_gate(design):
    G.generate(design, "requirements")
    G.approve(design, "requirements", "Sam", via="navigator", today="2026-12-01")
    ver = json.loads((design / "verified.json").read_text())
    ver["requirements"][1]["state"] = "pass"
    (design / "verified.json").write_text(json.dumps(ver))
    G.generate(design, "requirements")
    assert "Status: generated, not approved" in (design / G.FILES["requirements"]).read_text()
    # a status line that claims an approval no record holds is refused
    G.generate(design, "verification_plan")
    p = design / G.FILES["verification_plan"]
    p.write_text(re.sub(r"^Status: .*$", "Status: approved by Eve on 2026-12-01 (version 123456789abc)", p.read_text(), flags=re.M))
    assert any("Status line says approved" in w for w in G.gate(design, "verification_plan"))
    with pytest.raises(ValueError):
        G.approve(design, "verification_plan", "Eve", via="navigator")        # the gate refuses the edited document, so it is not approved


def test_no_role_can_write_a_document_or_an_approval(design):
    s = Session(design=design, root=design.parent.parent, stage="rtl-design-creation")
    for role in ("clarify", "model", "tests", "rtl"):
        for f in (G.APPROVALS, *G.FILES.values()):
            r = dispatch(role_session(s, role), "write_file", {"path": f, "content": "x"})
            assert r["refused"] and r["rule"] == "role", (role, f)
    assert not (design / G.APPROVALS).exists()


# --- 4. the walls --------------------------------------------------------------------------------------------------------------------------
def test_the_design_spec_is_designer_side_and_the_requirements_are_readable_by_all(design):
    for k in G.KINDS:
        G.generate(design, k)
    s = Session(design=design, root=design.parent.parent, stage="rtl-design-creation")
    can = lambda role, path: not dispatch(role_session(s, role), "read_file", {"path": path})["refused"]          # noqa: E731
    for role in ("clarify", "model", "tests"):
        assert not can(role, G.FILES["design_spec"]), role
    assert can("rtl", G.FILES["design_spec"])
    for role in ("clarify", "model", "tests", "rtl"):
        assert can(role, G.FILES["requirements"]), role
    assert can("tests", G.FILES["verification_plan"]) and can("rtl", G.FILES["verification_plan"])
    assert not can("model", G.FILES["verification_plan"])


def test_the_separation_matrix_has_the_documents_and_every_wall_holds():
    import sys
    sys.path.insert(0, str(ROOT / "site"))
    import separation
    m = separation.build()
    assert all(w["holds"] for w in m["walls"]), [w["id"] for w in m["walls"] if not w["holds"]]
    cells = {r["id"]: r["cells"] for r in m["rows"]}
    assert cells["tests"]["dspec"] == "none" and cells["model"]["dspec"] == "none" and cells["rtl"]["dspec"] == "r"
    assert all(c["reqdoc"] == "r" for c in cells.values()) and all(c["dspec"] != "rw" for c in cells.values())
    assert {"design_spec_designer_side", "requirements_doc_for_all", "approval_is_the_users"} <= {w["id"] for w in m["walls"]}


# --- 5. the parsers -------------------------------------------------------------------------------------------------------------------------
def test_each_generated_document_parses_back(design):
    for k in G.KINDS:
        G.generate(design, k)
    r = G.parse_file(design / G.FILES["requirements"], "requirements")
    assert [x["id"] for x in r["rows"]] == ["REQ-01", "REQ-02", "REQ-03"] and r["header"]["status"] == "generated, not approved"
    spec = G.spec_from_requirements(r)
    assert spec["requirements"][0] == {"id": "REQ-01", "text": "The counter shall count up by one on each enable", "modal": "shall", "method": "Test"}
    assert len(G.parse_file(design / G.FILES["verification_plan"], "verification_plan")["rows"]) == 3
    assert [x["name"] for x in G.parse_file(design / G.FILES["design_spec"], "design_spec")["rows"]] == ["CLK", "COUNT"]


GOOD_REQ = ("# Requirements: y\n\nStatus: generated, not approved\n\n## Requirements\n\n| ID | Modal | Requirement | Method |\n|---|---|---|---|\n"
            "| R-1 | SHALL | It counts. | T |\n| R-2 | SHOULD | It wraps. | A, T |\n")


@pytest.mark.parametrize("text,kind,line,reason", [
    ("", "requirements", 0, "empty"),
    ("# R\n\n## Notes\n\nnothing\n", "requirements", 0, "no '## Requirements' section"),
    (GOOD_REQ.replace("| ID | Modal |", "| ID | Strength |"), "requirements", 7, "lacks the column(s) Modal"),
    (GOOD_REQ.replace("| SHALL |", "| MUST |"), "requirements", 9, "not SHALL, SHOULD or WILL"),
    (GOOD_REQ.replace("| T |", "| X |", 1), "requirements", 9, "not T, A, I or D"),
    (GOOD_REQ.replace("R-2", "R-1"), "requirements", 10, "appears twice"),
    (GOOD_REQ.replace("| It counts. | T |", "| It counts. |"), "requirements", 9, "cells but the header has"),
    (GOOD_REQ.replace("| R-1 |", "| R 1 |"), "requirements", 9, "is not an ID"),
    (GOOD_REQ.replace("generated, not approved", "approved"), "requirements", 3, "Status line must read"),
    ("## Requirement to test map\n\n| Requirement | Test | Method |\n|---|---|---|\n| R-1 |  | formal |\n", "verification_plan", 5, "Test cell is empty"),
    ("## Interface\n\n| Name | Direction | Width |\n|---|---|---|\n| clk | sideways | 1 |\n", "design_spec", 5, "Direction 'sideways'"),
])
def test_a_malformed_document_is_refused_with_the_line_and_the_reason(text, kind, line, reason):
    with pytest.raises(G.DocError) as e:
        G.parse(text, kind, "doc.md")
    assert any(n == line and reason in why for n, why in e.value.problems), e.value.problems
    assert "doc.md: " in str(e.value) and (f"line {line}" in str(e.value) if line else True)


def test_a_hand_written_document_in_the_same_shape_is_accepted():
    r = G.parse(GOOD_REQ, "requirements")
    assert [x["id"] for x in r["rows"]] == ["R-1", "R-2"] and r["rows"][1]["method"] == "A, T"


# --- 6. given documents (brief 261's artefacts) -----------------------------------------------------------------------------------------------
def test_given_documents_are_checked_installed_locked_and_never_trusted_as_more_than_they_are(tmp_path):
    inp = tmp_path / "in"
    (inp / "rtl").mkdir(parents=True)
    (inp / "rtl" / "m.sv").write_text("module m; endmodule\n")
    (inp / "rtl" / "DESIGN_SPEC.md").write_text("# Design specification: m\n\n## Interface\n\n| Name | Direction | Width |\n|---|---|---|\n| clk | in | 1 |\n")
    (inp / "tests").mkdir()
    (inp / "tests" / "bench.py").write_text("# REQ-01\n")
    (inp / "tests" / "VERIFICATION_PLAN.md").write_text("## Requirement to test map\n\n| Requirement | Test | Method |\n|---|---|---|\n| REQ-01 | bench | sim_test |\n")
    (inp / "REQUIREMENTS.md").write_text(GOOD_REQ)
    g = S.Given(spec=inp / "REQUIREMENTS.md", rtl=inp / "rtl", tests=inp / "tests")
    assert S.refusals((), g) == []
    d = tmp_path / "d"
    d.mkdir()
    rec = S.install(d, (), g)
    assert rec["given"]["spec"]["requirement_ids"] == ["R-1", "R-2"] and rec["given"]["spec"]["document"]["rows"] == 2
    assert rec["given"]["rtl"]["document"]["trust"].startswith("a document from the user") and rec["given"]["tests"]["document"]["rows"] == 1
    assert not (d / "rtl" / "DESIGN_SPEC.md").exists() and not (d / "tests" / "VERIFICATION_PLAN.md").exists()
    for n in ("REQUIREMENTS.md", "DESIGN_SPEC.md", "VERIFICATION_PLAN.md"):
        assert (d / "docs" / "given" / n).is_file() and S.is_locked(d, f"docs/given/{n}")
    assert rec["given"]["rtl"]["files"] == ["rtl/m.sv"]


def test_a_malformed_given_document_is_refused_by_the_service_choice_with_its_line(tmp_path):
    inp = tmp_path / "in"
    (inp / "rtl").mkdir(parents=True)
    (inp / "rtl" / "m.sv").write_text("module m; endmodule\n")
    (inp / "rtl" / "DESIGN_SPEC.md").write_text("# Design specification: m\n\n## Interface\n\n| Name | Direction | Width |\n|---|---|---|\n| clk | up | 1 |\n")
    bad = inp / "REQUIREMENTS.md"
    bad.write_text(GOOD_REQ.replace("SHALL", "MUST"))
    why = S.refusals(("verif",), S.Given(spec=bad, rtl=inp / "rtl"))
    assert any("--given-spec" in w and "line 9" in w and "SHALL, SHOULD or WILL" in w for w in why), why
    assert any("--given-rtl" in w and "line 7" in w and "Direction 'up'" in w for w in S.refusals(("req", "verif"), S.Given(rtl=inp / "rtl")))


# --- 7. the committed documents of the two example designs ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("rel", ["designs/b110_itch_ouch", "arith/div_nr"])
def test_the_committed_documents_pass_their_gate(rel):
    d = ROOT / rel
    for k in G.KINDS:
        assert (d / G.FILES[k]).is_file(), f"{rel}/{G.FILES[k]} is not committed"
        assert G.gate(d, k) == [], (rel, k, G.gate(d, k))


def test_the_structured_view_is_plain_strings_with_the_tables_and_no_comments(design):
    G.generate(design, "requirements")
    p = design / G.FILES["requirements"]
    b = G.to_blocks(p.read_text())
    assert {x["k"] for x in b} == {"h", "p", "ul", "table"} and not any("<!--" in json.dumps(x) for x in b)
    t = next(x for x in b if x["k"] == "table" and x["head"][:2] == ["ID", "Modal"])
    assert [r[0] for r in t["rows"]] == ["REQ-01", "REQ-02", "REQ-03"] and t["head"][2] == "Requirement"


def test_the_prompt_request_is_a_dated_golden_with_no_filled_data_in_the_system_prompt():
    from agent.core.prompts import PromptUnavailable, load
    gold = Path(__file__).parent / "fixtures" / "b267_request_golden.json"
    try:
        sysm, user = load("graph/gendocs/system"), load("graph/gendocs/user")
    except PromptUnavailable:
        pytest.skip("the document prompts are in the knowledge-bank PR of brief 267 and not in the pinned commit yet; the planner re-pins after the merge")
    import hashlib
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()[:16]            # noqa: E731
    got = {"gendocs_system": h(sysm), "gendocs_user_formatted": h(user.format("requirements document", "overview (Overview)", "FACTS"))}
    assert got == json.loads(gold.read_text())["hashes"]
