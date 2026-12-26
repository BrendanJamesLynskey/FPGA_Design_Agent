"""HTML and figure for the role-separation block (brief 263), from site/data/separation.json. No number is typed here: the matrix cells,
the walls and the lists all come from separation.json, which site/separation.py builds from the agent's role jails."""
from __future__ import annotations

import html

import agent_page as ap

E = html.escape

WHY = (
    ("The Modeller and the Verifier cannot read the RTL",
     "Tests derived from the code confirm the code's own bugs. A model and tests written from the spec alone can disagree with the design, and a disagreement is the only way a misreading shows. "
     "A team keeps the verification engineer apart from the designer for the same reason: someone who does not share the designer's assumptions catches what the designer misses."),
    ("The Designer cannot write the spec or the tests",
     "A designer who could edit the spec could make the spec match the bug. A designer who could edit the tests could make them pass. The Designer can read the model and the tests, and cannot change them. "
     "When it finds a real gap in the requirements it raises a gap report, which becomes a question for the person; it does not fix the spec itself."),
    ("No role can reach the hidden tests",
     "A hidden bench, not the agent's own tests, decides whether a benchmark design passes. The hidden spec and tests sit outside the design folder, which is all a role's file tools can reach, "
     "so the agent cannot read them, tune to them or edit them."),
)


ORDER = ("spec", "design", "verif")


def _lane_block(L, x, y, w):
    """One lane's text: its name, the human role it mirrors, its agents, what it takes in and what it hands on. Returns (svg, height)."""
    out = [ap.text(x + 12, y + 24, L["name"], "t"), ap.text(x + 12, y + 43, f'In a team: {L["human"]}', "s"),
           ap.text(x + 12, y + 59, ("Agent: " if len(L["roles"]) == 1 else "Agents, in order: ") + ", ".join(L["roles"]), "s")]
    yy = y + 82
    for head, items in (("Takes in", L["inputs"]), ("Hands on", L["outputs"])):
        out.append(ap.text(x + 12, yy, head, "s"))
        ls = ap.wrap(", ".join(items) or "nothing", w - 24, 13)
        out.append(ap.lines(x + 12, yy + 17, ls, "", 16))
        yy += 17 + 16 * len(ls) + 10
    return "".join(out), yy - y


def _marks(D):
    """Numbers each crossing in the order of D['flows']."""
    return {f["id"]: i + 1 for i, f in enumerate(D["flows"])}


def _flow(F, n, d, bx, by, blocked_at=None):
    """A crossing: a path, its number badge, and (when blocked) a cross where it meets the wall. Focusable; the reason is the tooltip."""
    blocked = F["status"] == "blocked"
    tip = f'{n}. {F["label"]}: ' + (f'blocked. {F["reason"]}.' if blocked else "allowed.")
    g = [f'<g class="sepflow {F["status"]}" data-flow="{E(F["id"])}" data-status="{F["status"]}" tabindex="0" role="img" aria-label="{E(tip)}"><title>{E(tip)}</title>',
         f'<path class="{"sepx-line" if blocked else "ed"}" d="{d}"' + ("" if blocked else ' marker-end="url(#%s-ah)"') + "/>"]
    if blocked and blocked_at:
        cx, cy = blocked_at
        g.append(f'<path class="sepx" d="M{cx - 6} {cy - 6} L{cx + 6} {cy + 6} M{cx + 6} {cy - 6} L{cx - 6} {cy + 6}"/>')
    g.append(f'<circle class="sepbadge" cx="{bx}" cy="{by}" r="9"/><text class="sepn" x="{bx}" y="{by + 4}" text-anchor="middle">{n}</text></g>')
    return "".join(g)


