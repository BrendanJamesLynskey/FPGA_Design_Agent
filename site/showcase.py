"""The Showcase section (brief 61): the index page and one page per showcase project, from site/showcase/*.yaml.

The data contract is documented in docs/showcase_pages.md. In short:
- one YAML file per project in site/showcase/ (a file whose name starts with "_" is ignored);
- `status` is `in_progress`, `planned` or `published`; only a `published` project gets a page, and only a published
  project may carry numbers;
- every number in a published page's text is a `{name}` placeholder filled from a committed result file by a value
  expression (the same forms as the expertise page, `python3 -c "import expertise; print(expertise.EXPR)"`);
- the hero is one of the shared graphics kit's kinds (`wave`, `hist`, `shmoo`), read from a committed JSON file in
  the normalised form the kit draws (validated here, so a page cannot ship a hero the kit cannot draw).

`build()` returns what site/data/showcase.json holds; `page_body()` renders a project page; `index_body()` the index.
"""
from __future__ import annotations

import glob
import html
import json
import re
from pathlib import Path

import yaml

import expertise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIR = HERE / "showcase"
REPO = "https://github.com/BrendanJamesLynskey/FPGA_Design_Agent"
E = html.escape

STATUS = {"published": "Measured", "in_progress": "In progress", "planned": "Planned"}
KINDS = ("wave", "hist", "shmoo")
#: words a showcase's text may hold that look like numbers but are names (parts, boards, standards, releases)
#: names that contain digits but are not measurements: AMD part names, families, boards, standards and the one Vivado
#: release published text may name. Deliberately not inherited from the expertise page: brief, PR and guide numbers
#: (Brief 37, PR #37, UG37) and mutant or rule ids (M37, C85) are not allowed in showcase text.
PROSE_OK = re.compile(
    r"\bVivado 2026\.1\b|\bxc[a-z0-9]+(?:-[a-z0-9]+)+\b|AXI4-Lite|AXI4-Stream|\bAXI[34]\b|\bDSP48(?:E[12])?\b|\b7-series\b|"
    r"\bZynq-7000\b|\bArtix-7\b|\bKintex-7\b|\bVirtex-7\b|\bV[0-3](?: to V[0-3])?\b|\bK26\b|\bKR260\b|\bKV260\b|"
    r"\bNexys A7(?:-100T)?\b|\bA7-100T\b|\bI2C\b|\bPS[78]\b|\b64b/66b\b|\b8b/10b\b|\b(?:1|10|25)G\b|\bDDR[2-5]\b|\bIEEE-1735\b",
    re.I)
#: the two Arm document numbers the AXI page cites, exactly and case-sensitively (no other "IHI dddd" is exempt)
PROSE_EXACT = re.compile(r"\bIHI 0022H\b|\bIHI 0051B\b")
#: any run of digits is a number wherever it stands (after a letter, '#', '.' or a hyphen too); a leading minus counts
NUM = re.compile(r"-?\d+(?:[.,]\d+)*")
REQUIRED = {"published": ["id", "title", "one_line", "board", "part", "headline", "hero", "story", "evidence", "limits"],
            "in_progress": ["id", "title", "one_line", "board", "what_it_will_show"],
            "planned": ["id", "title", "one_line"]}
STORY = ["problem", "how", "results", "agent"]
#: "What the agent did" reads in the order of the run: the request, the plan, the gates it passed, the human approvals
AGENT_ORDER = ["request", "plan", "gates", "approvals"]
#: the evidence drawer's groups, in order; a published page must have at least one item of each
EVIDENCE = {"record": "Run records and raw captures", "conditions": "Operating conditions (die temperature and rails)",
            "versions": "Tool versions and build ID", "requirements": "Requirements traced"}


class ContractError(ValueError):
    pass


def _numbers(s: str) -> list[str]:
    return [n for n in NUM.findall(PROSE_OK.sub(" ", PROSE_EXACT.sub(" ", str(s)))) if any(c.isdigit() for c in n)]


def _no_typed_numbers(where: str, s: str):
    bad = _numbers(re.sub(r"\{\w+\}", " ", str(s)))
    if bad:
        raise ContractError(f"{where}: typed number(s) {bad}; use a {{name}} placeholder with a value expression")


