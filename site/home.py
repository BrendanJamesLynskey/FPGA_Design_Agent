"""The home page's business sections (brief 417): what is shown where, from site/home/home.yaml, checked against the records.

    site/data/home.json    what the page reads (written by site/export.py)

What it is for, what has and has not been shown, in words (the figures are on the Results page: site/short.py), the next step, one job as a
picture, how the checking is built and, in a drawer, what a team would get. A sentence that states
a result is asserted against a record, so that the build stops when the record no longer says it."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import yaml

import agent_page
import expertise
import stand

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
    front = [*y["problem"].values(), *(y["adds"][k] for k in ("heading", "link")), *(x["text"] for k in ("adds", "progress") for x in y[k]["points"]), y["progress"]["who"], *y["shown"]["points"], y["author"]["who"], y["example"]["request"], y["example"]["open"], *(c[k] for c in y["example"]["choices"] for k in ("choice", "see")), *(x["text"] for x in y["status"]["lines"]), y["passes"]["heading"], y["passes"]["lead"], *(c[k] for c in y["passes"]["cases"] for k in ("title", "fine", "wrong")), *(y["passes"]["edges"][k] for k in ("heading", "text")), y["next"]["sister"]]
    assert not any(re.search(r"\d", t) for t in front), "the home page states the aim and holds no figure (brief 436)"
    j = lambda p: json.loads((ROOT / p).read_text())                                    # noqa: E731
    bring = j("site/data/board.json")["agent_bringups"]
    assert (bring["n"], bring["passed"]) == (1, 1), "the status says that one design has passed on a board"
    for r in j("site/data/journey.json")["rounds"]:
        assert 2 * sum(x["state"] == "both" for x in r["dev"]) < len(r["dev"]), "the detail says fewer than half pass both"
    passed = {n: [r for r in rows if r[1]] for n, rows in stand.dev_runs().items()}
    assert all(any(ok < tests for _, _, ok, tests in rows) for rows in passed.values()), "the first screen says that a design can pass its own checks and be wrong"
    assert not (ROOT / "site/data/eval1.json").exists(), "the status says there is no score on unseen tasks"
    stop = j("results/333_rate_baseline/records/p2_bram_rom_r3/run_record.json")
    assert "EXC-IGNORED" in stop["stop_detail"]["failing_line"] and not stop["bitstream_built"], "the tools gain rests on this stop"
    cdc = j("results/16_cdc_gate_2026_1/mutant_table.json")["rows"]                        # brief 488
    bad = [r for r in cdc if r["kind"] == "mutant"]
    assert all(r["gate_flags"] for r in bad) and 0.4 <= sum(not r["report_cdc_alone_flags"] for r in bad) / len(bad) <= 0.6, "the sentence on clock domain crossings"
    check_passes(cdc, j)
    E = y["passes"]["edges"]                                                            # brief 507
    row = re.search(r"^\| 500 \|.*The flow passed all (\d+) planted faults before; the checks catch all (\d+) and flag none of their clean twins", (ROOT / "docs/status.md").read_text(), re.M)
    assert row and row[1] == row[2], "edges: the status row of brief 500 no longer says that every planted fault passed before and is caught now"
    E["detail"] = [t.format(planted=row[1]) for t in E["detail"]]
    return y


def check_passes(cdc: list, j) -> None:
    """Brief 491: each sentence under "Mistakes that the usual checks miss" (brief 512) against its record. The pin check itself is run in site/tests/test_home_417.py."""
    good = [r for r in cdc if r["kind"] == "correct"]
    assert good and not any(r["gate_flags"] for r in good), "crossing: the check passed the correct designs"
    M = j("results/208/measured.json")
    V, found = M["vivado"], {r["arm"]: r["blocking"] for r in M["check"]}
    for part in ("a7", "k26"):
        none, grouped, kept = (V[f"{part}_u_{k}"]["route"] for k in ("none", "srclog", "genphys"))
        assert none["timing"]["wns"] < 0 < grouped["timing"]["wns"] and kept["timing"]["wns"] < 0, "mux: only declaring the source clocks exclusive made the timing pass"
        assert none["cdc"]["crossings"] and kept["cdc"]["crossings"] and not grouped["cdc"]["crossings"], "mux: the crossing is there and is no longer reported"
        assert found[f"{part}_u_srclog"] == ["CLKMUX-SRC-GROUPED"], "mux: the clock mux check finds the hidden crossing"
    jack = {k: c["pass"] for k, c in j("results/b30/hil_runs/b30_hil_audio_pinfault.hil.json")["checks"].items()}
    assert [k for k, ok in jack.items() if not ok] == ["tone_at_the_jack"] and len(jack) > 1, "pin: only the measurement at the jack fails"
    assert all(c["pass"] for c in j("results/b30/hil_runs/b30_hil_audio.hil.json")["checks"].values()), "pin: the unmoved design passes"
    assert "It passes simulation and every check made inside the FPGA" in (ROOT / "designs/b30_hil_audio_pinfault/AGENT.md").read_text(), "pin: simulation passes"


# ---- pieces ---------------------------------------------------------------------------------------------------------------------------------


def _timing(c: dict) -> str:
    """The door and the buzzer over time, for one choice: two step lines."""
    door = "M62 26 H96 V8 H220 V26 H250"
    buzz = {"once": "M62 56 H96 V38 H112 V56 H250", "held": "M62 56 H96 V38 H220 V56 H250",
            "repeat": "M62 56 H96 V38 H112 V56 H139 V38 H155 V56 H182 V38 H198 V56 H250"}[c["shape"]]
    return _svg("ex" + c["id"], 252, 62, f'{c["id"]}: {c["choice"]}', f'The door opens and later shuts. {c["see"]}',
                f'<text x="2" y="22">door</text><text x="2" y="52">buzzer</text><path class="run" d="{door}"/><path class="run" d="{buzz}"/>')


def example(H: dict) -> str:
    """One gap in one sentence of a request, the choices, and what each would give (brief 469)."""
    X = H["example"]
    cards = "".join(f'<li><p><strong>{e(c["id"])}. {e(c["choice"])}</strong></p>{_timing(c)}<p class="small">{e(c["see"])}</p></li>' for c in X["choices"])
    return (f'<figure class="gapex" id="gap-example"><p class="gapreq">&ldquo;{e(X["request"])}&rdquo;</p><p>{e(X["open"])}</p>'
            f'<ul>{cards}</ul><figcaption>{e(X["label"])}</figcaption></figure>')


def _rows(points: list) -> str:
    return '<dl class="stand3">' + "".join(f'<div><dt>{e(x["label"])}</dt><dd>{e(x["text"])}</dd></div>' for x in points) + "</dl>"


def about(H: dict) -> str:
    """Under the headline (brief 478): the problem, drawn; the idea; and what a pass does not tell you."""
    Q, D = H["problem"], H["adds"]
    return (f'<h2 id="problem">{e(Q["heading"])}</h2><p>{e(Q["known"])}</p><p>{e(Q["text"])}</p>{example(H)}'
            f'<h2 id="adds">{e(D["heading"])}</h2><p>{e(D["link"])}</p>{_rows(D["points"])}<p><a href="{e(D["habits"]["href"])}">{e(D["habits"]["label"])}</a>, and <a href="why.html#aims" id="why-cta">the aims</a>.</p>'
            f'{passes(H)}')


def progress(H: dict) -> str:
    """How far it is, with its detail in a drawer; below the know-how and the Navigator since 30 December."""
    W, X, L = H["progress"], H["shown"], H["progress"]["figures"]
    return (f'<h2 id="progress">{e(W["heading"])}</h2><div class="nextstep"><p>{e(W["who"])}</p>{_rows(W["points"])}<p><a href="{e(L["href"])}">{e(L["label"])}</a></p></div>'
            f'<details class="more" id="shown"><summary>{e(X["heading"])}</summary><h4>Shown</h4><ul class="limits3">' + "".join(f"<li>{e(t)}</li>" for t in X["points"])
            + f'</ul><h4>Not shown</h4>{_rows(H["status"]["lines"])}</details>')


def _fault(c: dict) -> str:
    """One small drawing for each case (brief 491); the ring marks the fault."""
    def cell(x, y, w, h, t):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/><text x="{x + w / 2:g}" y="{y + h / 2 + 4.5:g}" text-anchor="middle">{e(t)}</text>'
    ring = lambda x, y, r=13: f'<circle class="ring" cx="{x}" cy="{y}" r="{r}"/>'           # noqa: E731
    body = {
        "crossing": '<text x="52" y="14" text-anchor="middle">clock A</text><text x="200" y="14" text-anchor="middle">clock B</text><line class="split" x1="126" y1="4" x2="126" y2="92"/>'
                    + cell(16, 34, 72, 34, "register") + cell(164, 34, 72, 34, "register") + _head(88, 51, 164, 51) + ring(126, 51),
        "mux": cell(22, 4, 78, 30, "on clock A") + cell(170, 4, 78, 30, "on A or B") + _head(100, 19, 170, 19) + '<text x="2" y="60">clock A</text><text x="2" y="90">clock B</text>'
               '<path class="run" d="M54 55 H104 M54 85 H104 M76 55 V42"/><path d="M76 34 L72 42 L80 42 Z"/><path class="shape" d="M104 46 L144 56 L144 84 L104 94 Z"/>'
               '<text x="124" y="75" text-anchor="middle">mux</text><path class="run" d="M144 70 H213 V42"/><path d="M213 34 L209 42 L217 42 Z"/>' + ring(135, 19),
        "pin": cell(4, 20, 104, 56, "chip: all pass") + _head(108, 34, 166, 34) + '<text x="172" y="38">light</text><text x="172" y="70">audio jack</text>'
               '<line class="split" x1="108" y1="65" x2="166" y2="65"/>' + ring(137, 65),
    }[c["id"]]
    return _svg("ps" + c["id"], 252, 96, c["title"], c["alt"], body)


def passes(H: dict) -> str:
    X = H["passes"]
    cards = "".join(f'<li>{_fault(c)}<p><strong><a href="{e(c["href"])}">{e(c["title"])}</a></strong></p><p>{e(c["fine"])}</p><p><b>{e(c["wrong"])}</b></p></li>'
                    for c in X["cases"])
    return (f'<h2 id="passes">{e(X["heading"])}</h2><p>{e(X["lead"])}</p><ul class="passes">{cards}</ul>'
            f'<details class="more" id="edges-home"><summary>{e(X["edges"]["heading"])}</summary><p>{e(X["edges"]["text"])}</p></details>')


def next_step(H: dict) -> str:
    N, A = H["next"], H["author"]
    return (f'<h2 id="next-step">{e(N["heading"])}</h2><p>{e(A["who"])} <a href="{e(A["url"])}" rel="me">{e(A["label"])}</a>.</p><p>{e(N["sister"])}</p>')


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


OPENING = "The interview comes first."


BACK = "Dashed: work can go back from any step"
BACK_TIP = '<path d="M0 0 L-4 6 L4 6 Z" transform="translate({x} {y}) rotate({r})"/>'       # the tip points up; r turns it


def job_picture(J: dict) -> str:
    desc = ("The engineer writes the request and answers the agents' questions. The engineer agrees the specification. One agent writes the tests and another "
            "the design, with a wall between them. Code reads the tool reports. The engineer judges the evidence and approves loading the board. "
            "Work can go back from any step: a failed check returns to the design, and what the evidence or the board shows can reopen the specification.")
    (run,) = [R for R in J["runs"] if R["id"] == "reached"]

    def draw(wide: bool) -> str:
        o = []
        if wide:
            w, h = 760, 202
            o.append(_box(2, 52, 92, 60, ["Request,", "answers"], True) + _head(94, 82, 110, 82))
            o.append(_box(110, 52, 108, 60, ["Specification", "agreed"], True))
            o.append('<path class="run" d="M218 82 L227 82 L227 30 L236 30"/><path class="run" d="M227 82 L227 134 L236 134"/>')
            o.append(_box(236, 4, 124, 52, ["Test writer"]) + _box(236, 108, 124, 52, ["Design writer"]))
            o.append('<rect class="wall" x="240" y="77" width="116" height="10"/><text x="298" y="102" text-anchor="middle">wall</text>')
            o.append('<path class="run" d="M360 30 L384 30 L384 66 L400 66"/><path class="run" d="M360 134 L384 134 L384 98 L400 98"/>')
            o.append(_box(400, 52, 108, 60, ["Code reads", "the reports"]) + _head(508, 82, 524, 82))
            o.append(_box(524, 52, 104, 60, ["Evidence", "judged"], True) + _head(628, 82, 644, 82))
            o.append(_box(644, 52, 114, 60, ["Board load", "approved"], True))
            o.append('<path class="back" d="M454 112 L454 146 L366 146"/>' + BACK_TIP.format(x=360, y=146, r=-90))
            o.append('<path class="back" d="M701 112 L701 176 L164 176 L164 118"/><path class="back" d="M576 112 L576 176"/>' + BACK_TIP.format(x=164, y=112, r=0))
            o.append(f'<text x="432" y="195" text-anchor="middle">{BACK}</text>')
            top = -10
        else:
            w, h = 360, 436
            o.append(_box(70, 2, 220, 40, ["Request and answers"], True) + _head(180, 42, 180, 60))
            o.append(_box(70, 60, 220, 40, ["Specification agreed"], True))
            o.append('<path class="run" d="M180 100 L180 110 L82 110 L82 128"/><path class="run" d="M180 110 L278 110 L278 128"/>')
            o.append(_box(10, 128, 144, 48, ["Test writer"]) + _box(206, 128, 144, 48, ["Design writer"]))
            o.append('<rect class="wall" x="175" y="120" width="10" height="64"/><text x="180" y="200" text-anchor="middle">wall</text>')
            o.append('<path class="run" d="M82 176 L82 214 L180 214 L180 228"/><path class="run" d="M278 176 L278 214 L180 214"/>')
            o.append(_box(70, 228, 220, 40, ["Code reads the reports"]) + _head(180, 268, 180, 296))
            o.append(_box(70, 296, 220, 40, ["Evidence judged"], True) + _head(180, 336, 180, 366))
            o.append(_box(70, 366, 220, 40, ["Board load approved"], True))
            o.append('<path class="back" d="M290 248 L318 248 L318 182"/>' + BACK_TIP.format(x=318, y=176, r=0))
            o.append('<path class="back" d="M290 386 L356 386 L356 80 L296 80"/><path class="back" d="M290 316 L356 316"/>' + BACK_TIP.format(x=290, y=80, r=-90))
            o.append(f'<text x="180" y="428" text-anchor="middle">{BACK}</text>')
            top = -8
        at = AT_WIDE if wide else AT_NARROW
        x, y = at[run["steps"][0]["row"]]
        o.append(f'<g class="marker" data-at="{e(json.dumps(at))}" style="transform:translate({x}px,{y}px)"><circle r="8"/></g>')
        svg = _svg("job" + ("w" if wide else "n"), w, h - top, "One job from request to board", desc, "".join(o))
        return svg.replace(f'viewBox="0 0 {w} {h - top}"', f'viewBox="0 {top} {w} {h - top}"')
    steps = json.dumps([[run["steps"][0]["row"], True, OPENING], *([s["row"], s["ok"], s["cap"]] for s in run["steps"])])       # brief 491: it opens on the request, not on a check
    return (f'<div class="player jobplay" id="job-play" role="group" aria-label="The recorded run that reached the board, on the job picture" data-steps="{e(steps)}">'
            '<figure class="hmfig">' + agent_page.both(draw(True), draw(False)) + "</figure>"
            '<p class="cap">' + OPENING + "</p></div>")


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
                    f'<p><b>{e(g["state"])}:</b> {e(g["how"])}</p><p><b>The caveat:</b> {e(g["catch"])}</p>'
                    + (f'<p class="small">{e(g["more"])}</p>' if g.get("more") else "") + "</div>" for g in T["gains"])
    records = "".join(f'<li><b>{e(g["title"])}</b> ' + " ".join(f'<a class="evsrc" href="{e(r["url"])}">{e(r["path"])}</a>' for r in g["records"]) + "</li>"
                      for g in T["gains"] if g["records"])
    return (f'<h2 id="benefit">{e(T["heading"])}</h2><p>{e(T["aim"])}</p><details class="more" id="gains"><summary>{e(T["drawer"])}</summary>{desk_picture(T["know"])}<div class="gains">{cards}</div>'
            f'<h4>The records behind each</h4><ul>{records}</ul></details>')


def job(H: dict, J: dict, replay: str) -> str:
    X = H["job"]
    return (f'<h2 id="journey">{e(X["heading"])}</h2><p>{e(X["intro"])}</p>{job_picture(J)}<p class="small">{e(X["marker"])}</p>'
            '<details class="more"><summary>Replay the two recorded runs</summary>'
            '<p>The request: a small memory design, to &ldquo;prove that block RAM contents survive configuration exactly&rdquo;.</p>' + strips(J) + replay
            + '<p class="small">In the run that reached the board nobody judged the evidence. The board step was started separately, at the project owner\'s request; the run did not carry on by itself. '
              'The two runs used different versions of FPGA Force, so they are not a comparison. The one that reached the board is from an earlier set and is '
              'not counted in the results; the one that stopped is. The board run made one pass of the memory test, where the request asks for many more.</p></details>'
            f'<p><a class="bigstep" href="{e(H["next"]["href"])}">{e(H["next"]["label"])} &rarr;</a></p>')


def checking(H: dict) -> str:
    C = H["checking"]
    return (f'<details class="more" id="checking"><summary>{e(C["heading"])}</summary><ul class="limits3">' + "".join(f"<li>{e(t)}</li>" for t in C["points"])
            + "<li><b>No gain from the fixes.</b> Two rounds of the same tasks are too close to tell apart.</li>"
              "<li><b>No score on unseen tasks.</b> Every result so far is on tasks used while building it.</li></ul>"
              "<p>A first comparison is in: at the asking stage, FPGA Force's new way of asking did no better than a plain model's, and scored slightly lower. "
              "That comparison built no designs.</p>"
              "<p>In a first test with a simulated customer, a short round of questions led to many more correct designs. That was partly because the customer corrected the agent's own choices. "
              "That test compared asking with not asking. The questions were a plain model's, not FPGA Force's own. The tasks were small and public, with one run each, in simulation.</p>"
              "<p>A first score on unseen tasks and runs with an engineer in them would change this view.</p></details>")