def diagram_wide(D):
    p = "sepw"
    L = {l["id"]: l for l in D["lanes"]}
    F = {f["id"]: f for f in D["flows"]}
    N = _marks(D)
    xs = {"spec": 20, "design": 360, "verif": 700}
    w, top = 280, 76
    blocks = {k: _lane_block(L[k], xs[k], top, w) for k in ORDER}
    h = max(v[1] for v in blocks.values()) + 14
    bot = top + h
    b = []
    for k in ORDER:
        b.append(ap.box(xs[k], top, w, h) + blocks[k][0])
    b.append(ap.box(xs["spec"] + w - 96, top + h - 34, 84, 22, "chip2") + ap.text(xs["spec"] + w - 54, top + h - 19, "You", "", "middle"))
    for wx in (330, 670):                                              # the walls
        b.append(f'<line class="sepwall" x1="{wx}" y1="{top - 10}" x2="{wx}" y2="{bot + 10}"/>')
    ya, yb, yc = top + 110, top + 160, top + 210
    fl = []
    fl.append(_flow(F["spec_to_design"], N["spec_to_design"], f"M{xs['spec'] + w} {ya} H{xs['design'] - 3}", 345, ya - 16).replace("%s", p))
    fl.append(_flow(F["design_writes_spec"], N["design_writes_spec"], f"M{xs['design']} {yb} H{336}", 345, yb - 16, (326, yb)))
    fl.append(_flow(F["checks_to_design"], N["checks_to_design"], f"M{xs['verif']} {ya} H{xs['design'] + w + 3}", 685, ya - 16).replace("%s", p))
    fl.append(_flow(F["design_writes_checks"], N["design_writes_checks"], f"M{xs['design'] + w} {yb} H{664}", 685, yb - 16, (674, yb)))
    fl.append(_flow(F["verif_reads_rtl"], N["verif_reads_rtl"], f"M{xs['design'] + w} {yc} H{664}", 685, yc - 16, (674, yc)))
    # spec to the Verifier goes over the top of the Designer lane
    fl.append(_flow(F["spec_to_verif"], N["spec_to_verif"], f"M230 {top} V42 H840 V{top - 3}", 530, 42).replace("%s", p))
    gy = bot + 28
    fl.append(_flow(F["gap_from_design"], N["gap_from_design"], f"M500 {bot} V{gy} H160 V{bot + 3}", 330, gy).replace("%s", p).replace('class="ed"', 'class="ed gap"'))
    fl.append(_flow(F["gap_from_verif"], N["gap_from_verif"], f"M840 {bot} V{gy} H500", 700, gy).replace("%s", p).replace('class="ed"', 'class="ed gap"').replace(f"marker-end=\"url(#{p}-ah)\"", ""))
    hy = gy + 34
    hid = "".join(["<g>", f'<rect class="band" x="20" y="{hy}" width="960" height="50" rx="6"/>',
                   ap.text(500, hy + 21, "Hidden tests: kept outside the design folder; they decide whether a benchmark design passes", "", "middle"),
                   ap.text(500, hy + 39, "No role can read or write them" if F["hidden_judges"].get("walled") else "", "s", "middle"), "</g>"])
    fl.append(_flow(F["hidden_judges"], N["hidden_judges"], f"M420 {bot} V{hy - 3}", 436, hy - 12).replace("%s", p))
    dots = "".join(f'<circle class="sepdot" r="4" style="offset-path:path(\'{d}\')"/>' for d in
                   (f"M{xs['spec'] + w} {ya} H{xs['design']}", f"M{xs['verif']} {ya} H{xs['design'] + w}", f"M230 {top} V42 H840 V{top}", f"M420 {bot} V{hy}"))
    return ap.svg(p, 1000, hy + 66, "".join(b) + hid + "".join(fl) + dots, "The spec, design and verification lanes, the walls between them and the crossings the code allows or blocks", "sepsvg")