def _fill(where: str, text: str, values: dict) -> str:
    bad = [m for m in re.findall(r"\{[^{}]*\}|\{|\}", re.sub(r"\{\w+\}", "", str(text)))]
    if bad:
        raise ContractError(f"{where}: malformed placeholder(s) {bad}; write {{name}} with letters, digits and _ only")
    _no_typed_numbers(where, text)
    def one(m):
        k = m.group(1)
        if k not in values:
            raise ContractError(f"{where}: no value named {k}")
        return expertise.fmt(values[k])
    return re.sub(r"\{(\w+)\}", one, str(text))


def _values(spec: dict, where: str) -> dict:
    out = {}
    for k, v in (spec or {}).items():
        if not glob.glob(str(ROOT / v["source"])):
            raise ContractError(f"{where}: value {k}: no file {v['source']}")
        out[k] = expertise.evaluate(v["expr"], {"source": v["source"]})
    return out


def _get(doc, path):
    return expertise._path(doc, path) if path else doc


def hero_data(h: dict, where: str) -> dict:
    """Read and check the hero's normalised data (see docs/showcase_pages.md, "Hero kinds")."""
    if h.get("kind") not in KINDS:
        raise ContractError(f"{where}: hero.kind must be one of {KINDS}")
    p = ROOT / h["source"]
    if not p.exists():
        raise ContractError(f"{where}: hero source {h['source']} does not exist")
    d = _get(json.loads(p.read_text()), h.get("path"))
    k = h["kind"]
    need = {"wave": ["unit", "x", "signals"], "hist": ["unit", "samples", "bins"], "shmoo": ["x", "y", "points"]}[k]
    miss = [n for n in need if n not in d]
    if miss:
        raise ContractError(f"{where}: hero ({k}) data lacks {miss}")
    if k == "wave":
        n = len(d["x"])
        for s in d["signals"]:
            if len(s["v"]) != n or s.get("kind", "bit") not in ("bit", "bus", "wave", "text"):
                raise ContractError(f"{where}: wave signal {s.get('name')} has {len(s['v'])} values for {n} samples or a bad kind")
        if "captions" in d and len(d["captions"]) != n:
            raise ContractError(f"{where}: wave captions has {len(d['captions'])} entries for {n} samples")
        if "stages" in d:      # the staged option (docs/showcase_pages.md): exactly one stage is lit while the samples are revealed
            ph = [st.get("phase") for st in d["stages"]]
            if not d["stages"] or any(x not in ("before", "during", "after") for x in ph) or ph.count("during") != 1 \
                    or not all(st.get("name") for st in d["stages"]):
                raise ContractError(f"{where}: wave stages need a name each and phases before/during/after with exactly one during")
            if not any(st.get("captions") for st in d["stages"] if st["phase"] == "after"):
                raise ContractError(f"{where}: wave stages need an 'after' stage with a caption (the answer is the last frame)")
        names = [s["name"] for s in d["signals"]]
        for m in d.get("marks", []):
            if m.get("x") not in d["x"] or (m.get("signal") and m["signal"] not in names) or not m.get("label"):
                raise ContractError(f"{where}: wave mark {m} is not on the x axis, names no signal of the hero, or has no label")
    if k == "hist":
        if not d["samples"] or not (isinstance(d["bins"], int) and d["bins"] > 1):
            raise ContractError(f"{where}: hist needs samples and an integer bins > 1")
    if k == "shmoo":
        xs, ys = d["x"]["values"], d["y"]["values"]
        for pt in d["points"]:
            if pt["x"] not in xs or pt["y"] not in ys:
                raise ContractError(f"{where}: shmoo point {pt} is off the grid")
    return {"kind": k, "data": d, "source": h["source"]}


