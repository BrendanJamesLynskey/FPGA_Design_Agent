"""Brief 264: a rationale for every published requirement, from data, shown as a drawer beside the requirement.

    site/data/rationale/<example>.yaml    one file per example (a catalogue task, a traceability design or the worked example)

        example: <example id>
        requirements:
          - id: <requirement id>
            text: "<why the requirement exists>"          # or `parts:` (below), never both
            source: post_hoc | <repo-relative file that states the reason>
            written: "2026-12-01"                         # required when source is post_hoc
            parts:                                        # optional: a requirement that bundles conditions, split on the page only
              - {id: a, requirement: "<one condition>", text: "<why>"}

A rationale that cites a file is quoted from it; one marked post_hoc was written after the fact from the spec and the board or standard
facts, and the page says so, with the date. The exporter attaches each entry to its requirement (key "rationale") and fails if a published
requirement has no entry or an entry names a requirement that does not exist, so a new example cannot be published without its rationales.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIR = HERE / "data" / "rationale"
REPO = "https://github.com/BrendanJamesLynskey/FPGA_Design_Agent"
E = html.escape
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class RationaleError(ValueError):
    pass


def _check_entry(example: str, e: dict):
    where = f"rationale/{example}.yaml {e.get('id')}"
    if not isinstance(e.get("id"), str) or not e["id"]:
        raise RationaleError(f"{where}: no id")
    has_text, has_parts = "text" in e, "parts" in e
    if has_text == has_parts:
        raise RationaleError(f"{where}: give exactly one of text and parts")
    src = e.get("source")
    if not src:
        raise RationaleError(f"{where}: no source (a repo file, or post_hoc)")
    if src == "post_hoc":
        if not DATE.match(str(e.get("written", ""))):
            raise RationaleError(f"{where}: post_hoc needs written: YYYY-MM-DD")
    elif not (ROOT / src.split("#")[0]).is_file():
        raise RationaleError(f"{where}: source file {src} does not exist")
    texts = [e["text"]] if has_text else []
    if has_parts:
        if len(e["parts"]) < 2:
            raise RationaleError(f"{where}: parts needs at least two")
        ids = [p.get("id") for p in e["parts"]]
        if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
            raise RationaleError(f"{where}: part ids must be distinct")
        for p in e["parts"]:
            if not p.get("requirement") or not p.get("text"):
                raise RationaleError(f"{where}: each part needs requirement and text")
            texts.append(p["text"])
    for t in texts:
        if not isinstance(t, str) or len(t.strip()) < 20:
            raise RationaleError(f"{where}: rationale text too short")


def load(example: str) -> dict:
    p = DIR / f"{example}.yaml"
    if not p.is_file():
        raise RationaleError(f"no rationale file for {example}: write site/data/rationale/{example}.yaml")
    y = yaml.safe_load(p.read_text())
    if y.get("example") != example:
        raise RationaleError(f"{p.name}: example must be {example}")
    out = {}
    for e in y["requirements"]:
        _check_entry(example, e)
        if e["id"] in out:
            raise RationaleError(f"rationale/{example}.yaml: {e['id']} is listed twice")
        out[e["id"]] = {k: v for k, v in e.items() if k != "id"}
    return out


def attach(example: str, reqs: list) -> list:
    """Put each requirement's rationale on it (key "rationale"); fail on a missing entry or an entry for a requirement that does not exist."""
    R = load(example)
    ids = [str(r["id"]) for r in reqs]
    missing = [i for i in ids if i not in R]
    extra = sorted(set(R) - set(ids))
    if missing:
        raise RationaleError(f"{example}: published requirement(s) with no rationale entry: {missing}")
    if extra:
        raise RationaleError(f"{example}: rationale entry for requirement(s) that do not exist: {extra}")
    for r in reqs:
        r["rationale"] = R[str(r["id"])]
    return reqs


def _label(r: dict) -> str:
    if r["source"] == "post_hoc":
        return f'Rationale written after the fact, {E(str(r["written"]))}, from the spec and the board and standard facts; it is not a record of what was said at the time.'
    f = r["source"].split("#")[0]
    return f'Source: <a href="{REPO}/blob/main/{E(r["source"])}"><code>{E(f)}</code></a>'


def drawer(rid: str, r: dict, text: str | None = None) -> str:
    """A closed drawer whose summary names the requirement it opens."""
    body = text if text is not None else r["text"]
    return (f'<details class="why"><summary><span class="vh">Why requirement {E(rid)}: </span>Why this requirement</summary>'
            f'<p>{E(body)}</p><p class="muted small">{_label(r)}</p></details>')


def drawers(rid: str, rat: dict) -> str:
    """The drawer for a requirement; a requirement split into parts gets one drawer per part (see parts())."""
    return "" if "parts" in rat else drawer(rid, rat)


def parts(rid: str, rat: dict, fmt) -> str:
    """The parts of a split requirement as a list; fmt(part id, sentence, drawer html) renders one item."""
    if "parts" not in rat:
        return ""
    items = "".join(fmt(f"{rid}{p['id']}", p["requirement"], drawer(f"{rid}{p['id']}", rat, p["text"])) for p in rat["parts"])
    return f'<ol class="parts" type="a">{items}</ol>'