def diagram_narrow(D):
    p = "sepn"
    L = {l["id"]: l for l in D["lanes"]}
    F = {f["id"]: f for f in D["flows"]}
    N = _marks(D)
    w, x = 290, 38
    blocks, ys, y = {}, {}, 16
    for k in ORDER:
        blocks[k] = _lane_block(L[k], x, y, w)
        ys[k] = y
        y += blocks[k][1] + 14 + 70
    b = []
    hs = {k: blocks[k][1] + 14 for k in ORDER}
    for k in ORDER:
        b.append(ap.box(x, ys[k], w, hs[k]) + blocks[k][0])
    b.append(ap.box(x + w - 78, ys["spec"] + hs["spec"] - 34, 66, 22, "chip2") + ap.text(x + w - 45, ys["spec"] + hs["spec"] - 19, "You", "", "middle"))
    e1, e2 = ys["spec"] + hs["spec"], ys["design"] + hs["design"]
    s2, s3 = ys["design"], ys["verif"]
    for wy in ((e1 + s2) / 2, (e2 + s3) / 2):
        b.append(f'<line class="sepwall" x1="{x - 10}" y1="{wy}" x2="{x + w + 10}" y2="{wy}"/>')
    m1, m2 = (e1 + s2) / 2, (e2 + s3) / 2
    fl = []
    fl.append(_flow(F["spec_to_design"], N["spec_to_design"], f"M{x + 60} {e1} V{s2 - 3}", x + 60, m1 - 14 - 0).replace("%s", p))
    fl.append(_flow(F["design_writes_spec"], N["design_writes_spec"], f"M{x + 140} {s2} V{m1 + 6}", x + 140, m1 + 20, (x + 140, m1 + 0)))
    fl.append(_flow(F["checks_to_design"], N["checks_to_design"], f"M{x + 60} {s3} V{e2 + 3}", x + 60, m2 + 4).replace("%s", p))
    fl.append(_flow(F["design_writes_checks"], N["design_writes_checks"], f"M{x + 140} {e2} V{m2 - 6}", x + 140, m2 - 20, (x + 140, m2)))
    fl.append(_flow(F["verif_reads_rtl"], N["verif_reads_rtl"], f"M{x + 220} {e2} V{m2 - 6}", x + 220, m2 - 20, (x + 220, m2)))
    yy = ys["spec"] + 110
    fl.append(_flow(F["spec_to_verif"], N["spec_to_verif"], f"M{x + w} {yy} H{x + w + 20} V{ys['verif'] + 40} H{x + w + 3}", x + w + 20, ys["design"] + 40).replace("%s", p))
    fl.append(_flow(F["gap_from_design"], N["gap_from_design"], f"M{x} {ys['design'] + 40} H14 V{ys['spec'] + 60} H{x - 3}", 14, ys["design"] + 20).replace("%s", p).replace('class="ed"', 'class="ed gap"'))
    fl.append(_flow(F["gap_from_verif"], N["gap_from_verif"], f"M{x} {ys['verif'] + 40} H14", 14, ys["verif"] + 40).replace("%s", p).replace('class="ed"', 'class="ed gap"').replace(f"marker-end=\"url(#{p}-ah)\"", ""))
    hy = ys["verif"] + hs["verif"] + 26
    hid = (ap.box(x, hy, w, 62, "band") + ap.text(x + w / 2, hy + 22, "Hidden tests", "", "middle")
           + ap.text(x + w / 2, hy + 40, "outside the design folder; no role", "s", "middle") + ap.text(x + w / 2, hy + 54, "can reach them", "s", "middle")
           + f'<g class="sepflow allowed" data-flow="hidden_judges" data-status="allowed" tabindex="0" role="img" aria-label="{N["hidden_judges"]}. {E(F["hidden_judges"]["label"])}: allowed."><title>{E(F["hidden_judges"]["label"])}</title>'
           f'<circle class="sepbadge" cx="{x + w - 20}" cy="{hy + 31}" r="9"/><text class="sepn" x="{x + w - 20}" y="{hy + 35}" text-anchor="middle">{N["hidden_judges"]}</text></g>')
    return ap.svg(p, 370, hy + 80, "".join(b) + hid + "".join(fl), "The spec, design and verification lanes, stacked, with the walls between them and the crossings the code allows or blocks", "sepsvg")


def crossings(D):
    """The same crossings as text: for screen readers and the phone, with each blocked one's reason."""
    N = _marks(D)
    items = []
    for f in D["flows"]:
        st = "allowed" if f["status"] == "allowed" else "blocked"
        why = f' Reason: {f["reason"]}.' if f["reason"] else ""
        items.append(f'<li value="{N[f["id"]]}"><b>{E(st.capitalize())}:</b> {E(f["label"])}.{E(why)}</li>')
    return f'<ol class="sepcross">{"".join(items)}</ol>'


def figure(D, big=False):
    return ('<figure class="sepfig' + (" big" if big else "") + '">' + ap.both(diagram_wide(D), diagram_narrow(D))
            + "<figcaption>Three lanes, as in a hardware team, with a wall between each. Solid arrows are the crossings the code allows. A crossed arrow stops at the wall: the code refuses it. "
              "Dashed arrows are gap reports, which become a question for you. Hover or focus a crossing for its reason; the list below says the same in words.</figcaption>"
            + crossings(D) + "</figure>")


def _cell(D, v):
    w = D["cell_words"][v]
    return f'<td class="sep-{v}">{E(w)}</td>'


def matrix(D):
    head = "".join(f'<th scope="col" title="{E(c["gloss"])}">{E(c["label"])}</th>' for c in D["columns"])
    rows = "".join(f'<tr><th scope="row">{E(r["label"])}</th>' + "".join(_cell(D, r["cells"][c["id"]]) for c in D["columns"]) + "</tr>" for r in D["rows"])
    return (f'<div class="tablewrap" tabindex="0"><table class="sepmx"><thead><tr><th scope="col">Role</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="small muted">Each cell is read from the role jail in <code>{E(D["source"])}</code> by trying a read and a write on a sample path for that column, '
            f'and a site test rebuilds the table from the code and fails if this page differs. The flow itself, not a role, writes the build reports and runs the hidden tests.</p>')