def load(directory: Path = DIR) -> list[dict]:
    out = []
    for p in sorted(directory.glob("*.yaml")):
        if p.name.startswith("_"):
            continue
        y = yaml.safe_load(p.read_text())
        st = y.get("status")
        if st not in STATUS:
            raise ContractError(f"{p.name}: status must be one of {list(STATUS)}")
        miss = [k for k in REQUIRED[st] if k not in y]
        if miss:
            raise ContractError(f"{p.name}: missing {miss}")
        if not re.fullmatch(r"[a-z0-9_]+", y["id"]):
            raise ContractError(f"{p.name}: id must be lower-case letters, digits and _")
        out.append((p.name, y))
    return out


ALLOWED = {"planned": {"id", "order", "status", "title", "one_line"},
           "in_progress": {"id", "order", "status", "title", "one_line", "board", "part", "what_it_will_show"},
           "published": {"id", "order", "status", "title", "one_line", "board", "part", "vivado", "values", "headline", "description",
                         "hero", "story", "evidence", "limits", "try_it", "fixture", "docs"}}
#: published fields whose strings are not page text checked for typed numbers: value expressions, file paths, the command
NOT_TEXT = {("story", "table", "source"), ("story", "table", "path"), ("story", "table", "link"),
            ("values",), ("hero", "source"), ("hero", "path"), ("hero", "kind"), ("evidence", "path"), ("evidence", "kind"),
            ("try_it", "command"), ("id",), ("status",), ("order",), ("vivado",), ("fixture",), ("docs",)}


