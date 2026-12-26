"""Skills chosen by code from facts in approved files, not by the model and not from the request's wording (brief 393).

The knowledge bank holds a small table (``compiler/skill_table.yaml``): a fact, then the skills and sections a role is sent when that
fact holds. The facts come from the board file, the signed ``spec.yaml`` (clocks and declared port names) and the approved
``architecture.yaml``. Admission (``agent.core.skill_admission``) runs before this: only an admitted, unretired skill whose text has the
pinned digest, and whose declared needs the role has here, can be compiled. The result is appended to the role's user message as
reference data. ``load_skill`` and ``search_docs`` stay, as a logged exception: each use is a gap in the table.

Recorded per call in ``<run>/skill_compiler.jsonl``: the facts, the lines matched, each skill's version, status and digest and the digest
of the text actually sent, what was refused or left out, and each fact no line answers. No skill text goes into a record.

``--skill-compiler off`` turns off the choosing only: nothing is compiled, and roles load their skills with ``load_skill``. Admission (the
commit, the registry, every digest, the scan, the declared needs, the bank's scripts) stays on (brief 408). A knowledge bank with no
registry has nothing to admit against and loads as it did before, unless the pin requires one.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from agent.core import skill_admission as SA

#: declared port names (signed spec.yaml) that name a part of the board or a serial link
PORT_FACTS: tuple[tuple[str, str], ...] = (
    ("i2c", r"(?:^|_)(?:SCL|SDA)(?:_|$|\d)"),
    ("spi", r"(?:^|_)(?:SCLK|MOSI|MISO|SCK|SDO|SDI)(?:_|$|\d)"),
    ("flash", r"(?:^|_)(?:QSPI|FLASH)(?:_|$)|^QSPI"),
    ("temperature-sensor", r"^TMP_"),
    ("accelerometer", r"^ACL_"),
    ("seven-segment", r"^(?:C[A-G]|DP|AN|SEG|HEX\d?|LEDR?_?SEG)$"),
    ("vga", r"^VGA_"),
    ("audio", r"^(?:M_CLK|M_DATA|M_LRSEL|AUD_\w+)$"),
    ("ethernet", r"^ETH_"),
)
FIFO_PRIMITIVES = ("async_fifo", "xpm_fifo_async", "gray_pointer")
RECORD = "skill_compiler.jsonl"
USED = "skill_registry_used.json"


def family_of(part: str | None) -> str | None:
    for pat, fam in ((r"^xc7[as]", "artix7"), (r"^xc7z", "zynq7000"), (r"^(?:xck2|xczu)", "zynq_ultrascale_plus"), (r"^10m", "max10")):
        if re.match(pat, str(part or "").lower()):
            return fam
    return None


def _yaml(p: Path) -> dict:
    try:
        d = yaml.load(p.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))      # the same safe loader in C: a board file is large
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return d if isinstance(d, dict) else {}


def _items(x: Any) -> list[dict]:
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []


def facts(design: Path, part: str | None, stage_n: int) -> list[str]:
    """The facts of this call, each from an approved file. Before stage 1 the specification is not signed and only the board speaks; the
    architecture speaks once its approval record matches its files."""
    out = [f"stage:{stage_n}"]
    fam = family_of(part)
    if fam:
        out.append(f"family:{fam}")
    if stage_n < 1:
        return out
    spec = _yaml(design / "spec.yaml")
    ports = [str(p.get("name", "")) for p in _items(spec.get("ports"))]
    out += [fact for fact, rx in PORT_FACTS if any(re.search(rx, n, re.I) for n in ports)]
    clocks = len(_items(spec.get("clocks")))
    from flow import architecture as arch
    if arch.approval_status(design)[0]:
        a = _yaml(design / "architecture.yaml")
        crossings = _items(a.get("crossings"))
        clocks = max(clocks, len(_items(a.get("clock_domains"))))
        if any(x.get("from") != "async" for x in crossings):
            clocks = max(clocks, 2)
        if any(x.get("primitive") in FIFO_PRIMITIVES for x in crossings):
            out.append("crossing-fifo")
        for key, fact in (("clock_muxes", "clock-mux"), ("clock_gates", "clock-gate"), ("clock_relations", "clock-relations")):
            if _items(a.get(key)):
                out.append(fact)
        for res, fact in (("bram_tile", "memory"), ("dsp", "dsp")):
            r = arch._range((a.get("predicted_resources") or {}).get(res))
            if r and r[1] > 0:
                out.append(fact)
        if any(str(i.get("protocol", "")).startswith("axi4") for i in _items(a.get("interfaces"))):
            out.append("axi")
    if clocks > 1:
        out.append("multi-clock")
    return out


class Compiler:
    """One run's compiler: the guard, the table (read once, pinned by the registry) and what each role was last given."""

    def __init__(self, guard: SA.Guard, table: dict, run_dir: Path, commit: str, choose: bool = True):
        self.guard, self.table, self.run_dir, self.commit = guard, table, Path(run_dir), commit
        self.choose = choose                  # False (--skill-compiler off): admission only, nothing is compiled
        self.blocks: dict[str, str] = {}

    def record(self, row: dict) -> None:
        with (self.run_dir / RECORD).open("a") as f:
            f.write(json.dumps(row) + "\n")

    def compile(self, rows: list[dict], facts_: list[str], role: str, stage_n: int) -> tuple[str, dict]:
        """``(block, record)``: the text for this role and stage from ``rows`` (the bank's skills for the board and part, admission
        already applied), and what went into it."""
        fam = next((f.split(":", 1)[1] for f in facts_ if f.startswith("family:")), None)
        lines = self.table.get("lines") or []
        named = {ln.get("fact") for ln in lines}
        rec: dict[str, Any] = {"role": role, "stage": stage_n, "facts": facts_, "lines": [], "skills": [], "refused": [], "omitted": [],
                               "unmatched": [], "gaps": [f for f in facts_ if f not in named and not f.startswith(("family:", "stage:"))]}
        budget = int(self.table.get("budget_chars", 24000))
        parts, used, seen = [], 0, set()
        for ln in lines:
            if ln.get("fact") not in facts_ or role not in ln.get("roles", []) or stage_n not in ln.get("stages", []):
                continue
            if ln.get("families") and fam not in ln["families"]:
                continue
            rec["lines"].append(ln["id"])
            for sel in ln.get("skills", []):
                if sel.get("families") and fam not in sel["families"]:
                    continue                      # another chip's skill: not looked for, so not a gap
                hits = [r for r in rows if (r["name"] == sel["name"] if "name" in sel else
                        (r["axis"], r["section"]) == (sel["axis"], sel["section"]) and sel.get("match", "") in r["name"])]
                if not hits:
                    rec["unmatched"].append({"line": ln["id"], **{k: v for k, v in sel.items() if k not in ("headings", "families")}})
                for r in hits:
                    if r["path"] in seen:
                        continue
                    seen.add(r["path"])
                    over = self.guard.excess(r["path"], role, stage_n)
                    if over:
                        rec["refused"].append({"skill": r["path"], "reason": over})
                        continue
                    text = _sections(r["text"], sel.get("headings"))
                    block = f"--- skill {r['name']} ({r['path']}) ---\n{text.strip()}\n"
                    if used + len(block) > budget:
                        rec["omitted"].append(r["path"])
                        continue
                    used += len(block)
                    parts.append(block)
                    rec["skills"].append({"skill": r["path"], "version": r["version"], "status": r["status"], "digest": r["digest"],
                                          "sent_sha256": SA.sha(block.encode()), "chars": len(block), "line": ln["id"]})
        block = ""
        if parts:
            left = [next((r["name"] for r in rows if r["path"] == p), p) for p in rec["omitted"]]
            more = f"\n[left out for length; load_skill(name=...) if needed: {', '.join(left)}]\n" if left else ""
            block = "\n\n" + str(self.table.get("header", "")).strip() + "\n\n" + "\n".join(parts) + more
        rec["block_sha256"] = SA.sha(block.encode()) if block else None
        rec["chars"] = len(block)
        return block, rec