def summary(D):
    cols = "".join(f'<div><h3>{E(l["name"])}</h3><p>In a team: the {E(l["human"])}.</p><p class="small muted">Takes in: {E(", ".join(l["inputs"]))}. Hands on: {E(", ".join(l["outputs"]))}.</p></div>' for l in D["lanes"])
    return (f'<section class="sepsum"><h2 id="separate-agents">Separate agents, as in a hardware team</h2>'
            '<p class="lede">On a hardware team, different people write the spec, design the RTL and verify it. FPGA Force is built the same way: three separate agents, each with its own job, '
            'inputs and outputs. The verification agent never sees the RTL, and the design agent cannot edit the spec or the tests.</p>'
            f'{figure(D)}<div class="who">{cols}</div>'
            '<p>The walls are file permissions that the tool enforces, not requests in a prompt, and the page says which rules are only prompts. '
            'The reasons are the ones a team has: the spec is read independently, and a verifier who does not share the designer&#39;s assumptions catches what the designer misses. '
            '<a href="agent.html#separation">The matrix of who sees what, and why each wall is there &rarr;</a></p></section>')


def _conc_wide(C):
    p = "concw"
    rows = {r["id"]: r for r in C["figure"]}
    b, y0, bar_h, gap = [], 46, 34, 70
    xs = {"flow_before": (40, 200), "verification": (230, 640), "design": (230, 640), "flow_after": (670, 960)}
    names = {k["id"]: k["id"].replace("_", " ") for k in C["kinds"]}
    for i, rid in enumerate(("flow_before", "verification", "design", "flow_after")):
        r, y = rows[rid], y0 + i * gap
        x1, x2 = xs[rid]
        b.append(ap.text(x1 if rid != "flow_after" else 40, y - 14, r["label"], "s"))
        b.append(ap.box(x1, y, x2 - x1, bar_h, "nd"))
        n = len(r["kinds"])
        for j, k in enumerate(r["kinds"]):
            cx = x1 + (x2 - x1) * (j + 1) / (n + 1) if rid != "design" else x2 - 24
            b.append(f'<circle class="sepbadge" cx="{cx:g}" cy="{y + bar_h / 2:g}" r="7"/>')
            b.append(ap.text(cx, y + bar_h + 14, names[k], "s", "middle"))
    ymid = y0 + 3 * gap
    b.append(ap.text(40, ymid + 4, "The synthesis of the snapshot starts when the simulation passes and runs beside the rest of the gate; it is used only if the gate then passes.", "s"))
    jx = 655
    b.append(f'<line class="sepwall" x1="{jx}" y1="{y0 - 22}" x2="{jx}" y2="{y0 + 3 * gap - 20}"/>')
    b.append(ap.text(jx, y0 - 28, "joined before the gate", "s", "middle"))
    return ap.svg(p, 1000, ymid + 20, "".join(b), "Stage 2 with two lanes at once: the verification lane and the design lane post checkpoints in order, are joined before the gate, then the gate, its synthesis and the bitstream acceptance", "sepsvg")


def _conc_narrow(C):
    p = "concn"
    rows = {r["id"]: r for r in C["figure"]}
    b, y = [], 14
    for rid in ("flow_before", "verification", "design", "flow_after"):
        r = rows[rid]
        h = 36 + 18 * len(r["kinds"])
        b.append(ap.box(14, y, 342, h, "nd") + ap.text(26, y + 22, r["label"], "s"))
        for j, k in enumerate(r["kinds"]):
            b.append(f'<circle class="sepbadge" cx="34" cy="{y + 40 + 18 * j}" r="5"/>' + ap.text(46, y + 44 + 18 * j, k.replace("_", " "), "s"))
        y += h + 12
    return ap.svg(p, 370, y + 4, "".join(b), "Stage 2 with two lanes at once, stacked: the checkpoints each lane posts, in order", "sepsvg")


