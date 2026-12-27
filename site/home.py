"""The home page's business sections (brief 417): what is shown where, from site/home/home.yaml, checked against the records.

    site/data/home.json    what the page reads (written by site/export.py)

Where it stands, the next step, what a team of FPGA engineers would get, one job as a picture and how the checking is built. A sentence that states
a result is asserted against a record, so that the build stops when the record no longer says it."""
from __future__ import annotations

import html
import json
import math
import re
from pathlib import Path

import yaml

import agent_page
import expertise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
e = html.escape
RUNS = ("results/333_rate_baseline/records", "results/361_rate_round2/records")        # the two rounds of the fixed set, one record for each run
STATES = ("Shown", "Shown once", "Partly shown", "Built in", "Design aim")


def ci_checks(workflow: Path) -> int:
    """The jobs that a proposed change starts, with each matrix job counted once for each of its values."""
    y = yaml.safe_load(workflow.read_text())
    assert "pull_request" in (y.get(True) or y.get("on")), "the checks no longer run on a proposed change"
    n = 0
    for job in y["jobs"].values():
        matrix = (job.get("strategy") or {}).get("matrix") or {}
        assert not {"include", "exclude"} & set(matrix) and "if" not in job, "this job is not counted by the size of its lists"
        n += math.prod(len(v) for v in matrix.values())
    return n


def exists(X: dict) -> dict:
    """The strip under "Where it stands" (brief 423): what was built and measured, each figure from a committed file."""
    v = {k: expertise.evaluate(x["expr"], {"source": x["source"]}) for k, x in X["values"].items()}
    v["runs"] = sum(1 for r in RUNS for _ in (ROOT / r).glob("*/run_record.json"))
    v["merged"] = len(json.loads((HERE / "home/merged_changes.json").read_text())["merged"])
    v["checks"] = ci_checks(ROOT / ".github/workflows/ci.yml")
    for t in [X["heading"], X["note"], X["catch"], *(f["text"] for f in X["figures"])]:
        assert not re.search(r"\d", re.sub(r"\{\w+\}", "", t)), f"a figure typed in the prose: {t}"
    assert v["c_gate"] > v["c_tool"], "the example says that the check flagged more than the tool's own report"
    return {"heading": X["heading"], "note": X["note"], "values": v, "catch": X["catch"].format(**v), "catch_href": X["catch_href"],
            "figures": [{"n": v[f["n"]], "text": f["text"].format(**v), "href": f["href"]} for f in X["figures"]]}


def build() -> dict:
    y = yaml.safe_load((HERE / "home" / "home.yaml").read_text())
    for g in y["team"]["gains"]:
        assert g["state"] in STATES and g["catch"], g["id"]
        assert g["state"] == "Design aim" or g["records"], f"{g['id']}: {g['state']} without a record"
        assert not re.search(r"\d", " ".join(g[k] for k in ("title", "text", "how", "catch"))), f"{g['id']}: a figure typed in the prose"
        g["records"] = [expertise.link(r) for r in g["records"]]
    y["exists"] = exists(y["exists"])
    j = lambda p: json.loads((ROOT / p).read_text())                                    # noqa: E731
    bring = j("site/data/board.json")["agent_bringups"]
    assert (bring["n"], bring["passed"]) == (1, 1), "the status says that one design has passed on a board"
    for r in j("site/data/journey.json")["rounds"]:
        assert 2 * sum(x["state"] == "both" for x in r["dev"]) < len(r["dev"]), "the status says fewer than half pass both"
    assert not (ROOT / "site/data/eval1.json").exists(), "the status says there is no score on unseen tasks"
    stop = j("results/333_rate_baseline/records/p2_bram_rom_r3/run_record.json")
    assert "EXC-IGNORED" in stop["stop_detail"]["failing_line"] and not stop["bitstream_built"], "the tools gain rests on this stop"
    return y


# ---- pieces ---------------------------------------------------------------------------------------------------------------------------------


def compare(H: dict) -> str:
    missing, can = H["compare"]
    return f'<div class="compare"><p><strong>{e(missing)}</strong></p><p>{e(can)}</p></div>'


