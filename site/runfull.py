"""One complete run, laid out whole (brief 417): run.html, from committed records only.

    site/data/fullrun.json    what the page reads (written by site/export.py)

The run is the one whose bitstream went to the board (site/journey.py names the same record). Its request, the interview, the design, the checks
with the requirement table, the reports and the board log are copied from the files; the words around them are written here, and each sentence
about what happened is asserted against a record, so that the build stops when a record no longer says it."""
from __future__ import annotations

import html
import json
import re
import textwrap
from pathlib import Path

import journey
import pictures

ROOT = journey.ROOT
e = html.escape
REPO = pictures.REPO
RUN = str(Path(journey.REACHED).parent)
BOARD_DIR = "results/341_board_bringup"


def text(rel: str) -> str:
    return (ROOT / rel).read_text()


def build() -> dict:
    rec, summ = journey.jload(journey.REACHED), journey.jload(f"{RUN}/summary.json")
    trace, verif = journey.jload(f"{RUN}/trace__trace.json"), journey.jload(f"{RUN}/verif__verif_gates.json")
    gates, board = journey.jload(f"{RUN}/base__gates.json"), journey.jload(journey.BOARD)
    questions = summ["questions"]["questions"]
    prof = summ["verification_profile"]["effective"]
    # what the page says, against the records
    assert rec["reached_stage9_pause"] and rec["all_stage_gates_pass"] and rec["bitstream_built"] and gates["pass"] and board["pass"]
    assert summ["oracle"] and summ["review"] == "off" and summ["documents"]["requirements_frozen_by_user"] is False
    assert all(d["status"] == "generated, not approved" for d in summ["documents"]["documents"])
    assert prof["verif_level"] == "V2" and prof["indep_spec_test"] is False and not trace["coverage"]["measured"]
    assert verif["stages"]["V2"]["pass"] and not verif["stages"]["V3"]["pass"]
    assert {q["status"] for q in questions} == {"answered", "defaulted"}
    writers = {t["role"] for t in summ["turn_trace"] if "hw_checks.py" in t["files_written"]}
    assert writers == {"rtl", "tests"}, "the page says who wrote the board checks"
    bringup = text(f"{BOARD_DIR}/README.md")
    for need in ("The clean March test ran one pass", "sample five RAM words and four ROM words", "not through the agent's own resume"):
        assert need in bringup, need

    reqs, replaced = [], 0
    for r in trace["requirements"]:
        how = []
        for m in r["methods"]:
            swap = any("replan formal->simulation" in v["via"] for v in m["verifications"])
            replaced += swap
            word = {"pass": "passed", "pending": "open: no board result when the table was made", "fail": "failed"}[m["status"]]
            how.append(("formal proof planned, run as a simulation" if swap else {"simulation": "simulation", "hardware": "board", "analysis": "tool report"}[m["method"]]) + ": " + word)
        reqs.append({"id": r["id"], "text": r["text"], "how": how})
    util = text(f"{RUN}/base__utilization.rpt")
    used = {k: re.search(rf"\|\s*{v}\s*\|\s*(\d+)", util)[1] for k, v in (("Look-up tables", "CLB LUTs"), ("Flip-flops", "CLB Registers"), ("Block RAMs", "Block RAM Tile"), ("DSP slices", "DSPs"))}
    checks = board["steps"]["bus_checks"]["checks"]
    assert all(c["ok"] for c in checks)
    power = board["steps"]["program_base"]["power_ok"]
    post = gates["warnings"]
    said = summ.get("customer_statements_327") or rec["customer_statements_327"]
    steps = journey.steps(rec, journey.summary(journey.REACHED))
    # brief 417, amendment 2: a short piece of the real thing in view for each part, cut from the record
    paras = [p for p in text(journey.REQUEST).split("\n\n") if p.strip()]
    (ram,) = [ln for p in paras for ln in p.split("\n") if ln.startswith("- A RAM of")]
    opening = [" ".join(paras[2].split()), ram[2:].replace("*", "")]
    assert opening[0].startswith("I want to prove") and "power-up contents" in opening[1]
    shown = []
    for start, how_ in (("Which address gets the injected fault", "answered"), ("What do the LEDs show", "defaulted")):
        (q,) = [q for q in questions if q["text"].startswith(start)]
        assert q["status"] == how_, start
        shown.append({"q": q["text"], "a": q["answer"], "how": "Answered by the model playing the customer" if how_ == "answered" else "Not answered, so the proposed default was taken"})
    core = text(f"{RUN}/design/rtl/p2_bram_rom_core.sv")
    cut = [re.search(p, core, re.M | re.S)[0] for p in (r'^    \(\* ram_style.*?^    end$', r'^    always_ff @\(posedge clk\) begin\n        if \(ram_we\).*?^    end$')]
    by_id = {r["id"]: r for r in reqs}
    rows = [by_id[i] for i in ("REQ-02", "REQ-14", "REQ-31")]
    assert any("run as a simulation" in h for h in rows[1]["how"]) and all("open" in h for h in rows[2]["how"])
    by_check = {c["name"]: c for c in checks}
    picked = [{"name": n.replace("_", " "), "detail": by_check[n]["detail"]} for n in ("ram_init_1023", "fault_run_errs", "clean_run_errs")]
    return {
        "opening": opening, "exchanges": shown, "excerpt": textwrap.dedent("\n\n".join(cut)), "rows": rows, "picked": picked, "board_count": len(checks),
        "request": text(journey.REQUEST), "request_path": journey.REQUEST,
        "questions": [{"q": q["text"], "a": q["answer"], "how": "answered by the model playing the customer" if q["status"] == "answered" else "not answered: the proposed default was taken"} for q in questions],
        "rtl": [{"path": f"{RUN}/design/rtl/{n}", "name": n, "code": text(f"{RUN}/design/rtl/{n}")} for n in ("p2_bram_rom_top.sv", "p2_bram_rom_core.sv")],
        "xdc": {"path": f"{RUN}/design/design.xdc", "code": text(f"{RUN}/design/design.xdc")},
        "used": used, "part": summ.get("part") or "xck26-sfvc784-2LV-c",
        "stages": [{"row": journey.agent_arch.STAGE_WORDS[s["row"]], "ok": s["ok"]} for s in steps],
        "requirements": reqs, "replaced": replaced,
        "report_checks": sorted(k.replace("_", " ") for k, v in gates["gates"].items() if v), "vivado": gates["vivado_version"],
        "timing": {"setup": rec["wns_ns"], "hold": rec["whs_ns"]},
        "warnings": [w["note"] for w in post],
        "power": {"total": power["total_w"], "limit": power["limit_w"], "junction": power["junction_c"], "junction_limit": power["junction_limit_c"]},
        "board_date": journey.jload("site/data/board.json")["agent_bringups"]["last_date"],
        "board_steps": [{"step": k.replace("_", " "), "ok": bool(v["pass"]), "note": v.get("note", "")} for k, v in board["steps"].items()],
        "board_checks": [{"name": c["name"].replace("_", " "), "detail": c["detail"]} for c in checks],
        "seconds": board["seconds"],
        "models": {"agents": summ["model"], "customer": summ["oracle_model"]},
        "statements": {k: said[k] for k in ("stated", "carried", "changed", "lost")},
        "run_id": rec["run_id"], "record": journey.REACHED, "run_folder": RUN, "board_record": journey.BOARD, "board_readme": f"{BOARD_DIR}/README.md",
    }


