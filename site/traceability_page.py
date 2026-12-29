"""site/traceability.html (brief 116): the body of the 'Traceability' page, drawn from site/data/traceability.json."""
from __future__ import annotations

import html

import rationale
from story_page import REPO

E = html.escape
METHODS = [("sim_test", "Simulation test"), ("uvm_test", "UVM"), ("assertion", "SVA"), ("formal", "Formal"), ("formal_lean", "Lean (all widths)"), ("coverage_bin", "Coverage"),
           ("timing", "Timing"), ("sim_measurement", "Sim measure"), ("board_measurement", "Board"), ("review", "Review")]
STATE = {"verified": "named by passing checks", "partially_verified": "some checks pass, more needed", "waived": "passing under a waiver", "fail": "fails", "not_run": "not run", "not_in_run": "not in the recorded run", "skipped": "skipped in the recorded run", "stale": "stale", "bounded": "bounded only", "no_measurement": "no measurement",
         "unapproved": "proved, statement not approved"}
MARK = {"pass": "pass", "fail": "FAIL", "not_run": "not run", "not_in_run": "not in the recorded run", "skipped": "skipped", "stale": "stale", "bounded": "bounded", "unapproved": "statement not approved"}
TIER = {"kernel_only": "kernel only", "compiled_decision_procedure": "kernel plus a compiled decision procedure", "unsound": "unsound"}
RTL_LINK = {"rtl_generated": "RTL-generated model", "transcription_tested": "transcription tested", "transcription_untested": "transcription untested", "model_only": "no RTL link"}
GAP = {"record_problem": "Agreement, review or waiver record problems", "method_mix_missing": "Required method mix not met", "own_tests_only": "Resting only on the implementing agent's own tests", "waiver_in_effect": "Waivers in effect", "waiver_expired": "Expired waivers", "agreement_dropped": "Agreements dropped (text changed)", "lean_frozen_statement_changed": "Lean: an approved statement changed", "lean_approval": "Lean: approval file problems", "lean_failing": "Lean proofs that fail",
       "lean_statement_unapproved": "Lean proofs whose statement is not approved by a human", "untraced_requirement": "Requirements with no verification item", "orphan_check": "Orphan checks (trace to no requirement)",
       "hardware_open": "Depend on an external element and not yet verified on hardware",
       "external_not_hardware_verified": "Depend on an external element and pass without hardware",
       "performance_sim_only": "Performance verified in simulation only", "no_passing_evidence": "No passing evidence",
       "stale_evidence": "Stale evidence", "bad_item": "Malformed entries"}
OPW = {"le": "at most", "ge": "at least", "lt": "below", "gt": "above", "eq": "equal to"}


def state_text(r: dict) -> str:
    if r["state"] == "verified" and r.get("external") and not r["hardware_verified"]:
        return "passes without hardware; hardware verification open"
    t = STATE[r["state"]]
    if r["state"] in ("partially_verified", "no_measurement", "waived") and r.get("missing_methods"):
        t += "; lacks " + "; ".join(r["missing_methods"])
    if r.get("own_tests_only") and r["state"] != "fail":
        t += "; rests only on the implementing agent's own tests"
    if r["state"] == "verified" and r["kind"] == "performance":
        t += " (" + {"board": "board-measured", "timing": "post-route timing"}.get(r["basis"], "simulation only") + ")"
    if r["state"] == "verified" and r.get("stale_items"):
        t += f"; {r['stale_items']} item(s) stale"
    if r["state"] == "verified" and r.get("lean_transcription_only"):
        t += "; the Lean proof is of a transcription of the RTL, not of the RTL itself"
    if r["state"] == "verified" and r.get("rests_on_delegated"):
        t += "; rests on a delegated acceptance of the Lean statement, not a human approval"
    return t


def lean_note(i: dict) -> str:
    L = i.get("lean")
    if i["method"] != "formal_lean" or not L:
        return ""
    bits = (["statement accepted on delegation, not a human approval" if L.get("approver_kind") == "agent_delegated" else "statement approved by a human"] if i["status"] == "pass" else []) + [TIER.get(L.get("tier") or "", "no build"), RTL_LINK.get(L.get("rtl_link") or "", "no RTL link"), (L.get("build_source") or "").replace(" (not re-run)", "")]
    return ' <span class="muted small">' + E("; ".join(b for b in bits if b)) + "</span>"