def status(H: dict) -> str:
    S = H["status"]
    return (f'<h2 id="judgement">Where it stands</h2><p class="answer"><strong>{e(S["answer"])}</strong></p><dl class="stand3">'
            + "".join(f'<div><dt>{e(x["label"])}</dt><dd>{e(x["text"])}</dd></div>' for x in S["lines"]) + "</dl>" + strip(H["exists"]))


def strip(X: dict) -> str:
    figures = "".join(f'<li><a href="{e(f["href"])}"><b>{f["n"]}</b> {e(f["text"])}</a></li>' for f in X["figures"])
    return (f'<h3 id="exists">{e(X["heading"])}</h3><p>{e(X["note"])}</p><ul class="exists">{figures}</ul>'
            f'<p>{e(X["catch"])} <a href="{e(X["catch_href"])}">How</a>.</p>')


def next_step(H: dict, again: bool = False) -> str:
    N, A = H["next"], H["author"]
    return (f'<div class="nextstep"><p><a class="bigstep" href="{e(N["href"])}">{e(N["label"])} &rarr;</a></p>' + ("" if again else f'<p>{e(N["text"])}</p>') +
            f'<p class="small">{"" if again else e(A["by"]) + " "}<a href="{e(A["url"])}" rel="me">{e(A["label"])}</a>.</p></div>')


def _svg(ident: str, w: int, h: int, title: str, desc: str, body: str) -> str:
    return (f'<svg class="hm" viewBox="0 0 {w} {h}" role="img" aria-labelledby="{ident}t {ident}d"><title id="{ident}t">{e(title)}</title>'
            f'<desc id="{ident}d">{e(desc)}</desc>{body}</svg>')


def _box(x, y, w, h, lines, you=False) -> str:
    cls = ' class="you"' if you else ""
    out = f'<rect{cls} x="{x}" y="{y}" width="{w}" height="{h}"/>'
    top = y + h / 2 - 8 * (len(lines) - 1) + 4.5
    for i, t in enumerate(lines):
        out += f'<text{" class=" + chr(34) + "inv" + chr(34) if you else ""} x="{x + w / 2:g}" y="{top + 16 * i:g}" text-anchor="middle">{e(t)}</text>'
    return out


def _head(x1, y1, x2, y2) -> str:
    """A straight arrow along one axis."""
    if y1 == y2:
        d = 6 if x2 > x1 else -6
        tip = f"M{x2} {y2} L{x2 - d} {y2 - 4} L{x2 - d} {y2 + 4} Z"
    else:
        d = 6 if y2 > y1 else -6
        tip = f"M{x2} {y2} L{x2 - 4} {y2 - d} L{x2 + 4} {y2 - d} Z"
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/><path d="{tip}"/>'


PACK = ["Questions and answers", "Design and tests", "Tool reports", "Requirements against checks", "Run record"]


def desk_picture(know: str) -> str:
    """What FPGA Force needs from the engineer, what it gives back, and what the engineer decides."""
    desc = ("It needs a request and answers from the engineer. It gives back " + ", ".join(p.lower() for p in PACK)
            + ". The engineer decides: sign off, or send it back.")

    def draw(wide: bool) -> str:
        o = []
        if wide:
            w, h = 760, 236
            o.append(_box(2, 92, 138, 72, ["It needs:", "a request,", "and answers"], True) + _head(140, 128, 178, 128))
            o.append(_box(178, 100, 138, 56, ["FPGA Force"]) + _head(316, 128, 354, 128))
            o.append('<text class="cap3" x="466" y="14" text-anchor="middle">It gives back</text>')
            for i, p in enumerate(PACK):
                o.append(_box(354, 24 + 42 * i, 224, 36, [p]))
            o.append(_head(578, 128, 620, 128) + _box(620, 88, 138, 80, ["You decide:", "sign off, or", "send it back"], True))
        else:
            w, h = 360, 446
            o.append(_box(60, 2, 240, 44, ["It needs: a request, and answers"], True) + _head(180, 46, 180, 68))
            o.append(_box(60, 68, 240, 40, ["FPGA Force"]) + _head(180, 108, 180, 130))
            o.append('<text class="cap3" x="190" y="124">It gives back</text>')
            for i, p in enumerate(PACK):
                o.append(_box(60, 130 + 40 * i, 240, 34, [p]))
            o.append(_head(180, 324, 180, 350) + _box(60, 350, 240, 66, ["You decide:", "sign off, or send it back"], True))
        return _svg("desk" + ("w" if wide else "n"), w, h, "What it needs, what it gives back, what you decide", desc, "".join(o))
    return ('<figure class="hmfig desk">' + agent_page.both(draw(True), draw(False)) + f"<figcaption>{e(know)}</figcaption></figure>")