def concurrency_block(D):
    C = D["concurrency"]
    head = "".join(f'<th scope="col">{E(a["label"])}</th>' for a in C["actors"])
    def cell(v):
        return f'<td class="sep-{"rw" if v == "full" else "r" if v == "meta" else "none"}" title="{E(C["cell_words"][v])}">{E({"full": "sees it", "meta": "ids only", "none": "no"}[v])}</td>'
    rows = "".join(f'<tr><th scope="row"><code>{E(k["id"])}</code><br><span class="small muted">{E(k["what"])}. Posted by {E(", ".join(k["posters"]))}.</span></th>'
                   + "".join(cell(k["cells"][a["id"]]) for a in C["actors"]) + "</tr>" for k in C["kinds"])
    m = C.get("measured")
    meas = ""
    if m and m["pairs"]:
        pr = "".join(f'<tr><th scope="row">{E(x["design"])}</th><td>{x["seq_wall_s"]}</td><td>{x["conc_wall_s"]}</td><td>{x["seq_cost"]}</td><td>{x["conc_cost"]}</td>'
                     f'<td>{x["seq_passed"]} of {x["n_seq"]}</td><td>{x["conc_passed"]} of {x["n_conc"]}</td></tr>' for x in m["pairs"])
        meas = ('<h3>Measured</h3><p>Runs of the same design with the roles in turn and at the same time, stages 0 to 2, simulation and the stage-2 synthesis. Times are wall-clock seconds from the start of stage 2 to its first pass, '
                'costs are plan-cost estimates in US dollars for the stage-2 model calls (not billed), and a pair is one run of each arm, so no interval is claimed. '
                f'Across the {m["runs"]} runs, role-wall breaches: {m["breaches"]}; jail refusals (an attempt that was stopped): {m["refusals"]}. Records: <code>{E(m["source"])}</code>.</p>'
                '<div class="tablewrap" tabindex="0"><table><thead><tr><th scope="col">Design</th><th scope="col">Wall s, in turn</th><th scope="col">Wall s, at once</th><th scope="col">Cost, in turn</th>'
                f'<th scope="col">Cost, at once</th><th scope="col">Passed, in turn</th><th scope="col">Passed, at once</th></tr></thead><tbody>{pr}</tbody></table></div>')
    return ('<h2 id="concurrency">Roles at the same time (opt-in)</h2>'
            '<p>By default the spec, design and verification agents work in turn. With <code>--concurrency on</code> the verification lane writes the model and the tests from the frozen spec while the Designer writes the RTL, '
            'and each lane posts checkpoints (hashes, counts, port names, pass or fail per requirement, never a working file) to a log the other role can read through the same walls. '
            'A new RTL snapshot supersedes the old one, a result for a superseded snapshot is not credited, and a bitstream is accepted only with a passing verification of its own snapshot.</p>'
            f'<figure class="sepfig big concfig"><div class="agfig">{_conc_narrow(C)}</div><figcaption>The order of the checkpoints in stage 2 with two lanes. Each circle is a checkpoint kind from <code>{E(C["source"])}</code>; the figure shows order, not time.</figcaption></figure>'
            '<h3>Who sees which checkpoint</h3>'
            f'<div class="tablewrap" tabindex="0"><table class="sepmx"><thead><tr><th scope="col">Checkpoint</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="small muted">Each cell is generated from the same read lists as the table above (<code>{E(C["source"])}</code>); a site test rebuilds it from the code. A field made from the text of a file a role may not read is never delivered to it, '
            'and a post that quotes such a file is refused and logged. The checkpoint that would carry the bench\'s own error text (<code>tests_compile_stub</code>) is defined but not posted by this version.</p>' + meas)


def section(D):
    lanes = "".join(f'<li><b>{E(l["name"])}</b> ({E(", ".join(l["roles"]))}): the {E(l["human"])}\'s job. Takes in {E(", ".join(l["inputs"]))}; hands on {E(", ".join(l["outputs"]))}.</li>' for l in D["lanes"])
    why = "".join(f"<h3>{E(h)}</h3><p>{E(t)}</p>" for h, t in WHY)
    walls = "".join(f'<li>{E(w["text"])}</li>' for w in D["walls"])
    outside = "".join(f'<li>{E(o["text"])} <span class="small muted"><code>{E(o["path"])}</code></span></li>' for o in D["outside"])
    openl = "".join(f'<li>{E(o["text"])}</li>' for o in D["open"])
    return (
        '<h2 id="separation">Separate agents, as in a hardware team</h2>'
        '<p>A hardware team keeps the specification, the design and the verification in different hands, so the spec is read independently and the person checking the work does not share the designer\'s assumptions. '
        'The agent follows that split. It is three distinct agents, each with its own job, inputs and outputs, rather than one agent that switches modes. '
        'What each can see and change is set in code, and a role that tries something outside its list is refused.</p>'
        f'{figure(D, True)}<ul class="seplanes">{lanes}</ul>'
        '<h3>Who sees what</h3>' + matrix(D) + why
        + f'<details class="more"><summary>Every wall the tool enforces, each checked by a probe</summary><ul>{walls}</ul></details>'
        f'<details class="more"><summary>What other code holds, outside the role jails</summary><ul>{outside}</ul></details>'
        f'<details class="more"><summary>What is open, and what is only a prompt</summary><ul>{openl}</ul></details>' + concurrency_block(D))
