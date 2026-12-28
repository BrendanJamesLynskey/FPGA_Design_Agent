"""HTML for the "Where we stand" block and the fixed-set section, both on /results (brief 347; the block left the home page in brief 417), from site/data/stand.json.

Native <details> drawers, closed. Every cell is escaped text from stand.json; there is no number typed here."""
from __future__ import annotations

import html

e = html.escape


def _more(title, inner, ident=""):
    return f'<details class="more"{f" id={chr(34)}{ident}{chr(34)}" if ident else ""}><summary>{e(title)}</summary>{inner}</details>'


def judgement(C: dict, picture: str = "") -> str:
    J = C.get("judgement")
    if not J:
        return ""
    ul = lambda xs: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul>"       # noqa: E731
    return (f'<h2 id="judgement">{e(J["question"])}</h2><p class="answer"><strong>{e(J["answer"])}</strong></p>'
            f'<p class="small muted">{e(J["nature"])} Last reviewed {e(J["reviewed"])}.</p>'
            + (f'<p>{e(J["picture"])}</p>{picture}' if picture else "") +
            f'<ul class="limits3">' + "".join(f"<li><b>{e(x['head'])}</b> {e(x['text'])}</li>" for x in J["limits"]) + "</ul>"
            + _more("What supports this view, with the figures", ul(J["for_it"])) + _more("What stands in the way, with the figures", ul(J["against_it"]))
            + _more("What would change it", f'<p>{e(J["would_change_it"])}</p>'))


def home(C: dict, picture: str = "") -> str:
    T = C["text"]
    rows = []
    for r in C["rows"]:
        when = f'<span class="small muted">As of {e(r["as_of"])}.</span>' if r["as_of"] else '<span class="small muted">No dated record yet.</span>'
        ev = " ".join(f'<a class="evsrc" href="{e(x["url"])}" title="{e(x["path"])}">{e(x["path"].split("/")[-1])}</a>' for x in r["evidence"])
        link = f' <a href="{e(r["link"]["href"])}">{e(r["link"]["label"])}</a>.' if r.get("link") else ""
        short = f'<span class="as">{e(r["short"])}</span>' if r.get("short") else ""
        rows.append(f'<details class="area standrow" id="stand-{e(r["id"])}"><summary><span class="an">{e(r["requirement"])}</span>{short}</summary><div class="abody"><p>{e(r["now"])}{link} {when}</p>'
                    + (f'<h4>In detail</h4><p>{e(r["more"])}</p>' if r.get("more") else "") + f'<h4>What this counts</h4><p>{e(r["counts"])}</p>'
                    + (f'<p class="evl">Records: {ev}</p>' if ev else "") + "</div></details>")
    return (judgement(C, picture) + f'<h2 id="stand">Requirement by requirement</h2><p>{e(T["intro"])}</p>' + '<div class="stand">' + "".join(rows) + "</div>")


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
    return f'<div class="tablewrap fit" tabindex="0"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def round2(C: dict, shares: str = "") -> str:
    R = C["set333"].get("round2")
    if not R:
        return ""
    S = R["share"]
    two = [[f'{name}: {r["own"].lower()}', r["runs"], r["all"], r["not_all"], r["none"]] for name, rows in R["two_by_two"] for r in rows]
    ev = " ".join(f'<a class="evsrc" href="{e(x["url"])}" title="{e(x["path"])}">{e(x["path"].split("/")[-1])}</a>' for x in R["evidence"][:-1])
    return ('<h3 id="round2">Did the later version do better?</h3>'
            '<p><strong>No gain was shown.</strong> The same runs on a later version of the agent cannot be told apart from the first round. Most benchmark tasks came out the same, '
            'and of those that moved, more went down than up.</p>' + shares
            + _more("Both rounds in figures", _grid(["Measure", "First", "Second"], R["rows"])
            + f'<p>Share of hidden tests, second round less first: {e(str(S["share_diff"]))} points, 95 percent interval {e(str(S["share_lo"]))} to '
              f'{e(str(S["share_hi"]))} (resampled over tasks). The smallest change this set would see four times in five is {e(str(S["det_share"]))} points.</p>')
            + '<h3 id="own-checks">Do the agent\'s own checks tell a right design from a wrong one?</h3>'
              '<p><strong>Not yet.</strong> A design that passed them was often still wrong, and in the first round most of those that failed them, and had a design to grade, '
              'passed every hidden test. The counts are small.</p>'
            + _more("The counts behind this", _grid(["Round and own checks", "Runs", "Passed every hidden test", "Failed a hidden test", "No design to grade"], two)
            + '<p>Development tasks only: the hidden-test verdicts of the pilots are not public. Timing and the bitstream are not counted in this table. '
              f'Records: {ev}</p>'))


def first_measurement(C: dict) -> str:
    M = C.get("first_measurement")
    if not M:
        return ""
    return (f'<h2 id="newest-measurement">{e(M["heading"])}</h2><p><strong>{e(M["outcome"])}</strong> {e(M["result"])} {e(M["baseline"])}</p><p>{e(M["limits"])}</p>' + _records(M))


def _records(x: dict) -> str:
    return "<p>Records: " + " ".join(f'<a class="evsrc" href="{e(i["url"])}" title="{e(i["path"])}">{e(i["path"].split("/")[-1])}</a>' for i in x["evidence"]) + "</p>"


