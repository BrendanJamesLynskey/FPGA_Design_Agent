"""Data for the role-separation block and matrix (brief 263), written to site/data/separation.json by site/export.py.

The who-sees-what matrix is not typed. Every cell is found by asking the agent's own role jails (``agent.graph.roles.RoleJail``, over
``agent.core.security.PathJail``) whether a probe path for the artefact can be read and written by each role, in a scratch design
folder. The "hidden tests" column probes a path outside the design folder: that is where the hidden spec and tests live, and no jail
resolves it. A site test (site/tests/test_separation.py) recomputes the matrix from the code and fails if the committed data or the
page disagrees.

Not everything is a jail setting: the readiness gate, the spec-return checker, the independent spec reviewer arm and the grader that
runs the hidden tests are separate code or experiments. Those are listed apart, with the file that holds each, so a reader can tell
a wall the tool enforces from a practice the harness follows.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

#: the roles, in the order the page shows them (agent_arch.ROLE_WORDS holds the labels)
ROLE_ORDER = ("clarify", "model", "tests", "rtl")
#: artefact id, column label, the probe path (design-relative; ".." leaves the design folder) and a plain gloss for the table head
ARTEFACTS = (
    ("request", "Request", "spec.md", "your plain-English request"),
    ("spec", "Spec", "spec.yaml", "the structured, signed-off requirements (the Clarifier also reads the plain request, spec.md)"),
    ("rtl", "RTL", "rtl/top.sv", "the SystemVerilog the Designer writes"),
    ("model", "Model", "model.py", "the short Python model written from the spec alone"),
    ("tests", "Own tests", "tests/test_design.py", "the tests and checkers the Verifier writes"),
    ("hidden", "Hidden tests", "../hidden/acceptance.py", "the hidden spec and tests, kept outside the design folder"),
    ("reports", "Build reports", "build/reports/timing.rpt", "what Vivado, the simulators and the gates wrote (build/)"),
    ("gap", "Gap report", "GAP_REPORT.yaml", "a role's note that the requirements have a gap"),
    ("reqdoc", "Requirements document", "docs/REQUIREMENTS.md", "the generated requirements document (brief 267), readable by every role"),
    ("vplan", "Verification plan", "docs/VERIFICATION_PLAN.md", "the generated verification plan (brief 267), for the Verifier and the Designer"),
    ("dspec", "Design specification", "docs/DESIGN_SPEC.md", "the generated design specification (brief 267), on the Designer's side of the wall"),
)
#: what the cells read as
CELL_WORDS = {"rw": "read and write", "r": "read", "w": "write", "none": "none"}


def _imports():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from agent.core.security import PathJail, SecurityError
    from agent.graph import roles
    return PathJail, SecurityError, roles


REFUSALS: dict[tuple[str, str, bool], str] = {}


def _can(jail, rel: str, write: bool, SecurityError) -> bool:
    try:
        jail.resolve(rel, write=write)
        return True
    except SecurityError as e:
        REFUSALS[(getattr(jail, "role", ""), rel, write)] = str(e)
        return False


def _cell(jail, rel, SecurityError) -> str:
    r, w = _can(jail, rel, False, SecurityError), _can(jail, rel, True, SecurityError)
    return "rw" if r and w else "r" if r else "w" if w else "none"


def matrix() -> dict:
    """Rows: the four roles. Columns: ARTEFACTS. Cells from the jails; a design folder where a spec return has kept ``rtl/top.sv`` is probed for the lock."""
    PathJail, SecurityError, roles = _imports()
    import agent_arch
    with tempfile.TemporaryDirectory() as td:
        design = Path(td) / "design"
        (design / "build" / "requirements").mkdir(parents=True)
        base = PathJail(design)
        rows = []; REFUSALS.clear()
        for r in ROLE_ORDER:
            j = roles.RoleJail(base, r)
            rows.append({"id": r, "label": agent_arch.ROLE_WORDS[r][0], "what": agent_arch.ROLE_WORDS[r][1],
                         "stages": [n for n, rs in sorted(agent_arch.ROLE_STAGES.items()) if r in rs] if r != "rtl" else "every other stage and every repair",
                         "cells": {a[0]: _cell(j, a[2], SecurityError) for a in ARTEFACTS}})
        # facts the page states as walls, each one found by a probe, not typed
        j = {r: roles.RoleJail(base, r) for r in ROLE_ORDER}
        can = lambda r, rel, w=False: _can(j[r], rel, w, SecurityError)          # noqa: E731
        (design / "build" / "requirements" / "locked_files.json").write_text(json.dumps(["rtl/top.sv"]))
        kept = {r: can(r, "rtl/top.sv", True) for r in ROLE_ORDER}
        (design / "build" / "requirements" / "locked_files.json").unlink()
        walls = [
            {"id": "designer_cannot_write_spec", "holds": not can("rtl", "spec.yaml", True) and not can("rtl", "spec.md", True),
             "text": "The Designer cannot write the spec. Only the Clarifier can, and only in stage 0."},
            {"id": "blind_to_rtl", "holds": not any(can(r, "rtl/top.sv") for r in ("clarify", "model", "tests")),
             "text": "The Clarifier, the Modeller and the Verifier cannot read the RTL, so none of them can copy a misreading out of it."},
            {"id": "model_sees_only_spec", "holds": not can("model", "tests/test_design.py") and not can("model", "build/reports/timing.rpt"),
             "text": "The Modeller reads only the spec, so the reference model comes from the requirements alone."},
            {"id": "designer_cannot_write_checks", "holds": not any(can("rtl", p, True) for p in ("model.py", "tests/test_design.py", "verif/x.sv")),
             "text": "The Designer cannot write the model or the tests that judge its RTL."},
            {"id": "hidden_unreachable", "holds": not any(can(r, "../hidden/acceptance.py") or can(r, "../hidden/spec.yaml") for r in ROLE_ORDER),
             "text": "No role can read or write the hidden spec or hidden tests: they sit outside the design folder, which is all a role's file tools can reach."},
            {"id": "reports_flow_only", "holds": not any(can(r, "build/reports/timing.rpt", True) for r in ROLE_ORDER),
             "text": "No role can write a build report or a gate result; the deterministic flow writes them (the jail's build/ is read-only to every role)."},
            {"id": "gap_not_edit", "holds": all(can(r, "GAP_REPORT.yaml", True) for r in ("model", "tests", "rtl")) and not can("clarify", "GAP_REPORT.yaml", True)
             and not can("rtl", "spec.yaml", True),
             "text": "A role that finds a gap in the requirements raises a gap report. It cannot edit the spec to match what it built."},
            {"id": "design_spec_designer_side", "holds": can("rtl", "docs/DESIGN_SPEC.md") and not any(can(r, "docs/DESIGN_SPEC.md") for r in ("clarify", "model", "tests")),
             "text": "The generated design specification is on the Designer's side: the Modeller and the Verifier cannot read it, so they cannot take a reading of the behaviour from it."},
            {"id": "requirements_doc_for_all", "holds": all(can(r, "docs/REQUIREMENTS.md") for r in ROLE_ORDER),
             "text": "The generated requirements document is readable by every role, because every role works from the requirements."},
            {"id": "approval_is_the_users", "holds": not any(can(r, p, True) for r in ROLE_ORDER for p in ("docs/approvals.json", "docs/REQUIREMENTS.md", "docs/VERIFICATION_PLAN.md", "docs/DESIGN_SPEC.md")),
             "text": "No role can write a generated document or its approval record: code writes the documents from the records, and only the user approves one."},
            {"id": "kept_file_lock", "holds": not any(kept.values()),
             "text": "A file that a spec return kept (its hash is locked) cannot be written by any role until a later return lists it as redone."},
        ]
    return {"columns": [{"id": a[0], "label": a[1], "probe": a[2], "gloss": a[3]} for a in ARTEFACTS], "rows": rows,
            "cell_words": CELL_WORDS, "walls": walls}


#: what is held by other code, not by a jail setting: (id, text, the file that holds it). Each file must exist (a site test checks).
OUTSIDE_THE_JAIL = (
    ("readiness", "With the readiness gate on, which is off by default, the requirements are frozen before each round of building only when two fresh readers who share no history predict the same behaviour on the same probe set and no question is open. Code compares the answers; no model gives the verdict. None of these roles sees RTL.",
     "agent/graph/readiness.py"),
    ("spec_return", "When a role raises a gap report, a fresh checker that is not the raising role reads the frozen requirements. The claim is either rejected (the requirements already cover it) or becomes one question to the person. The answer amends the requirements as a new version, and the run rewinds only as far as the earliest artefact that cites a changed requirement.",
     "agent/graph/specreturn.py"),
    ("flow", "Lint, simulation, Vivado and every gate are run by the deterministic flow, never by a role. A model cannot report a gate as passed.",
     "agent/graph/run.py"),
    ("hidden_runner", "The hidden tests are run by the benchmark grader after a run. The agent's own tests, written by the Verifier, never count as a pass.",
     "benchmark/tools/run_task.py"),
)


def not_enforced(agent_arch_mod) -> list[dict]:
    """What is open or experimental, stated so the page does not read as a stronger wall than it is."""
    a2 = next(a for a in agent_arch_mod.ARMS if a["id"] == "A2")
    return [
        {"id": "designer_reads_all", "text": "The Designer can read the model and the agent's tests (its read list is every file in the design folder). The wall is one way: it can read them and cannot change them."},
        {"id": "prompt_only", "text": "How a role uses what it may read is a prompt instruction, not a jail setting. For example, nothing in code stops a Designer from shaping RTL to pass a visible test; the hidden tests are what check that it did not."},
        {"id": "a2", "text": f"The {a2['name'].lower()} ({a2['id']}) is an experimental arm: {a2['adds']}. Its status: {a2['status']}."},
    ]


#: the three lanes of a hardware team: id, the agent's name, the human counterpart, the roles in the lane, the artefacts the lane owns
LANES = (
    ("spec", "Requirements agent, with you", "spec owner", ("clarify",), ("spec",)),
    ("design", "Designer", "designer", ("rtl",), ("rtl",)),
    ("verif", "Verifier", "verification engineer", ("model", "tests"), ("model", "tests")),
)


def lanes(m: dict) -> list[dict]:
    """Per lane: the roles, and the inputs and outputs read off the matrix (an output is an artefact the lane owns or a role in it can write;
    an input is any other artefact a role in it can read)."""
    cols = {c["id"]: c["label"] for c in m["columns"]}
    rows = {r["id"]: r for r in m["rows"]}
    out = []
    for lid, name, human, roles, owns in LANES:
        def any_(mode):
            return [c for c in cols if any(rows[r]["cells"][c] in mode for r in roles)]
        wr = [c for c in any_(("rw", "w")) if c not in ("hidden", "reports")]
        rd = [c for c in any_(("rw", "r")) if c not in wr]
        out.append({"id": lid, "name": name, "human": human, "roles": [rows[r]["label"] for r in roles], "role_ids": list(roles),
                    "inputs": [cols[c] for c in rd], "outputs": [cols[c] for c in wr]})
    return out


def _lane_of(m, role):
    return next(l[0] for l in LANES if role in l[3])


def flows(m: dict) -> list[dict]:
    """The crossings between lanes. Each is a (lane, lane, artefact, mode) question put to the matrix; its status is the answer."""
    rows = {r["id"]: r for r in m["rows"]}
    lane_roles = {l[0]: l[3] for l in LANES}

    def access(lane, col, mode):
        return any(rows[r]["cells"][col] in (("rw", "r") if mode == "read" else ("rw", "w")) for r in lane_roles[lane])

    names = {r["id"]: r["label"] for r in m["rows"]}

    def reason(lane, rel, write):
        for r in reversed(lane_roles[lane]):
            msg = REFUSALS.get((r, rel, write))
            if msg:
                return msg.replace(f"the {r} sub-agent", f"the {names[r]}")
        return ""
    probe = {c["id"]: c["probe"] for c in m["columns"]}
    spec = [("spec_to_design", "spec", "design", "spec", "read", "the spec goes to the Designer, read-only"),
            ("spec_to_verif", "spec", "verif", "spec", "read", "the spec goes to the Verifier, read-only"),
            ("design_writes_spec", "design", "spec", "spec", "write", "the Designer writing the spec"),
            ("checks_to_design", "verif", "design", "model", "read", "the model and tests, read-only to the Designer"),
            ("design_writes_checks", "design", "verif", "tests", "write", "the Designer writing the model or tests"),
            ("verif_reads_rtl", "design", "verif", "rtl", "read", "the Verifier reading the RTL")]
    out = []
    for fid, src, dst, col, mode, label in spec:
        acc = lane = dst if fid != "checks_to_design" else dst
        # who is the accessor: the lane that receives the artefact (read) or the lane that would write it (write)
        accessor = dst if fid in ("spec_to_design", "spec_to_verif") else "design" if fid in ("design_writes_spec", "design_writes_checks", "checks_to_design") else "verif"
        ok = access(accessor, col, mode) if fid != "checks_to_design" else access("design", "model", "read") and access("design", "tests", "read")
        if fid == "design_writes_checks":
            ok = access("design", "model", "write") or access("design", "tests", "write")
        out.append({"id": fid, "from": src, "to": dst, "artefact": col, "mode": mode, "label": label, "status": "allowed" if ok else "blocked",
                    "reason": "" if ok else reason(accessor, probe[col], mode == "write")})
    gap_ok = {l: access(l, "gap", "write") for l in ("design", "verif")}
    for l in ("design", "verif"):
        out.append({"id": f"gap_from_{l}", "from": l, "to": "spec", "artefact": "gap", "mode": "write", "label": "a gap report, which becomes a question for you",
                    "status": "allowed" if gap_ok[l] else "blocked", "reason": ""})
    hid = not any(rows[r]["cells"]["hidden"] != "none" for r in rows)
    out.append({"id": "hidden_judges", "from": "design", "to": "hidden", "artefact": "hidden", "mode": "judged", "label": "the grader runs the hidden tests on the RTL",
                "status": "allowed", "reason": "", "walled": hid})
    return out


#: brief 265: the labels the bus's actors carry on the page
ACTOR_LABELS = {"requirements": "Requirements agent", "modeller": "Modeller", "verifier": "Verifier", "designer": "Designer", "flow": "The flow", "user": "You"}
#: the order of events the figure draws, per row: each is a checkpoint kind of agent/graph/bus.py, and a test checks that its poster may post it
FIGURE_ROWS = (
    ("flow_before", "The flow, before the lanes start", ("spec_frozen", "port_list_frozen")),
    ("verification", "Verification lane: the Modeller, then the Verifier", ("model_ready", "test_plan_ready", "tests_ready")),
    ("design", "Design lane: the Designer", ("rtl_snapshot",)),
    ("flow_after", "The stage-2 gate and synthesis, after the lanes join", ("rtl_snapshot", "results", "synthesis_done", "bitstream")),
)


def concurrency() -> dict:
    """Brief 265: which checkpoints exist and who may read each (generated from agent/graph/bus.py, itself generated from the jails' read lists), the order the
    figure draws, and, when the measured records exist, the pairs of runs."""
    from agent.graph import bus as B
    mx = B.matrix()
    kinds = [{"id": k, "what": B.KINDS[k].doc, "posters": [ACTOR_LABELS[a] for a in B.KINDS[k].posters], "cells": mx[k]} for k in B.KINDS]
    rows = []
    for rid, label, ks in FIGURE_ROWS:
        for k in ks:
            assert k in B.KINDS, k
        rows.append({"id": rid, "label": label, "kinds": list(ks), "posters": [[ACTOR_LABELS[a] for a in B.KINDS[k].posters] for k in ks]})
    return {"actors": [{"id": a, "label": ACTOR_LABELS[a]} for a in B.ACTORS], "kinds": kinds, "figure": rows, "source": "agent/graph/bus.py",
            "cell_words": {"full": "everything in it", "meta": "ids and counts, not text derived from files it may not read", "none": "does not see it"},
            "measured": measured()}


def measured() -> dict | None:
    """The pairs of runs of results/265_concurrent_roles, read from its records (no number typed here)."""
    recs = sorted((ROOT / "results" / "265_concurrent_roles" / "records").glob("*/metrics.json"))
    if not recs:
        return None
    rows = [json.loads(p.read_text()) | {"label": p.parent.name} for p in recs]
    pairs = {}
    for r in rows:
        if (ROOT / "results" / "265_concurrent_roles" / "records" / r["label"] / "CONFOUNDED.txt").is_file():
            continue                                    # machine-load confounded: counted in the run total, not in a pair
        pairs.setdefault(r["design"], {}).setdefault(r["arm"], []).append(r)
    out = []
    for d, a in sorted(pairs.items()):
        s, c = a.get("sequential", []), a.get("concurrent", [])
        if not s or not c:
            continue
        mean = lambda xs, k: round(sum(x[k] for x in xs if x[k] is not None) / max(1, len([x for x in xs if x[k] is not None])), 2 if 'cost' in k else 1) if any(x[k] is not None for x in xs) else None   # noqa: E731
        out.append({"design": d, "n_seq": len(s), "n_conc": len(c), "seq_wall_s": mean(s, "stage2_wall_s"), "conc_wall_s": mean(c, "stage2_wall_s"),
                    "seq_cost": mean(s, "stage2_plan_cost_usd"), "conc_cost": mean(c, "stage2_plan_cost_usd"),
                    "seq_passed": sum(1 for x in s if x["stage2_passed"]), "conc_passed": sum(1 for x in c if x["stage2_passed"])})
    return {"runs": len(rows), "pairs": out, "breaches": sum(r["wall_breaches_audit"] + r.get("wall_breaches_bus", 0) for r in rows),
            "refusals": sum(r["jail_refusals"] for r in rows), "source": "results/265_concurrent_roles/table.md"}


def build() -> dict:
    import agent_arch
    m = matrix()
    m["lanes"], m["flows"] = lanes(m), flows(m)
    for k, _t, path in OUTSIDE_THE_JAIL:
        assert (ROOT / path).is_file(), path
    m["outside"] = [{"id": k, "text": t, "path": p} for k, t, p in OUTSIDE_THE_JAIL]
    m["open"] = not_enforced(agent_arch)
    m["source"] = "agent/graph/roles.py"
    m["concurrency"] = concurrency()                    # brief 265
    return m