def _check_tree(name: str, node, path=()):
    """Every string in a published entry (keys included) may hold a number only through a {name} placeholder."""
    key = tuple(p for p in path if not isinstance(p, int))
    if key[:1] == ("values",) or key in NOT_TEXT:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            _no_typed_numbers(f"{name}: {'.'.join(map(str, key))} key", str(k))
            _check_tree(name, v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _check_tree(name, v, path + (i,))
    elif isinstance(node, str):
        _no_typed_numbers(f"{name}: {'.'.join(map(str, key))}", node)


def resolve(name: str, y: dict, allow_fixtures: bool = False) -> dict:
    """One project, with every placeholder filled and the hero read; text fields of unpublished projects may hold no number."""
    st = y["status"]
    extra = set(y) - ALLOWED[st]
    if extra:
        raise ContractError(f"{name}: fields {sorted(extra)} are not allowed for status {st}")
    if st == "published":
        _check_tree(name, y)
        if str(y.get("vivado", "2026.1")) != "2026.1":
            raise ContractError(f"{name}: vivado must be 2026.1, the only release published text may name")
        if y.get("fixture") and not allow_fixtures:
            raise ContractError(f"{name}: a fixture page cannot be published from site/showcase")
        if not y.get("fixture") and not str(y["hero"].get("source", "")).startswith("results/"):
            raise ContractError(f"{name}: hero.source must be a committed file under results/")
        st_ = y.get("story") or {}
        if not st_.get("results") or not st_.get("agent"):
            raise ContractError(f"{name}: story.results and story.agent must not be empty")
        lim = y.get("limits") or {}
        if not (lim.get("not_measured") or lim.get("nulls")) or not lim.get("next"):
            raise ContractError(f"{name}: limits need at least one item not measured (or a null) and one next step")
        for e in y.get("evidence", []):
            if e.get("kind") == "record" and not e.get("path"):
                raise ContractError(f"{name}: an evidence record needs a path")
        # showcase standard item 7 (owner, 2026-11-13): the page links the project's engineering documentation, the README
        # written to docs/documentation_standard.md (brief 68)
        d = str(y.get("docs", ""))
        if not y.get("fixture") and not (re.fullmatch(r"(designs|results)/[\w.-]+/README\.md", d) and (ROOT / d).is_file()):
            raise ContractError(f"{name}: docs must name the project's README.md (docs/documentation_standard.md)")
    r = {"id": y["id"], "title": y["title"], "status": st, "status_label": STATUS[st], "order": y.get("order", 99)}
    if st != "published":
        for k in ("title", "one_line", "what_it_will_show", "board", "part"):
            if k in y:
                _no_typed_numbers(f"{name}: {k}", y[k])
                r[k] = y[k]
        return r
    vals = _values(y.get("values"), name)
    f = lambda k, t: _fill(f"{name}: {k}", t, vals)
    r["title"] = f("title", y["title"])
    r.update({"one_line": f("one_line", y["one_line"]), "board": y["board"], "part": y["part"], "headline": f("headline", y["headline"]),
              "vivado": y.get("vivado", "2026.1"), "values": vals})
    r["hero"] = hero_data(y["hero"], name)
    r["hero"]["caption"] = f("hero.caption", y["hero"].get("caption", ""))
    st_ = y["story"]
    miss = [k for k in STORY if k not in st_]
    if miss:
        raise ContractError(f"{name}: story lacks {miss}")
    r["story"] = {"problem": f("story.problem", st_["problem"]), "how": f("story.how", st_["how"]),
                  "results": [f("story.results", t) for t in st_["results"]],
                  "agent": {k: ([f("story.agent", t) for t in v] if isinstance(v, list) else f("story.agent", v)) for k, v in st_["agent"].items()}}
    if "results_table" in st_:
        rt = st_["results_table"]
        if not rt.get("head") or not rt.get("rows") or any(len(row) != len(rt["head"]) for row in rt["rows"]):
            raise ContractError(f"{name}: story.results_table needs head and rows of the same length")
        r["story"]["results_table"] = {"caption": f("story.results_table", rt.get("caption", "")),
                                       "head": [f("story.results_table", h) for h in rt["head"]],
                                       "rows": [[f("story.results_table", str(c)) for c in row] for row in rt["rows"]]}
    if "details" in st_:
        r["story"]["details"] = [{"title": f("story.details", d["title"]), "text": f("story.details", d["text"])} for d in st_["details"]]
    if "table" in st_:
        t = st_["table"]
        if not str(t.get("source", "")).startswith("results/") or not (ROOT / t["source"]).is_file():
            raise ContractError(f"{name}: story.table.source must be a committed file under results/")
        rows = _get(json.loads((ROOT / t["source"]).read_text()), t.get("path"))
        cols = [(c[0], c[1]) for c in t["columns"]]
        if not isinstance(rows, list) or not all(isinstance(x, dict) and all(c in x for c, _ in cols) for x in rows):
            raise ContractError(f"{name}: story.table rows must be objects with every column key")
        lk = t.get("link")
        if lk:
            for x in rows:
                if not glob.glob(str(ROOT / x[lk])):
                    raise ContractError(f"{name}: story.table link {x[lk]} does not exist")
        r["story"]["table"] = {"caption": f("story.table.caption", t.get("caption", "")), "columns": [[c, f("story.table", h)] for c, h in cols],
                               "rows": rows, "link": lk, "link_column": t.get("link_column", cols[0][0])}
    if "architecture" in st_:
        a = st_["architecture"]
        ids = {b[0] for b in a["blocks"]}
        for l in a.get("links", []):
            if l[0] not in ids or l[1] not in ids:
                raise ContractError(f"{name}: architecture link {l} names an unknown block")
        r["story"]["architecture"] = {"blocks": [[b[0], f("story.architecture", b[1])] for b in a["blocks"]],
                                      "links": [[l[0], l[1]] + ([f("story.architecture", l[2])] if len(l) > 2 else []) for l in a.get("links", [])]}
    for e in y["evidence"]:
        if e.get("kind") not in EVIDENCE:
            raise ContractError(f"{name}: evidence kind must be one of {list(EVIDENCE)}")
        if e.get("path") and not glob.glob(str(ROOT / e["path"])):
            raise ContractError(f"{name}: evidence path {e['path']} does not exist")
    miss = [k for k in EVIDENCE if k not in {e["kind"] for e in y["evidence"]}]
    if miss:
        raise ContractError(f"{name}: evidence lacks {miss} (say 'not recorded' in an item's text rather than leave a kind out)")
    r["evidence"] = [{"kind": e["kind"], "label": f("evidence.label", e["label"]), "path": e.get("path"), "text": f("evidence", e.get("text", ""))}
                     for e in y["evidence"]]
    lim = y["limits"]
    r["limits"] = {k: [f(f"limits.{k}", t) for t in lim.get(k, [])] for k in ("not_measured", "nulls", "next")}
    if "try_it" in y:
        r["try_it"] = {"command": y["try_it"]["command"], "note": f("try_it", y["try_it"].get("note", ""))}
    r["description"] = f("description", y.get("description", y["one_line"]))
    if y.get("docs"):
        r["docs"] = y["docs"]
    return r


def build(directory: Path = DIR, allow_fixtures: bool = False) -> dict:
    projects = [resolve(n, y, allow_fixtures) for n, y in load(directory)]
    projects.sort(key=lambda p: (list(STATUS).index(p["status"]), p["order"], p["title"]))
    return {"projects": projects, "counts": {s: sum(1 for p in projects if p["status"] == s) for s in STATUS}}


# ------------------------------------------------------------------------------------------------------- rendering

def _link(path: str, label: str | None = None) -> str:
    return f'<a href="{REPO}/tree/main/{E(path)}">{E(label or path)}</a>'


def card(p: dict, prefix: str = "") -> str:
    tag = f'<span class="tag{" run" if p["status"] != "published" else ""}">{E(p["status_label"])}</span>'
    title = f'<a href="{prefix}showcase/{p["id"]}.html">{E(p["title"])}</a>' if p["status"] == "published" else E(p["title"])
    board = f'<p class="small muted">{E(p["board"])}{(" (" + E(p["part"]) + ")") if p.get("part") else ""}</p>' if p.get("board") else ""
    body = f'<p>{E(p["one_line"])}</p>'
    if p["status"] == "published":
        body += f'<p class="sc-head"><b>{E(p["headline"])}</b></p>'
    elif p.get("what_it_will_show"):
        body += f'<p class="small"><span class="muted">What it will show:</span> {E(p["what_it_will_show"])}</p>'
    return f'<li class="sc-card sc-{p["status"]}" id="sc-{p["id"]}"><div class="vh"><h3>{title}</h3> {tag}</div>{board}{body}</li>'


def index_body(S: dict) -> str:
    pub = [p for p in S["projects"] if p["status"] == "published"]
    prog = [p for p in S["projects"] if p["status"] == "in_progress"]
    plan = [p for p in S["projects"] if p["status"] == "planned"]
    out = []
    if not pub:
        out.append("<p>None has a committed board result yet, so this page lists the work in progress and shows no numbers; "
                   "each project gets its page here when its first board result is committed.</p>")
    if pub:
        out.append('<h2 id="measured">Measured on the board</h2><ul class="sc-grid">' + "".join(card(p) for p in pub) + "</ul>")
    if prog:
        out.append('<h2 id="in-progress">Being built now</h2><p>Each page will lead with the measured result in one line and a replay '
                   'of the recorded data, then the problem, how it works, the results, what the agent did, the evidence and the limits.</p>'
                   '<ul class="sc-grid">' + "".join(card(p) for p in prog) + "</ul>")
    if plan:
        out.append('<details class="more"><summary>Planned next</summary><ul class="sc-plan">' +
                   "".join(f'<li><b>{E(p["title"])}.</b> {E(p["one_line"])}</li>' for p in plan) + "</ul></details>")
    return "\n".join(out)


def arch_svg(a: dict, pid: str) -> str:
    """The architecture diagram: blocks left to right (wide) or top to bottom (narrow), links labelled, from the data."""
    import agent_page as ap
    blocks = a["blocks"]
    idx = {b[0]: i for i, b in enumerate(blocks)}
    def lay(wide):
        n = len(blocks)
        if wide:
            W, bw, bh, gap = 940, min(170, (940 - 40 - 50 * (n - 1)) / n), 64, 50
            pos = {b[0]: (20 + i * (bw + gap), 40) for i, b in enumerate(blocks)}
            H = 150
        else:
            W, bw, bh, gap = 360, 220, 52, 56
            pos = {b[0]: (70, 16 + i * (bh + gap)) for i, b in enumerate(blocks)}
            H = 16 + n * (bh + gap)
        body, under = [], []
        for b in blocks:
            x, y = pos[b[0]]
            body.append(ap.box(x, y, bw, bh))
            rows = ap.wrap(b[1], bw - 16, 13)[:3]
            y0 = y + bh / 2 - (len(rows) - 1) * 8 + 4
            body.append(ap.lines(x + bw / 2, y0, rows, "", 16, "middle"))
        for l in a.get("links", []):
            (x1, y1), (x2, y2) = pos[l[0]], pos[l[1]]
            lab = l[2] if len(l) > 2 else ""
            if wide:
                fwd = idx[l[1]] > idx[l[0]]
                if fwd and idx[l[1]] == idx[l[0]] + 1:
                    d = f"M{x1 + bw:g} {y1 + bh / 2:g} L{x2:g} {y2 + bh / 2:g}"
                    tx, ty = (x1 + bw + x2) / 2, y1 + bh / 2 - 8
                else:      # a return or a skip: under the blocks
                    yb = y1 + bh + 24
                    d = f"M{x1 + bw / 2:g} {y1 + bh:g} L{x1 + bw / 2:g} {yb:g} L{x2 + bw / 2:g} {yb:g} L{x2 + bw / 2:g} {y2 + bh + 2:g}"
                    tx, ty = (x1 + x2 + bw) / 2, yb + 14
                body.append(ap.edge(d, f"sc{pid}{'w' if wide else 'n'}"))
                if lab:
                    body.append(ap.text(tx, ty, lab, "s", "middle"))
            else:
                if idx[l[1]] == idx[l[0]] + 1:
                    d = f"M{x1 + bw / 2:g} {y1 + bh:g} L{x2 + bw / 2:g} {y2:g}"
                    tx, ty = x1 + bw / 2 + 8, (y1 + bh + y2) / 2 + 4
                    body.append(ap.edge(d, f"sc{pid}n"))
                    if lab:
                        body.append(ap.text(tx, ty, lab, "s"))
                else:
                    xr = x1 + bw + 20 if idx[l[1]] < idx[l[0]] else x1 - 20
                    d = f"M{x1 + (bw if xr > x1 else 0):g} {y1 + bh / 2:g} L{xr:g} {y1 + bh / 2:g} L{xr:g} {y2 + bh / 2:g} L{x2 + (bw if xr > x1 else 0):g} {y2 + bh / 2:g}"
                    body.append(ap.edge(d, f"sc{pid}n"))
                    if lab:                # on a phone the side is too narrow: the label goes under the diagram
                        under.append(lab)
        for k, lab in enumerate(under):
            body.append(ap.text(W / 2, H + 4 + k * 16, "Loop on the right: " + lab, "s", "middle"))
        H += 16 * len(under)
        label = "Architecture: " + ", then ".join(b[1] for b in blocks)
        return ap.svg(f"sc{pid}{'w' if wide else 'n'}", W, H, "".join(body), label, "scarch")
    return ap.both(lay(True), lay(False))


def cell_text(v) -> str:
    """A table cell as a reader sees it: yes/no for a boolean, blank for none, otherwise the value as recorded."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    return str(v)


def paras(text: str) -> str:
    """Prose with blank-line paragraph breaks kept (a YAML string with \\n\\n)."""
    return "".join(f"<p>{E(p.strip())}</p>" for p in str(text).split("\n\n") if p.strip())


BUILT_BY = ("Built by a general coding agent working to the owner's brief, not by FPGA Force's own staged agent.")


def page_body(p: dict) -> str:
    S = p["story"]
    h = p["hero"]
    hero = (f'<figure><div class="player kit" id="hero-{p["id"]}" data-kit="{h["kind"]}" data-key="showcase_hero" '
            f'aria-label="{E(p["title"])}: replay of the recorded data"><div class="phost"><div class="kitart"></div>'
            f'<p class="cap" aria-live="polite"></p></div></div>'
            f'<figcaption>{E(h["caption"])} ({_link(h["source"], "replay data")})</figcaption></figure>')
    ag = S["agent"]
    order = [k for k in AGENT_ORDER if k in ag] + [k for k in ag if k not in AGENT_ORDER]
    ag = {k: ag[k] for k in order}
    agent_rows = "".join(f'<dt>{E(k.replace("_", " ").capitalize())}</dt><dd>' +
                         ("<ul>" + "".join(f"<li>{E(x)}</li>" for x in v) + "</ul>" if isinstance(v, list) else E(v)) + "</dd>"
                         for k, v in ag.items())
    ev = ""
    for k, t in EVIDENCE.items():
        ev += f"<h3>{E(t)}</h3><ul>" + "".join(
            f'<li>{_link(e["path"], e["label"]) if e["path"] else E(e["label"])}{(": " + E(e["text"])) if e["text"] else ""}</li>'
            for e in p["evidence"] if e["kind"] == k) + "</ul>"
    lim = p["limits"]
    limits = "".join(f'<h3>{t}</h3><ul>' + "".join(f"<li>{E(x)}</li>" for x in lim[k]) + "</ul>"
                     for k, t in (("not_measured", "Not measured"), ("nulls", "Measured, no effect found"), ("next", "Next")) if lim[k])
    tri = ""
    if p.get("try_it"):
        tri = (f'<h2 id="try">Try it</h2><pre><code>{E(p["try_it"]["command"])}</code></pre>' +
               (f'<p>{E(p["try_it"]["note"])}</p>' if p["try_it"]["note"] else ""))
    arch = f'<figure>{arch_svg(S["architecture"], p["id"])}</figure>' if S.get("architecture") else ""
    docs = (f'<p class="sc-docs">For the next engineer: {_link(p["docs"], "the engineering documentation")} gives the full '
            f'technical parameters, how to build and reproduce, what was verified and measured with its records, the known gaps '
            f'and the next steps. This page summarises; that document hands the work over.</p>') if p.get("docs") else ""
    table = ""
    if S.get("table"):
        T = S["table"]
        head = "".join(f"<th>{E(h)}</th>" for _, h in T["columns"])
        def cell(x, c):
            v = x[c]
            txt = E(cell_text(v))            # as recorded: 58.0 stays 58.0, like the other rows; yes/no, blank for none
            return _link(x[T["link"]], str(v)) if T["link"] and c == T["link_column"] else txt
        body = "".join("<tr>" + "".join(f'<td data-label="{E(h)}">{cell(x, c)}</td>' for c, h in T["columns"]) + "</tr>" for x in T["rows"])
        table = (f'<div class="tbl"><table class="sc-stack"><caption class="small muted">{E(T["caption"])}</caption>'
                 f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
    rtab = ""
    if S.get("results_table"):
        R = S["results_table"]
        rtab = (f'<div class="tbl"><table class="sc-rtable sc-stack"><caption class="small muted">{E(R["caption"])}</caption><thead><tr>'
                + "".join(f"<th>{E(h)}</th>" for h in R["head"]) + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join(f'<td data-label="{E(h)}">{E(c)}</td>' for h, c in zip(R["head"], row)) + "</tr>" for row in R["rows"])
                + "</tbody></table></div>")
    details = "".join(f'<details class="more"><summary>{E(d["title"])}</summary><p>{E(d["text"])}</p></details>'
                      for d in S.get("details", []))
    return f"""<div class="sc-page"><p class="eyebrow"><a href="../showcase.html">Showcase</a> &middot; {E(p["board"])} ({E(p["part"])}) &middot; Vivado {E(p["vivado"])}</p>
<h1>{E(p["title"])}</h1>
<p><strong>{E(BUILT_BY)}</strong></p>
<p class="lede sc-headline">{E(p["headline"])}</p>
{hero}
<h2 id="problem">The problem</h2>
{paras(S["problem"])}
<h2 id="how">How it works</h2>
{paras(S["how"])}
{arch}
<h2 id="results">Results</h2>
<ul class="sc-results">{"".join(f"<li>{E(t)}</li>" for t in S["results"])}</ul>
{rtab}
{table}
<h2 id="agent">What the coding agent did</h2>
<dl class="sc-agent">{agent_rows}</dl>
{details}
<details class="more" id="evidence"><summary>Evidence: run records, captures, operating conditions, versions and requirements</summary>{ev}</details>
<h2 id="limits">Limits</h2>
{limits}
{docs}
{tri}</div>"""