def _link(path: str, label: str) -> str:
    return f'<a class="evsrc" href="{REPO.replace("/blob/", "/tree/") if "." not in path.split("/")[-1] else REPO}{e(path)}">{e(label)}</a>'


def _table(head, rows, cls="tablewrap") -> str:
    h = "".join(f"<th>{e(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="{cls}" tabindex="0"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def _more(title: str, inner: str) -> str:
    return f'<details class="more"><summary>{e(title)}</summary>{inner}</details>'


def _pre(code: str) -> str:
    return f'<pre tabindex="0"><code>{e(code)}</code></pre>'


def _part(ident: str, title: str, line: str, inner: str) -> str:
    return f'<section class="runpart"><h2 id="{ident}">{e(title)}</h2><p>{e(line)}</p>{inner}</section>'


PARTS = [("request", "Request", "written in plain words"), ("questions", "Questions", "what it left open"), ("design", "Design", "code and constraints"),
         ("checks", "Checks", "simulation, by stage"), ("reports", "Reports", "timing and power"), ("board", "Board", "loaded and read back"),
         ("not-checked", "Not checked", "the holes")]


def _map() -> str:
    """The whole run as one picture, each part a link to its section."""
    return ('<nav class="runmap" aria-label="The parts of this run"><ol>'
            + "".join(f'<li><a href="#{i}"><b>{e(t)}</b><span>{e(s)}</span></a></li>' for i, t, s in PARTS) + "</ol></nav>")


def page(R: dict) -> str:
    out = ['<section class="hero"><p class="eyebrow">One complete run</p><h1>From a written request to a passing board</h1>'
           '<p class="lede">A memory test for a Kria KR260 board. FPGA Force built this design. A model answered the questions as the customer, '
           'and no engineer agreed the requirements or signed off the result.</p>'
           '<p>This run used the earlier interview, with one proposed answer for each question.</p>'
           '</section>', _map()]
    out.append(_part("request", "The request", "The user's request is one file, written as a user would write it. It asks for a memory that holds its contents, and a test of it that runs on the chip. Two extracts from it:",
                     '<blockquote class="piece">' + "".join(f"<p>{e(t)}</p>" for t in R["opening"]) + "</blockquote>"
                     + _more("Read the whole request, exactly as the agent was given it", _pre(R["request"]) + f'<p>{_link(R["request_path"], "The file")}</p>')))
    out.append(_part("questions", "The questions and answers",
                     "The agents asked what the request left open. Where no answer came, they took their own proposed default and recorded it.",
                     "".join(f'<div class="piece"><p><b>Asked:</b> {e(x["q"])}</p><p><b>{e(x["how"])}:</b> {e(x["a"])}</p></div>' for x in R["exchanges"])
                     + _more("Every question, with its answer", _table(["Question", "Answer", "How it was settled"], [[e(q["q"]), e(q["a"]), e(q["how"])] for q in R["questions"]]))))
    used = _table(["Resource", "Used"], [[e(k), e(v)] for k, v in R["used"].items()], "tablewrap fit")
    out.append(_part("design", "The design", "SystemVerilog for the top level and the core, and the constraints that place it on the board.",
                     '<p>From the core, where the two memories are declared, filled and read:</p>' + _pre(R["excerpt"])
                     + f'<p>On the chip: {e(R["used"]["Look-up tables"])} look-up tables, {e(R["used"]["Flip-flops"])} flip-flops, '
                       f'{e(R["used"]["Block RAMs"])} block RAMs and {e(R["used"]["DSP slices"])} DSP slices.</p>'
                     + "".join(_more(f'{f["name"]}, as built', _pre(f["code"]) + f'<p>{_link(f["path"], "The file")}</p>') for f in R["rtl"])
                     + _more("The constraints", _pre(R["xdc"]["code"]) + f'<p>{_link(R["xdc"]["path"], "The file")}</p>')
                     + _more("What it uses on the chip", used)))
    strip = ('<figure class="visits"><div class="vrow" role="img" aria-label="The stage visits in order, each passed or tried again">'
             + "".join(f'<span class="v {"y" if s["ok"] else "n"}" title="{e(s["row"])}"></span>' for s in R["stages"])
             + '</div><figcaption>One mark for each visit to a stage, in order. Filled: the checks passed. Hollow: a check did not pass and the stage was tried again.</figcaption></figure>')
    visits = _table(["Stage visited", "Result"], [[e(s["row"]), "checks passed" if s["ok"] else "tried again"] for s in R["stages"]], "tablewrap fit")
    reqs = _table(["Requirement", "What it says", "Named by, and result"], [[e(r["id"]), e(r["text"]), "<br>".join(e(h) for h in r["how"])] for r in R["requirements"]])
    out.append(_part("checks", "The checks",
                     "Code ran the simulations and read their results stage by stage. The table sets each requirement against the tests that name it.",
                     strip + _table(["Requirement", "What it says", "Named by, and result"], [[e(r["id"]), e(r["text"]), "<br>".join(e(h) for h in r["how"])] for r in R["rows"]], "tablewrap piece")
                     + _more("The stages in order", visits)
                     + _more("Every requirement against the tests that name it", "<p>Where a formal proof was planned and a simulation ran instead, the row says so. "
                             "The table was made before the board run, so its board rows are open.</p>" + reqs + f'<p>{_link(R["run_folder"] + "/trace__trace.md", "The table as the run wrote it")}</p>')))
    rep = ("<ul>" + "".join(f"<li>{e(x)}</li>" for x in R["report_checks"]) + "</ul>")
    out.append(_part("reports", "The reports", "Code read the tool's timing, power, design-rule and clock-crossing reports, and every check on them passed.",
                     f'<p class="piece">Worst setup slack <b>{R["timing"]["setup"]:+.3f} ns</b> and hold slack <b>{R["timing"]["hold"]:+.3f} ns</b>: timing is met. '
                     f'Predicted power <b>{R["power"]["total"]} W</b> against a limit of {R["power"]["limit"]:g} W.</p>'
                     + _more("The checks on the tool reports", f'<p>Vivado {e(R["vivado"])}.</p>' + rep)
                     + _more("Temperature", f'<p>Predicted junction temperature {R["power"]["junction"]} °C against {R["power"]["junction_limit"]:g} °C.</p>')
                     + _more("A warning left for a person", "<ul>" + "".join(f"<li>{e(w)}</li>" for w in R["warnings"]) + "</ul>")
                     + f'<p>{_link(R["run_folder"], "The run folder, with the reports")}</p>'))
    log = _table(["Step", "Result", "Note"], [[e(s["step"]), "passed" if s["ok"] else "failed", e(s["note"])] for s in R["board_steps"]])
    bus = _table(["Board check", "What was read"], [[e(c["name"]), e(c["detail"])] for c in R["board_checks"]])
    out.append(_part("board", "The board log", "After a person approved it, the design was loaded into the board's volatile memory and passed every one of the board checks.",
                     f'<p class="piece"><b>{R["board_count"]} of {R["board_count"]} board checks passed</b>, on {e(R["board_date"])}. Among them:</p><ul>'
                     + "".join(f'<li>{e(c["name"])}: <code>{e(c["detail"])}</code></li>' for c in R["picked"]) + "</ul>"
                     + _more("The steps of the board run", f'<p>Run on {e(R["board_date"])}, in {R["seconds"]:g} seconds.</p>' + log)
                     + _more("Every board check", bus)
                     + _more("How it was started", "<p>The owner approved the load. The bring-up command was then run directly, because the agent's own resume used up the approval without recording it. "
                             "That fault has since been mended; the mended path has not been tried on a board.</p>")
                     + f'<p>{_link(R["board_record"], "The bring-up record")} {_link(R["board_readme"], "Its write-up and limits")}</p>'))
    st = R["statements"]
    gaps = ["The request asks for many passes of the memory test on the board. The board run made one clean pass.",
            "The board checks read a few words of each memory, not all of them.",
            "The board checks were written by the design writer and the test writer, so they can share the run's reading of the request.",
            "No person approved the requirements, the verification plan or the design description.",
            "Functional coverage and mutation testing were not run for this run, and no separate specification test was.",
            "Planned formal proofs were replaced by simulation.",
            "This run is from an earlier set and is not counted in the success figures on the results page. Its record does not name the agent's version."]
    out.append(_part("not-checked", "What was not checked", "A passing run is not a proven design. These are its holes.",
                     "<ul>" + "".join(f"<li>{e(g)}</li>" for g in gaps) + "</ul>"
                     + _more("A word-matching check on the request", f'<p>A later check matches words between the customer\'s statements and the requirements. Of {st["stated"]} statements it counts '
                             f'{st["carried"]} as carried, {st["changed"]} as changed and {st["lost"]} as lost. It matches words only, so this is a reason to look and not a finding.</p>')
                     + _more("Which models did the work", f'<p>The agents were <code>{e(R["models"]["agents"])}</code> through Claude Code; the model playing the customer was <code>{e(R["models"]["customer"])}</code>.</p>')))
    out.append('<p class="next">Next: <a href="results.html">how often runs succeed</a>, or <a href="why.html">why the checks are built this way</a>.</p>')
    return "".join(out)
