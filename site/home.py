"""The home page's business sections (brief 417): what is shown where, from site/home/home.yaml, checked against the records.

    site/data/home.json    what the page reads (written by site/export.py)

Where it stands, the next step, what a team of FPGA engineers would get, one job as a picture and how the checking is built. A sentence that states
a result is asserted against a record, so that the build stops when the record no longer says it."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import yaml

import agent_page
import expertise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
e = html.escape
STATES = ("Shown", "Shown once", "Partly shown", "Built in", "Design aim")


def build() -> dict:
    y = yaml.safe_load((HERE / "home" / "home.yaml").read_text())
    for g in y["team"]["gains"]:
        assert g["state"] in STATES and g["catch"], g["id"]
        assert g["state"] == "Design aim" or g["records"], f"{g['id']}: {g['state']} without a record"
        assert not re.search(r"\d", " ".join(g[k] for k in ("title", "text", "how", "catch"))), f"{g['id']}: a figure typed in the prose"
        g["records"] = [expertise.link(r) for r in g["records"]]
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


def status(H: dict) -> str:
    S = H["status"]
    return (f'<h2 id="judgement">Where it stands</h2><p class="answer"><strong>{e(S["answer"])}</strong></p>'
            + "".join(f"<p>{e(t)}</p>" for t in S["lines"]))


def next_step(H: dict, again: bool = False) -> str:
    N, A = H["next"], H["author"]
    return (f'<div class="nextstep"><p><a class="bigstep" href="{e(N["href"])}">{e(N["label"])} &rarr;</a></p>' + ("" if again else f'<p>{e(N["text"])}</p>') +
            f'<p class="small">{e(A["by"])} <a href="{e(A["url"])}" rel="me">{e(A["label"])}</a>.</p></div>')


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


PACK = ["Questions, answered", "Design and tests", "Tool reports", "Requirements against checks", "Run record"]


def desk_picture() -> str:
    """What reaches the engineer: the request goes in, a pack of evidence comes back, and the engineer judges it."""
    desc = ("The engineer writes the request. FPGA Force hands back " + ", ".join(p.lower() for p in PACK)
            + ". The engineer judges the evidence and signs off, or sends it back.")

    def draw(wide: bool) -> str:
        o = []
        if wide:
            w, h = 760, 214
            o.append(_box(2, 78, 138, 56, ["Engineer:", "the request"], True) + _head(140, 106, 178, 106))
            o.append(_box(178, 78, 138, 56, ["FPGA Force"]) + _head(316, 106, 354, 106))
            for i, p in enumerate(PACK):
                o.append(_box(354, 4 + 42 * i, 224, 36, [p]))
            o.append(_head(578, 106, 620, 106) + _box(620, 66, 138, 80, ["Engineer:", "judges and", "signs off"], True))
        else:
            w, h = 360, 420
            o.append(_box(60, 2, 240, 44, ["Engineer: the request"], True) + _head(180, 46, 180, 68))
            o.append(_box(60, 68, 240, 40, ["FPGA Force"]) + _head(180, 108, 180, 130))
            for i, p in enumerate(PACK):
                o.append(_box(60, 130 + 40 * i, 240, 34, [p]))
            o.append(_head(180, 324, 180, 350) + _box(60, 350, 240, 66, ["Engineer:", "judges and signs off"], True))
        return _svg("desk" + ("w" if wide else "n"), w, h, "What reaches the engineer", desc, "".join(o))
    return ('<figure class="hmfig desk">' + agent_page.both(draw(True), draw(False))
            + "<figcaption>What a run hands the engineer. Solid boxes are the engineer's.</figcaption></figure>")


def job_picture() -> str:
    desc = ("The engineer writes the request and answers the agents' questions. The engineer agrees the specification. One agent writes the tests and another "
            "the design, with a wall between them. Code reads the tool reports. The engineer judges the evidence and approves loading the board.")

    def draw(wide: bool) -> str:
        o = []
        if wide:
            w, h = 760, 168
            o.append(_box(2, 52, 92, 60, ["Request,", "answers"], True) + _head(94, 82, 110, 82))
            o.append(_box(110, 52, 108, 60, ["Specification", "agreed"], True))
            o.append('<path class="run" d="M218 82 L227 82 L227 30 L236 30"/><path class="run" d="M227 82 L227 134 L236 134"/>')
            o.append(_box(236, 4, 124, 52, ["Test writer"]) + _box(236, 108, 124, 52, ["Design writer"]))
            o.append('<rect class="wall" x="240" y="77" width="116" height="10"/><text x="298" y="102" text-anchor="middle">wall</text>')
            o.append('<path class="run" d="M360 30 L384 30 L384 66 L400 66"/><path class="run" d="M360 134 L384 134 L384 98 L400 98"/>')
            o.append(_box(400, 52, 108, 60, ["Code reads", "the reports"]) + _head(508, 82, 524, 82))
            o.append(_box(524, 52, 104, 60, ["Evidence", "judged"], True) + _head(628, 82, 644, 82))
            o.append(_box(644, 52, 114, 60, ["Board load", "approved"], True))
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
        return _svg("job" + ("w" if wide else "n"), w, h, "One job from request to board", desc, "".join(o))
    return '<figure class="hmfig">' + agent_page.both(draw(True), draw(False)) + "</figure>"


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
                    f'<p><b>{e(g["state"])}:</b> {e(g["how"])}</p><p><b>The catch:</b> {e(g["catch"])}</p></div>' for g in T["gains"])
    cards += (f'<div class="gain" id="team-cannot"><h3>{e(T["cannot"]["title"])}</h3><ul>' + "".join(f"<li>{e(x)}</li>" for x in T["cannot"]["items"]) + "</ul></div>")
    records = "".join(f'<li><b>{e(g["title"])}</b> ' + " ".join(f'<a class="evsrc" href="{e(r["url"])}">{e(r["path"])}</a>' for r in g["records"]) + "</li>"
                      for g in T["gains"] if g["records"])
    return (f'<h2 id="gains">{e(T["heading"])}</h2>{desk_picture()}<div class="gains">{cards}</div><p>{e(T["settle"])}</p>'
            f'<details class="more"><summary>The records behind each</summary><ul>{records}</ul></details>'
            '<p><a href="why.html" id="why-cta">How the checking is done</a>, <a href="questions.html">what has not been tried</a> and '
            '<a href="story.html">what has not worked</a>. <a href="why.html#gains">What other businesses would gain</a>.</p>')


def job(H: dict, J: dict, replay: str) -> str:
    X = H["job"]
    return (f'<h2 id="journey">{e(X["heading"])}</h2><p>{e(X["intro"])}</p>{job_picture()}{strips(J)}'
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