def _sections(text: str, headings: list[str] | None) -> str:
    """The skill's body; with ``headings``, only the text under those (a heading the skill lacks is left out)."""
    body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    if not headings:
        return body
    from agent.core.skill_index import excerpt
    got = [excerpt(body, h) for h in headings]
    return "\n\n".join(g for g in got if g)


def grants_of(rt, guard: SA.Guard) -> str:
    """The digest of everything this run may be granted: each skill's declared needs, and each role's tools at each stage."""
    from agent.graph import run as R
    tools = {f"{role}@{st.n}": sorted(R.effective_tools(role, st.n, rt.cfg.verif_level)) for st in R.MACHINE for role in ("clarify", "model", "tests", "rtl")}
    return SA.sha(json.dumps({"skills": guard.grants(), "roles": tools}, sort_keys=True).encode())


def start(rt) -> "Compiler | None":
    """At the start of a run, before any model call: the knowledge commit, the registry's digest and every admitted skill's digest.
    Raises ``SkillStop``. ``--skill-compiler off`` changes only ``choose``. ``None``: no bank, or a bank with no registry (today's
    loading, and the record says so)."""
    bank = getattr(rt.session, "bank", None)
    choose = getattr(rt.cfg, "skill_compiler", "off") == "on"
    used = rt.run_dir / USED
    if bank is None or not getattr(bank, "root", None):
        if used.is_file() and json.loads(used.read_text()).get("registry_sha256"):
            raise SA.SkillStop("this run cannot be resumed: it started with a skill registry and there is no knowledge bank now")
        return None
    from agent.core import prompts
    commit = SA.check_commit(bank.root, prompts.read_pin().get("kb_commit"))
    guard = SA.Guard.load(bank.root)
    info = {"commit": commit, "registry_sha256": guard.registry_sha if guard else None, "grants_sha256": grants_of(rt, guard) if guard else None}
    if used.is_file():                      # a resumed run: the same registry and the same grants, or no model is called
        was = json.loads(used.read_text())
        for key, what in (("registry_sha256", "the skill registry"), ("grants_sha256", "what the skills and roles are granted")):
            if was.get(key) != info[key]:
                raise SA.SkillStop(f"this run cannot be resumed: {what} changed since it started ({str(was.get(key))[:12]} then, "
                                   f"{str(info[key])[:12]} now)")
    else:
        used.write_text(json.dumps(info) + "\n")
    if guard is None:
        return None
    table = yaml.safe_load((Path(bank.root) / SA.TABLE).read_text()) if choose and (Path(bank.root) / SA.TABLE).is_file() else {}
    bank.guard = guard
    return Compiler(guard, table or {}, rt.run_dir, commit, choose)


