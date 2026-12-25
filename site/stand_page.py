"""HTML for the "Where we stand" block (home page) and the fixed-set section of /results (brief 347), from site/data/stand.json.

Native <details> drawers, closed. Every cell is escaped text from stand.json; there is no number typed here."""
from __future__ import annotations

import html

e = html.escape


def judgement(C: dict) -> str:
    J = C.get("judgement")
    if not J:
        return ""
    ul = lambda xs: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul>"       # noqa: E731
    return (f'<h2 id="judgement">{e(J["question"])}</h2><div class="judgement"><p><strong>{e(J["answer"])}</strong></p>'
            f'<p class="small muted">{e(J["nature"])} Last reviewed {e(J["reviewed"])}.</p>'
            f'<h3>What supports it</h3>{ul(J["for_it"])}<h3>What stands in the way</h3>{ul(J["against_it"])}'
            f'<p>{e(J["would_change_it"])} The figures and their records are <a href="#stand">just below</a>.</p></div>')


def home(C: dict) -> str:
    T = C["text"]
    rows = []
    for r in C["rows"]:
        when = f'<span class="small muted">As of {e(r["as_of"])}.</span>' if r["as_of"] else '<span class="small muted">No dated record yet.</span>'
        ev = " ".join(f'<a class="evsrc" href="{e(x["url"])}" title="{e(x["path"])}">{e(x["path"].split("/")[-1])}</a>' for x in r["evidence"])
        link = f' <a href="{e(r["link"]["href"])}">{e(r["link"]["label"])}</a>.' if r.get("link") else ""
        more = (f'<details class="rules"><summary>What this counts, and the detail</summary>'
                + (f'<p>{e(r["more"])}</p>' if r.get("more") else "") + f'<p>{e(r["counts"])}</p>'
                + (f'<p class="evl">Records: {ev}</p>' if ev else "") + "</details>")
        rows.append(f'<div class="standrow" id="stand-{e(r["id"])}"><h3>{e(r["requirement"])}</h3><p>{e(r["now"])}{link} {when}</p>{more}</div>')
    return (judgement(C) + f'<h2 id="stand">Where we stand</h2><p>{e(T["intro"])}</p><p class="small muted">{e(T["how_to_read"])}</p>'
            + '<div class="stand">' + "".join(rows) + "</div>")