# where each stage of the recorded run is on the job picture: the box (by journey row) the marker sits on, wide and narrow
AT_WIDE = {0: [48, 52], 1: [164, 52], 2: [298, 4], **{r: [454, 52] for r in range(3, 9)}, 9: [701, 52], 10: [701, 52]}
AT_NARROW = {0: [180, 2], 1: [180, 60], 2: [82, 128], **{r: [180, 228] for r in range(3, 9)}, 9: [180, 366], 10: [180, 366]}


def job_picture(J: dict) -> str:
    desc = ("The engineer writes the request and answers the agents' questions. The engineer agrees the specification. One agent writes the tests and another "
            "the design, with a wall between them. Code reads the tool reports. The engineer judges the evidence and approves loading the board.")
    (run,) = [R for R in J["runs"] if R["id"] == "reached"]

    def draw(wide: bool) -> str:
        o = []
        if wide:
            w, h = 760, 176
            o.append(_box(2, 52, 92, 60, ["Request,", "answers"], True) + _head(94, 82, 110, 82))
            o.append(_box(110, 52, 108, 60, ["Specification", "agreed"], True))
            o.append('<path class="run" d="M218 82 L227 82 L227 30 L236 30"/><path class="run" d="M227 82 L227 134 L236 134"/>')
            o.append(_box(236, 4, 124, 52, ["Test writer"]) + _box(236, 108, 124, 52, ["Design writer"]))
            o.append('<rect class="wall" x="240" y="77" width="116" height="10"/><text x="298" y="102" text-anchor="middle">wall</text>')
            o.append('<path class="run" d="M360 30 L384 30 L384 66 L400 66"/><path class="run" d="M360 134 L384 134 L384 98 L400 98"/>')
            o.append(_box(400, 52, 108, 60, ["Code reads", "the reports"]) + _head(508, 82, 524, 82))
            o.append(_box(524, 52, 104, 60, ["Evidence", "judged"], True) + _head(628, 82, 644, 82))
            o.append(_box(644, 52, 114, 60, ["Board load", "approved"], True))
            top = -10
        else:
            w, h = 360, 412
            o.append(_box(70, 2, 220, 40, ["Request and answers"], True) + _head(180, 42, 180, 60))
            o.append(_box(70, 60, 220, 40, ["Specification agreed"], True))
            o.append('<path class="run" d="M180 100 L180 110 L82 110 L82 128"/><path class="run" d="M180 110 L278 110 L278 128"/>')
            o.append(_box(10, 128, 144, 48, ["Test writer"]) + _box(206, 128, 144, 48, ["Design writer"]))
            o.append('<rect class="wall" x="175" y="120" width="10" height="64"/><text x="180" y="200" text-anchor="middle">wall</text>')
            o.append('<path class="run" d="M82 176 L82 214 L180 214 L180 228"/><path class="run" d="M278 176 L278 214 L180 214"/>')
            o.append(_box(70, 228, 220, 40, ["Code reads the reports"]) + _head(180, 268, 180, 296))
            o.append(_box(70, 296, 220, 40, ["Evidence judged"], True) + _head(180, 336, 180, 366))
            o.append(_box(70, 366, 220, 40, ["Board load approved"], True))
            top = -8
        at = AT_WIDE if wide else AT_NARROW
        x, y = at[run["steps"][0]["row"]]
        o.append(f'<g class="marker" data-at="{e(json.dumps(at))}" style="transform:translate({x}px,{y}px)"><circle r="8"/></g>')
        svg = _svg("job" + ("w" if wide else "n"), w, h - top, "One job from request to board", desc, "".join(o))
        return svg.replace(f'viewBox="0 0 {w} {h - top}"', f'viewBox="0 {top} {w} {h - top}"')
    steps = json.dumps([[s["row"], s["ok"], s["cap"]] for s in run["steps"]])
    return (f'<div class="player jobplay" id="job-play" role="group" aria-label="The recorded run that reached the board, on the job picture" data-steps="{e(steps)}">'
            '<figure class="hmfig">' + agent_page.both(draw(True), draw(False)) + "</figure>"
            f'<p class="cap">{e(run["steps"][0]["cap"].split(". ")[0])}.</p></div>')