def failures(C: dict) -> str:
    F = C["set333"].get("failures")
    if not F:
        return ""
    return (f'<h3 id="failures">{e(F["question"])}</h3><p><strong>{e(F["answer"])}</strong> {e(F["text"])}</p>'
            + _more("The causes, and what the records cannot say", "<ul>" + "".join(f"<li>{e(x)}</li>" for x in F["detail"]) + f'</ul><p>{e(F["limits"])}</p>' + _records(F)))


def audit(C: dict) -> str:
    A = C["set333"].get("audit")
    if not A:
        return ""
    table = _grid(["Task", "The request asks", "The hidden specification said", "Now"], [[r["task"], r["asks"], r["said"], r["now"]] for r in A["rows"]], num_from=9)
    return (f'<h3 id="benchmark-audit">{e(A["question"])}</h3><p><strong>{e(A["answer"])}</strong> {e(A["text"])}</p><p>{e(A["scored"])}</p>'
            + _more(A["summary"], f'<h4>How it was found</h4><p>{e(A["found"])}</p><h4>Where the two disagreed</h4>{table}<p>{e(A["effect"])}</p>'
                    f'<h4>Tests that asked too much</h4><p>{e(A["strict"])}</p><p>{e(A["both_ways"])}</p>' + _records(A)))


def results(C: dict, picture: str = "", shares: str = "") -> str:
    S, T = C["set333"], C["set333"]["text"]
    s = S["summary"]
    h = '<h2 id="set333">Success rate on the fixed set, December</h2>'
    if S["state"] == "done":
        h += ('<p>Each square is one full run: the agent gets a plain-English request, a model plays the customer, and the run goes as far as it can with no person helping.</p>' + picture)
    else:
        h += f'<p>{e(T["set333_intro"])}</p>'
    if S["state"] == "none":
        head = f'<p><span class="tag">In progress</span> {e(T["set333_none"])} {s["r_made"]} of the {s["r_total"]} planned runs are recorded.</p>'
    else:
        done = S["state"] == "done"
        tag = "Complete" if done else "In progress"
        two = S.get("round2")
        ok = two["rows"][0][1] if two else f'{s["r_ok"]} of {s["r_made"]}'
        head = (f'<p><span class="tag">{tag}</span> {s["r_made"]} of the {s["r_total"]} runs are recorded: <strong>{ok} passed every one of the agent\'s own checks</strong>.'
                + (f' Of the benchmark development tasks, {two["rows"][1][1]} passed both those checks and the hidden tests.' if two else "")
                + ("" if done else " This is not a rate until the whole set is in.") + "</p>"
                + (f'<p>{e(T["rescored"])}</p>' if two else
                   f'<p>Pilots: {s["pilots_ok"]} of {s["pilots_made"]} passed. Benchmark development tasks: {s["dev_ok"]} of {s["dev_made"]} passed.'
                   + (f' Interval ({s["r_level"]} percent Wilson): {s["r_lo"]} to {s["r_hi"]} percent.' if done else "") + "</p>"))
    shape = (f'<p class="small muted">The set: {s["n_pilots"]} designs, each run {s["r_repeats"]} times (the pilots, small designs written for this measurement), and {s["n_dev"]} benchmark development tasks, each run once: '
             f'{s["r_total"]} runs, on pinned versions of the agent (a flow fault found part-way was fixed and the affected runs were repeated; the report names both versions and lists the superseded runs).</p>')
    if S["state"] == "done":
        out = h + _more("The success rate in figures, its range, and what counts as a success", f'<p>{e(T["set333_intro"])}</p>' + head + shape + f'<p>{e(T["set333_what"])}</p>'
                        f'<p id="set333-both">{e(T["set333_both"])}</p>')
        out += _more("Scoring faults found along the way", f'<p>{e(T["set333_faults"])}</p>')
    else:
        out = h + head + shape + f'<p>{e(T["set333_what"])}</p>'
    if S["runs"]:
        out += (f'<details class="rules"><summary>Every recorded run: its outcome, how far it got, and why it did not succeed</summary>'
                + _table(S["runs"]) + '<p class="small muted">Failures are listed with the reason the run record gives. A run that stopped on a limit of the harness, such as the turn budget, counts as a failure like any other.</p></details>')
    lim = f'<p>{e(T["set333_limit"])} <a href="https://github.com/BrendanJamesLynskey/FPGA_Design_Agent/blob/main/results/394_detectable/README.md">How that was worked out</a>.</p>'
    if S["state"] != "done":
        return out + lim + '<p class="small muted">Records: ' + " ".join(f'<a class="evsrc" href="{e(x["url"])}">{e(x["path"])}</a>' for x in S["evidence"]) + "</p>"
    out += round2(C, shares) + failures(C) + audit(C)
    out += '<p><strong>The set is small.</strong> Only a large change in the agent could be confirmed with it.</p>' + _more("How large a change it could see", lim)
    if S["evidence"]:
        out += '<p class="small muted">Records: ' + " ".join(f'<a class="evsrc" href="{e(x["url"])}">{e(x["path"])}</a>' for x in S["evidence"]) + "</p>"
    return out
