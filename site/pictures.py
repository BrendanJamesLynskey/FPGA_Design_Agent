"""The pictures of brief 414, drawn from site/data/journey.json: a request's path through the stages, the fixed set run by run, and the hidden
tests task by task. Each is complete without script (site/src/app.js adds the replay to the first), has a text alternative, and is drawn twice
where the words need it: a wide drawing and a narrow one, one shown."""
from __future__ import annotations

import html

import agent_page

e = html.escape
REPO = "https://github.com/BrendanJamesLynskey/FPGA_Design_Agent/blob/main/"

ABOUT = {
    "reached": ("Reached a board", "Drawn from the run's own record."),
    "stopped": ("Stopped, no bitstream", "The same request, a later version of the agent. It goes back to its plan twice, then runs out of tries."),
}


def _path(J: dict, R: dict, wide: bool) -> str:
    rows, steps = J["rows"], R["steps"]
    n = max(len(r["steps"]) for r in J["runs"])
    x0, x1, rh, top, rad, w = (190, 744, 25, 8, 7, 760) if wide else (132, 350, 23, 8, 4.6, 360)
    h = top + rh * len(rows) + 6
    pitch = (x1 - x0) / (n - 1)
    X = lambda k: x0 + pitch * k                                            # noqa: E731
    Y = lambda r: top + rh * r + rh / 2                                     # noqa: E731
    uid = f'jr-{R["id"]}-{"w" if wide else "n"}'
    end = steps[-1]
    alt = (f'{ABOUT[R["id"]][0]}. The path starts at {rows[steps[0]["row"]].lower()} and ends at {rows[end["row"]].lower()}, '
           + ("which it passes." if end["ok"] else "which it does not pass.") + " Each step is written out below the picture.")
    out = [f'<svg class="jr" viewBox="0 0 {w} {h}" role="img" aria-labelledby="{uid}t {uid}d"><title id="{uid}t">{e(ABOUT[R["id"]][0])}: the path of one request through the stages</title>'
           f'<desc id="{uid}d">{e(alt)}</desc>']
    for i, name in enumerate(rows):
        out.append(f'<line class="rule" x1="{x0 - 12}" y1="{Y(i):.1f}" x2="{x1 + 8}" y2="{Y(i):.1f}"/><text x="0" y="{Y(i) + 4:.1f}">{e(name)}</text>')
    for k, s in enumerate(steps):
        x, y = X(k), Y(s["row"])
        seg = ""
        if k:
            p = steps[k - 1]
            back = " back" if s["row"] < p["row"] else ""
            seg = f'<line class="jl{back}" x1="{X(k - 1):.1f}" y1="{Y(p["row"]):.1f}" x2="{x:.1f}" y2="{y:.1f}"/>'
        out.append(f'<g class="jseg" data-k="{k}">{seg}</g>')
    for k, s in enumerate(steps):
        x, y = X(k), Y(s["row"])
        out.append(f'<g class="jdot" data-k="{k}"><circle class="{"jy" if s["ok"] else "jn"}" cx="{x:.1f}" cy="{y:.1f}" r="{rad}"/></g>')
    if not end["ok"]:
        k, x, y = len(steps) - 1, X(len(steps) - 1), Y(end["row"])
        out.append(f'<g class="jdot" data-k="{k}"><line class="jx" x1="{x - rad:.1f}" y1="{y - rad:.1f}" x2="{x + rad:.1f}" y2="{y + rad:.1f}"/><line class="jx" x1="{x - rad:.1f}" y1="{y + rad:.1f}" x2="{x + rad:.1f}" y2="{y - rad:.1f}"/>'
                   f'<text class="jend" x="{x + (8 if wide else 6):.1f}" y="{y + 24:.1f}" text-anchor="end">stops here</text></g>')
    return "".join(out) + "</svg>"


def journey(J: dict) -> str:
    k = lambda c: f'<svg class="jr jkey" viewBox="0 0 16 16" aria-hidden="true"><circle class="{c}" cx="8" cy="8" r="6"/></svg>'       # noqa: E731
    out = ['<figure class="journey" id="journey-fig"><div class="jtabs" hidden></div>'
           f'<ul class="rkey"><li>{k("jy")}checks passed</li><li>{k("jn")}checks failed, tried again</li></ul>']
    for R in J["runs"]:
        name, cap = ABOUT[R["id"]]
        out.append(f'<div class="player jrun" data-run="{R["id"]}" role="group" aria-label="{e(name)}"><h3>{e(name)}</h3><div class="phost">'
                   + agent_page.both(_path(J, R, True), _path(J, R, False)) + f'<p class="cap" aria-live="polite">{e(cap)}</p></div>'
                   '<details class="more"><summary>The same steps in words</summary><ol class="jsteps">'
                   + "".join(f'<li>{e(s["cap"])}</li>' for s in R["steps"]) + f'</ol><p class="small muted">Drawn from <a href="{REPO}{R["source"]}">the run record</a>.</p></details></div>')
    return "".join(out) + "</figure>"


MARK = {"both": "passed the agent's own checks and every hidden test", "own": "passed the agent's own checks and failed a hidden test",
        "unpub": "passed the agent's own checks, hidden result not published", "no": "did not pass the agent's own checks"}


def _squares(rows: list[dict]) -> str:
    sq = "".join(f'<span class="sq3 {r["state"]}" title="{e(r["task"])}: {e(MARK[r["state"]])}"></span>' for r in rows)
    n = {k: sum(r["state"] == k for r in rows) for k in MARK}
    say = "; ".join(f"{n[k]} {MARK[k]}" for k in MARK if n[k])
    return f'<div class="sqs" role="img" aria-label="{len(rows)} runs: {e(say)}">{sq}</div>'