def prepare(rt, role: str, stage_n: int, allowed: tuple[str, ...]) -> None:
    """Before one role call: verify the pinned content again, tell the guard what this role may use, compile its block."""
    c: Compiler | None = getattr(rt, "compiler", None)
    if c is None:
        return
    c.guard.verify()
    c.guard.role_tools[role] = frozenset(allowed)
    c.blocks.pop(role, None)
    if not c.choose:
        return
    s = rt.session
    kw = {"part": s.part} if getattr(s, "part", None) else {}
    no_board = None
    try:
        rows = s.bank.catalogue(s.board, s.family, **kw)      # the guard has dropped what is not admitted and verified the rest
    except SA.SkillStop:
        raise
    except Exception as e:                                    # a board the bank has no unit for: the chip's and the generic skills only
        no_board = f"no skills for board {s.board} ({type(e).__name__})"
        rows = s.bank.catalogue(None, s.family, **kw)
    block, rec = c.compile(rows, facts(rt.design, getattr(s, "part", None) or _board_part(s.board), stage_n), role, stage_n)
    rec["not_admitted"] = sorted({x["skill"] for x in c.guard.refused})
    if no_board:
        rec["gaps"].append(no_board)
    c.record(rec)
    c.blocks[role] = block


def _board_part(board: str | None) -> str | None:
    from agent.core import boards
    return _yaml(boards.cat.BOARDS / str(board) / "board.yaml").get("part")


def block(rt, role: str) -> str:
    """The compiled text of the role's current call, to go after its files; "" without a compiler."""
    c = getattr(rt, "compiler", None)
    return c.blocks.get(role, "") if c is not None else ""


def summary(rt) -> dict | None:
    """For ``summary.json``: what was chosen, and the gaps: facts with no line, and each time a role browsed for more."""
    c = getattr(rt, "compiler", None)
    if c is None:
        return None
    f = c.run_dir / RECORD
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.is_file() else []
    browse = []
    a = rt.design / "build" / "audit.jsonl"
    for line in (a.read_text().splitlines() if a.is_file() else []):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("tool") in ("load_skill", "search_docs", "skill_excerpt", "skill_index") and not r.get("refused"):
            browse.append({"role": r.get("role"), "stage": r.get("stage"), "tool": r["tool"], "asked": r.get("arguments"), "skills": r.get("skills")})
    return {**({} if c.choose else {"choice": "off"}), "registry_sha256": c.guard.registry_sha, "commit": c.commit, "calls": len(rows),
            "skills": sorted({(s["skill"], s["version"], s["status"], s["digest"]) for r in rows for s in r["skills"]}),
            "gaps": sorted({g for r in rows for g in r["gaps"]}), "browsed": browse, "refused": c.guard.refused}