def _table(runs):
    head = ["Task", "Kind", "Repeat", "Outcome", "Highest stage", "Benchmark hidden tests", "Why it did not succeed"]
    b = ""
    for r in runs:
        stage = f'{r["stage"]}' + (", then the stage-9 pause" if r["pause"] else "") if r["stage"] is not None else ""
        cells = [r["task"], r["kind"], r["run"], r["outcome"], stage, r["grader"] or "not graded", r["reason"]]
        tds = [f'<td class="num">{e(str(c))}</td>' if i in (2,) else f"<td>{e(str(c))}</td>" for i, c in enumerate(cells)]
        if r.get("detail"):
            tds[-1] = f'<td>{e(r["reason"])}<details><summary>The tool\'s message</summary><code>{e(r["detail"])}</code></details></td>'
        b += "<tr>" + "".join(tds) + "</tr>"
    h = "".join(f'<th class="num">{e(x)}</th>' if i == 2 else f"<th>{e(x)}</th>" for i, x in enumerate(head))
    return f'<div class="tablewrap" tabindex="0"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def _grid(head, rows, num_from=1):
    h = "".join(f'<th class="num">{e(x)}</th>' if i >= num_from else f"<th>{e(x)}</th>" for i, x in enumerate(head))
    b = "".join("<tr>" + "".join(f'<td class="num">{e(str(c))}</td>' if i >= num_from else f"<td>{e(str(c))}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tablewrap" tabindex="0"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def round2(C: dict) -> str:
    R = C["set333"].get("round2")
    if not R:
        return ""
    S = R["share"]
    two = [[name, r["own"], r["runs"], r["all"], r["not_all"], r["none"]] for name, rows in R["two_by_two"] for r in rows]
    ev = " ".join(f'<a class="evsrc" href="{e(x["url"])}" title="{e(x["path"])}">{e(x["path"].split("/")[-1])}</a>' for x in R["evidence"])
    return ('<h3 id="round2">The second round beside the first</h3>'
            '<p><strong>No gain was shown.</strong> The same runs on a later version of the agent cannot be told apart from the first round.</p>'
            + _grid(["Measure", "First round, as published", "First round, scored again", "Second round"], R["rows"])
            + f'<p>{e(C["set333"]["text"]["rescored"])}</p>'
            + f'<p class="small muted">Share of hidden tests, second round less first: {e(str(S["share_diff"]))} points, 95 percent interval {e(str(S["share_lo"]))} to '
              f'{e(str(S["share_hi"]))} (resampled over tasks). The smallest change this set would see four times in five is {e(str(S["det_share"]))} points.</p>'
            + '<h3 id="own-checks">Do the agent\'s own checks tell a right design from a wrong one?</h3>'
              '<p><strong>Not yet.</strong> A design that passed them was often still wrong, and in the first round most of those that failed them, and had a design to grade, '
              'passed every hidden test. The counts are small.</p>'
            + _grid(["Round", "The agent's own checks", "Runs", "Passed every hidden test", "Failed a hidden test", "No design to grade"], two, 2)
            + '<p class="small muted">Development tasks only: the hidden-test verdicts of the pilots are not public. Timing and the bitstream are not counted in this table. '
              f'Records: {ev}</p>')


def results(C: dict) -> str:
    S, T = C["set333"], C["set333"]["text"]
    s = S["summary"]
    h = ('<h2 id="set333">Success rate on the fixed set, December</h2>'
         f'<p>{e(T["set333_intro"])}</p>')
    if S["state"] == "none":
        head = f'<p><span class="tag">In progress</span> {e(T["set333_none"])} {s["r_made"]} of the {s["r_total"]} planned runs are recorded.</p>'
    else:
        done = S["state"] == "done"
        tag = "Complete" if done else "In progress"
        head = (f'<p><span class="tag">{tag}</span> {s["r_made"]} of the {s["r_total"]} runs are recorded: <strong>{s["r_ok"]} passed every one of the agent\'s own checks</strong> '
                f'and {s["r_fail"]} did not. Pilots: {s["pilots_ok"]} of {s["pilots_made"]} recorded. Benchmark development tasks: {s["dev_ok"]} of {s["dev_made"]} recorded.'
                + ("" if done else " This is not a rate until the whole set is in.")
                + (f' Interval ({s["r_level"]} percent Wilson): {s["r_lo"]} to {s["r_hi"]} percent.' if done else "") + "</p>")
    shape = (f'<p class="small muted">The set: {s["n_pilots"]} designs, each run {s["r_repeats"]} times (the pilots, small designs written for this measurement), and {s["n_dev"]} benchmark development tasks, each run once: '
             f'{s["r_total"]} runs, on pinned versions of the agent (a flow fault found part-way was fixed and the affected runs were repeated; the report names both versions and lists the superseded runs).</p>')
    out = h + head + shape + f'<p>{e(T["set333_what"])}</p>'
    if S["state"] == "done":
        out += f'<p id="set333-both">{e(T["set333_both"])}</p><p>{e(T["set333_faults"])}</p>'
    out += round2(C)
    if S["runs"]:
        out += (f'<details class="rules"><summary>Every recorded run ({len(S["runs"])}): outcome, highest stage, and why a run did not succeed</summary>'
                + _table(S["runs"]) + '<p class="small muted">Failures are listed with the reason the run record gives. A run that stopped on a limit of the harness, such as the turn budget, counts as a failure like any other.</p></details>')
    out += f'<p>{e(T["set333_limit"])} <a href="https://github.com/BrendanJamesLynskey/FPGA_Design_Agent/blob/main/results/394_detectable/README.md">How that was worked out</a>.</p>'
    if S["evidence"]:
        out += '<p class="small muted">Records: ' + " ".join(f'<a class="evsrc" href="{e(x["url"])}">{e(x["path"])}</a>' for x in S["evidence"]) + "</p>"
    return out