def rounds(J: dict) -> str:
    out = ['<figure class="rounds" id="rounds-fig"><div class="rpair">']
    for r in J["rounds"]:
        out.append(f'<div class="rpanel"><h3>{e(r["title"])}</h3><p>Benchmark tasks</p>{_squares(r["dev"])}<p>Small designs, repeated</p>{_squares(r["pilots"])}</div>')
    return ("".join(out) + '</div><ul class="rkey"><li><span class="sq3 both"></span>passed its own checks and the hidden tests</li>'
            '<li><span class="sq3 own"></span>passed its own checks, failed hidden tests</li>'
            '<li><span class="sq3 unpub"></span>passed its own checks, hidden result not published</li>'
            '<li><span class="sq3 no"></span>did not pass its own checks</li></ul></figure>')


def share(J: dict) -> str:
    """One row per benchmark development task: the share of its hidden tests passed in each round."""
    S = J["share"]

    def draw(wide: bool) -> str:
        x0, x1, rh, top, w = (210, 740, 24, 46, 760) if wide else (142, 348, 24, 46, 360)
        h = top + rh * len(S) + 6
        X = lambda v: x0 + (x1 - x0) * v / 100.0                            # noqa: E731
        uid = "sh" + ("w" if wide else "n")
        out = [f'<svg class="jr" viewBox="0 0 {w} {h}" role="img" aria-labelledby="{uid}t {uid}d"><title id="{uid}t">Hidden tests passed on each benchmark task, first round and second</title>'
               f'<desc id="{uid}d">{e("; ".join(r["task"] + ": " + ("the same" if r["first"] == r["second"] else "lower in the second round" if r["second"] < r["first"] else "higher in the second round") for r in S))}.</desc>']
        out.append(f'<text x="{X(50):.1f}" y="12" text-anchor="middle">share of hidden tests passed</text>')
        for v, t, a in ((0, "none", "start"), (50, "half", "middle"), (100, "all", "end")):
            out.append(f'<line class="rule" x1="{X(v):.1f}" y1="{top - 8}" x2="{X(v):.1f}" y2="{h - 6}"/><text x="{X(v):.1f}" y="32" text-anchor="{a}">{t}</text>')
        for i, r in enumerate(S):
            y, a, b = top + rh * i + rh / 2, X(r["first"]), X(r["second"])
            name = r["task"].split("_", 1)[1].replace("_", " ")
            out.append(f'<g><title>{e(r["task"])}: first round {r["first"]:g} percent, second round {r["second"]:g} percent</title><text x="0" y="{y + 4:.1f}">{e(name)}</text>')
            if r["first"] != r["second"]:
                out.append(f'<line class="jl" x1="{a:.1f}" y1="{y:.1f}" x2="{b:.1f}" y2="{y:.1f}"/><circle class="jn" cx="{a:.1f}" cy="{y:.1f}" r="5"/>')
            out.append(f'<circle class="jy" cx="{b:.1f}" cy="{y:.1f}" r="5"/></g>')
        return "".join(out) + "</svg>"
    rows = "".join(f'<tr><td>{e(r["task"])}</td><td class="num">{r["first"]:g}</td><td class="num">{r["second"]:g}</td></tr>' for r in S)
    return ('<figure class="sharefig" id="share-fig">' + agent_page.both(draw(True), draw(False))
            + '<figcaption>One row per benchmark task. The hollow mark is the first round, the filled mark the second; a filled mark alone means no change.</figcaption>'
              '<details class="more"><summary>The same figure as a table</summary><div class="tablewrap fit" tabindex="0"><table><thead><tr><th>Task</th><th class="num">First round, percent</th>'
              f'<th class="num">Second round, percent</th></tr></thead><tbody>{rows}</tbody></table></div></details></figure>')


def tally(rows: list[tuple[str, list[tuple[str, int]]]], key: list[tuple[str, str]], caption: str = "", ident: str = "") -> str:
    """Rows of squares, one square per case. ``rows``: (label, [(mark, how many), ...]); ``key``: (mark, what it means)."""
    words = dict(key)
    body = "".join(f'<div class="trow"><span class="tlab">{e(lab)}</span><div class="sqs" role="img" aria-label="{e("; ".join(f"{n} {words[m]}" for m, n in marks if n))}">'
                   + "".join(f'<span class="sq3 {m}"></span>' * n for m, n in marks) + "</div></div>" for lab, marks in rows)
    k = "".join(f'<li><span class="sq3 {m}"></span>{e(t)}</li>' for m, t in key)
    return (f'<figure class="tally"{f" id={chr(34)}{ident}{chr(34)}" if ident else ""}>{body}<ul class="rkey">{k}</ul>'
            + (f"<figcaption>{e(caption)}</figcaption>" if caption else "") + "</figure>")


def bars(rows: list[tuple[str, int]], label: str, caption: str) -> str:
    top = max(n for _, n in rows)
    return (f'<figure class="domfig"><ul class="dombars" aria-label="{e(label)}">' + "".join(
        f'<li><span class="dl dl-empty">{e(t)}</span><span class="db" aria-hidden="true"><span style="width:{100 * n / top:.1f}%"></span></span><span class="mono">{n}</span></li>' for t, n in rows)
        + f"</ul><figcaption>{e(caption)}</figcaption></figure>")