def strips(J: dict) -> str:
    """The two recorded runs as short strips: one mark for each stage visit."""
    name = {"reached": "Reached the board", "stopped": "Stopped, no bitstream"}
    out = ['<figure class="visits">']
    for R in J["runs"]:
        steps = [s for s in R["steps"] if s["row"] < 9]
        marks = "".join(f'<span class="v {"y" if s["ok"] else "n"}" title="{e(J["rows"][s["row"]])}"></span>' for s in steps)
        end = '<span class="vend">board passed</span>' if R["id"] == "reached" else '<span class="v x"></span>'
        say = f'{name[R["id"]]}: ' + ", ".join(f'{J["rows"][s["row"]].lower()} {"passed" if s["ok"] else "not passed"}' for s in steps)
        out.append(f'<div class="vline"><span class="vlab">{e(name[R["id"]])}</span><div class="vrow" role="img" aria-label="{e(say)}">{marks}{end}</div></div>')
    out.append('<figcaption>One mark for each visit to a stage, from the run records. Filled passed; hollow did not pass; the cross is where the run stopped.</figcaption></figure>')
    return "".join(out)


def team(H: dict) -> str:
    T = H["team"]
    cards = "".join(f'<div class="gain" id="team-{e(g["id"])}"><h3>{e(g["title"])}</h3><p>{e(g["text"])}</p>'
                    f'<p><b>{e(g["state"])}:</b> {e(g["how"])}</p><p><b>The catch:</b> {e(g["catch"])}</p>'
                    + (f'<p class="small">{e(g["more"])}</p>' if g.get("more") else "") + "</div>" for g in T["gains"])
    cards += (f'<div class="gain" id="team-cannot"><h3>{e(T["cannot"]["title"])}</h3><ul>' + "".join(f"<li>{e(x)}</li>" for x in T["cannot"]["items"]) + "</ul></div>")
    records = "".join(f'<li><b>{e(g["title"])}</b> ' + " ".join(f'<a class="evsrc" href="{e(r["url"])}">{e(r["path"])}</a>' for r in g["records"]) + "</li>"
                      for g in T["gains"] if g["records"])
    return (f'<h2 id="gains">{e(T["heading"])}</h2>{desk_picture(T['know'])}<div class="gains">{cards}</div>'
            f'<details class="more"><summary>The records behind each</summary><ul>{records}</ul></details>'
            '<p><a href="why.html" id="why-cta">How the checking is done</a>, <a href="questions.html">what has not been tried</a> and '
            '<a href="story.html">what has not worked</a>.</p>')


def job(H: dict, J: dict, replay: str) -> str:
    X = H["job"]
    return (f'<h2 id="journey">{e(X["heading"])}</h2><p>{e(X["intro"])}</p>{job_picture(J)}<p class="small">{e(X["marker"])}</p>{strips(J)}'
            '<details class="more"><summary>Replay the two recorded runs</summary>'
            '<p>The request: a small memory design, to &ldquo;prove that block RAM contents survive configuration exactly&rdquo;.</p>' + replay
            + '<p class="small">The board step was started separately, at the project owner\'s request; the run did not carry on by itself. '
              'The two runs used different versions of FPGA Force, so they are not a comparison. The one that reached the board is from an earlier set and is '
              'not counted in the results; the one that stopped is. The board run made one pass of the memory test, where the request asks for many more.</p></details>')


def checking(H: dict, rounds: str) -> str:
    C = H["checking"]
    return (f'<h2 id="checking">{e(C["heading"])}</h2><ul class="limits3">' + "".join(f"<li>{e(t)}</li>" for t in C["points"]) + "</ul>"
            '<p>Each square is one full run from a written request.</p>' + rounds
            + '<ul class="limits3"><li><b>The fixes have shown no gain.</b> The rounds are too close to tell apart.</li>'
              '<li><b>There is no score on unseen tasks.</b> Every result so far is on tasks used while building it.</li></ul>'
              '<p>A first score on unseen tasks, and runs with an engineer in them, would change this view. <a href="results.html">All the results</a>.</p>')