def link(path: str, text: str) -> str:
    return f'<a class="evsrc" href="{REPO}/blob/main/{E(path)}">{E(text)}</a>'


def matrix(g: dict) -> str:
    items = {i["id"]: i for i in g["items"]}
    head = "".join(f'<th class="mk" scope="col">{E(n)}</th>' for _, n in METHODS)
    rows = []
    for r in g["requirements"]:
        cells = []
        for m, _ in METHODS:
            its = [items[x] for x in r["items"] if items[x]["method"] == m]
            cells.append('<td class="mk">' + "<br>".join(
                f'<span class="tr-{i["status"]}">{MARK[i["status"]]}</span>' + (f' <span class="muted small">{E(i["instrument"])}</span>' if i.get("instrument") else "") + lean_note(i)
                for i in its) + "</td>")
        ext = f'<br><span class="muted small">Depends on {E(r["external"])}; hardware verification {r["hardware_closure"]}.</span>' if r.get("external") else ""
        st = "" if r["state"] == "verified" else " muted"
        rows.append(f'<tr id="{E(g["design"])}-{E(r["id"])}"><th scope="row"><b>{E(r["id"])}</b> {E(r["title"])}{ext}{rationale.drawers(r["id"], r["rationale"])}</th><td>{E(r["kind"])}</td>'
                    f'<td class="{st.strip()}">{E(state_text(r))}</td>{"".join(cells)}</tr>')
    return ('<div class="tablewrap" tabindex="0"><table class="mx trm"><thead><tr><th scope="col">Requirement</th><th scope="col">Kind</th><th scope="col">State</th>'
            f'{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def gaps(g: dict) -> str:
    if not g["gaps"]:
        return "<p>None.</p>"
    out = []
    for t in GAP:
        xs = [x for x in g["gaps"] if x["type"] == t]
        if xs:
            out.append(f"<h4>{E(GAP[t])}</h4><ul>" + "".join(f'<li><code>{E(str(x["id"]))}</code> {E(x["text"])}</li>' for x in xs) + "</ul>")
    return "".join(out)


def requirement(g: dict, r: dict) -> str:
    items = {i["id"]: i for i in g["items"]}
    pf = r.get("performance")
    li = []
    for x in r["items"]:
        i = items[x]
        ev = i.get("evidence")
        a = " " + link(ev["file"], "evidence") if ev and ev.get("exists") else ""
        extra = f' ({E(i["stale_because"])})' if i.get("stale_because") else ""
        li.append(f'<li>{E(i["method"].replace("_", " "))}{" / " + E(i["instrument"].replace("_", " ")) if i.get("instrument") else ""}: '
                  f'<b>{MARK[i["status"]]}</b>, {E(i["title"] or i["id"])}: {E(str(i["detail"]))}{extra}{a}</li>')
    b = (f'<p>Bound: {E(pf["quantity"])} {OPW.get(pf["op"], E(pf["op"]))} {E(str(pf["bound"]))} {E(pf["unit"])}. Condition: {E(pf["condition"])}.</p>' if pf else "")
    ext = f'<p>External element: {E(r["external"])}. Hardware verification: {E(r["hardware_closure"])}.</p>' if r.get("external") else ""
    return (f'<details class="more"><summary><b>{E(r["id"])}</b> {E(r["title"])}: {E(state_text(r))}</summary><p>{E(r.get("text", ""))}</p>{b}{ext}'
            f'{rationale.drawers(r["id"], r["rationale"])}<p class="muted small">Specification status: {E(r.get("spec_status", "unspecified"))}. Source: {E(r.get("source", ""))}</p><ul>{"".join(li)}</ul></details>')


STATES = [("verified", "Named by passing checks"), ("partially_verified", "Some passing, more needed"), ("stale", "Evidence older than the design"), ("unapproved", "Not yet agreed by a person"), ("not_run", "Check not run yet"), ("fail", "Failed")]


def state_totals(designs: list) -> dict:
    """How many requirements are in each state, over every design: worked out here from the page's own data (build.py checks the numbers against it)."""
    return {k: sum(g["summary"]["by_state"].get(k, 0) for g in designs) for k, _ in STATES}


def _standing(designs: list) -> str:
    import pictures
    n = state_totals(designs)
    assert sum(n.values()) == sum(g["summary"]["requirements"] for g in designs), "every requirement is in one state"
    assert n["partially_verified"] == max(n.values()) and n["verified"] < sum(n.values()) / 4 and 0 < n["fail"] == min(n.values())
    return pictures.bars([(lab, n[k]) for k, lab in STATES], "Requirements by state",
                         "Every requirement of every design on this page, by state today. Most are only partly verified: some evidence passes, and more is still needed.")


def body(S: dict) -> str:
    import verified_page
    C = S["content"]
    out = ['<p class="eyebrow">Specification and evidence</p><h1>What is specified, and what checks it</h1>',
           '<p class="lede">You say what a design must do. This page shows, requirement by requirement, which checks name it and whether they passed. Naming is not yet proof of testing. The designs here were built by a general coding agent, not by FPGA Force&#39;s own agent.</p>',
           '<p>A tag on a test that does not check the requirement, and a test that can never fail, still get through. Built, and off by default: a step that tries each check on a design broken on purpose. It is not yet part of a measured run.</p>',
           _standing(C["designs"]),
           f'<details class="more"><summary>How to read the tables, and what each state means</summary><p>{E(C["framing"])}</p>',
           '<p>Each row is a requirement. Each column is a way of checking it. Every status is computed by code from an evidence file; none is typed. '
           'A performance requirement counts as passing only when a measured value lies inside its bound, and the page says whether that was measured on the board, '
           'by post-route timing, or in simulation only. A requirement that depends on something outside the design, such as a network card or a second clock, '
           'is shown plainly as open until hardware verification has been done. Evidence that is older than the design files it is about is marked stale. '
           'Requirements here were drafted from the designs&#39; own documents; the summary of each design says how many a human has agreed, how many were agreed on the owner&#39;s delegation, and how many are still drafts. A requirement counts as named by passing checks only when its passing evidence meets the method mix its kind needs.</p>',
           '</details><h2 id="designs" class="plain">Design by design</h2><p>Open a design for its requirements, the evidence for each and the gaps.</p>']
    for g in C["designs"]:
        s = g["summary"]
        out.append(f'<h2 id="{E(g["design"])}">{E(g["design"])}</h2>' + verified_page.panel((C.get("verified") or {}).get(g["path"])) + f'<p>{E(s["line"])}</p>')
        out.append(f'<div class="facts"><div class="fact"><div class="n">{s["requirements"]}</div><p>requirements</p></div>'
                   f'<div class="fact"><div class="n">{s["by_state"].get("verified", 0)}</div><p>named by passing checks</p></div>'
                   f'<div class="fact"><div class="n">{s["external_hardware_done"]} of {s["external"]}</div><p>requirements that depend on an external element closed by hardware verification</p></div></div>')
        big = len(g["requirements"]) > 30 or g["source_schema"].endswith("v0") or not any(i["method"] == "board_measurement" for i in g["items"])
        m = matrix(g)
        out.append(f'<details class="more"><summary>Matrix of {E(g["design"])}</summary>{m}</details>' if big else m)
        out.append("<h3>Gaps</h3>" + gaps(g))
        if not big:
            out.append("<h3>Each requirement, with its evidence</h3>" + "".join(requirement(g, r) for r in g["requirements"]))
        out.append(f'<p class="muted small">Files: {link(g["path"] + "/verif/matrix.md", "matrix.md")} {link(g["path"] + "/verif/testplan.yaml", "testplan.yaml")}</p>')
    out.append(f'<p>Schema, status rules and the gate are in {link("flow/trace_v1.py", "flow/trace_v1.py")}; the earlier requirement tags are in '
               f'<a href="{REPO}/blob/main/docs/traceability.md">docs/traceability.md</a>.</p>')
    return "".join(out)
