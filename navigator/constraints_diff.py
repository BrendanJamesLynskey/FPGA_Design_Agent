"""What a change did to the constraints, command by command, beside what was asked (brief 481). A live run added delays and a false path nobody had asked for,
and the page showed them as lines of a diff like any other.

Code finds the difference: each constraint file is cut into its commands, so comments, order, line breaks and layout are no difference. Code then reads the
request's words for each command that differs: **asked for**, **not asked for**, or, where it cannot tell, **check this one**. It is a reading of words, not of
intent: it never stops or fails a run, and a person decides. No model."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from navigator import redact

FILES = ("*.xdc", "*.sdc")
MAX_ROWS = 60

#: command (or a set_property's property) -> (words that name it, words that come near it). A near word only means "check this one"
NAMES: dict[str, tuple[str, str]] = {
    "create_clock": (r"clock (period|frequency|speed|constraint)|\bperiod\b|create_clock|\b(change|set|make|run)\b[^.]*\bclock\b[^.]*\bto\b", r"\bclocks?\b|mhz"),
    "create_generated_clock": (r"generated clock|create_generated_clock", r"\bclocks?\b"),
    "set_clock_uncertainty": (r"uncertaint\w*", r"margin|jitter"),
    "set_clock_latency": (r"clock latency|set_clock_latency", r"latency"),
    "set_clock_groups": (r"clock[ _-]*groups?", r"asynchronous|exclusive"),
    "set_input_delay": (r"input[ _-]*delays?|i/?o delays?|set_input_delay", r"\bdelays?\b|\binputs?\b|\bi/?o\b"),
    "set_output_delay": (r"output[ _-]*delays?|i/?o delays?|set_output_delay", r"\bdelays?\b|\boutputs?\b|\bi/?o\b"),
    "set_false_path": (r"false[ _-]*paths?|set_false_path", r"exception|async|ignore|\bcut\b|untimed"),
    "set_max_delay": (r"max(imum)?[ _-]*delay", r"\bdelays?\b"),
    "set_min_delay": (r"min(imum)?[ _-]*delay", r"\bdelays?\b"),
    "set_multicycle_path": (r"multi[ -]?cycle", r"cycles?"),
    "set_case_analysis": (r"case analysis", r"constant|static"),
    "PACKAGE_PIN": (r"\bpins?\b|package_pin", r"\bmove\b|wire"),
    "IOSTANDARD": (r"i/?o ?standard|lvcmos|lvttl|lvds", r"voltage|\bpins?\b"),
    "DRIVE": (r"drive strength|\bdrive\b", r"current"),
    "SLEW": (r"\bslew", r"edges?"),
    "PULLUP": (r"pull[ -]?up", r"\bpull"), "PULLDOWN": (r"pull[ -]?down", r"\bpull"), "PULLTYPE": (r"pull[ -]?(up|down|type)", r"\bpull"),
}
NEGATED = r"\b(no|not|never|without|keep|leave)\b|n't\b"
ADDS, DROPS = r"\b(add|put|insert|create|constrain)\w*", r"\b(remove|delete|drop|take out|get rid)\w*"
ASKS = r"\b(add|put|insert|create|constrain|set|change|make|move|raise|lower|increase|reduce|tighten|relax|use|apply|give|cut)\w*"   # a mention alone is no request
NOT_PLAIN = ("if", "for", "foreach", "while", "proc", "source", "read_xdc", "eval", "expr")          # not one constraint that code can read


def _split(text: str) -> list[tuple[str, str]]:
    """(command, the comment that belongs to it): the comment lines above it in the same paragraph, and one after it on its line."""
    out: list[tuple[str, str]] = []
    above: list[str] = []
    buf, depth, quote, i = "", 0, False, 0
    text = text.replace("\\\r\n", " ").replace("\\\n", " ") + "\n"
    blank, ended = True, None                       # blank: nothing on this line yet; ended: the command that ended on this line
    while i < len(text):
        c = text[i]
        if c == "#" and not buf.strip() and not depth:
            j = text.index("\n", i)
            note = text[i:j].lstrip("#").strip()
            if ended is not None and note:
                out[ended] = (out[ended][0], (out[ended][1] + " " + note).strip())
            elif note:
                above.append(note)
            i, blank = j, False
            continue
        if c == "\\" and i + 1 < len(text):
            buf, i, blank = buf + text[i:i + 2], i + 2, False
            continue
        if c == '"' and (quote or not depth):
            quote = not quote
        elif not quote and c in "{[":
            depth += 1
        elif not quote and c in "}]":
            depth = max(depth - 1, 0)
        if c in "\n;" and not depth and not quote:
            if buf.strip():
                ended = len(out)
                out.append((buf.strip(), " ".join(above)))
            buf = ""
            if c == "\n":
                if blank:
                    above = []
                blank, ended = True, None
        else:
            buf += c
            blank = blank and c.isspace()
        i += 1
    if buf.strip():
        out.append((buf.strip(), " ".join(above)))
    return out


def _tidy(cmd: str) -> str:
    """One spelling for one command: spaces, braces round a single word, the order of a list of ports and trailing zeros make no difference."""
    s = re.sub(r"\s+", " ", cmd).strip()
    s = re.sub(r"([\[{]) ", r"\1", re.sub(r" ([\]}])", r"\1", s))
    s = re.sub(r"(?<!\S)\{([^\s{}]+)\}", r"\1", s)
    s = re.sub(r"(\[get_\w+ (?:-\w+ )*)\{([^{}]*)\}",
               lambda m: m.group(0) if "-filter" in m.group(1) else m.group(1) + "{" + " ".join(sorted(m.group(2).split())) + "}", s)
    s = re.sub(r"(\[get_\w+ (?:-\w+ )*)([^\s{}\[\]]+\[[^\]]*\])\]", r"\1{\2}]", s)          # a single indexed port keeps its braces: that is how it is written
    return re.sub(r"(?<![\w.])(\d+)\.(\d*?)0+(?![\w.])", lambda m: m.group(1) + ("." + m.group(2) if m.group(2) else ""), s)


def commands(text: str, env: dict[str, str] | None = None) -> list[dict[str, str]]:
    """The constraint commands of one file: {command, comment}. A plain variable is put where it is used (``env`` carries them from file to file, as the tool's
    one session does); ``set_property -dict`` is one command per property; inside ``current_instance`` the instance is part of the command."""
    env = {} if env is None else env
    out: list[dict[str, str]] = []
    inside = ""
    for raw, comment in _split(text):
        cmd = re.sub(r"\$\{?(\w+)\}?", lambda m: env.get(m.group(1), m.group(0)), raw)
        var = re.match(r"set\s+(\w+)\s+(.+)$", cmd, re.S)
        if var:
            env[var.group(1)] = var.group(2).strip()
            if not re.search(r"\[\s*(?!get_|all_|current_|list\b|expr\b)[A-Za-z_]", var.group(2)):
                continue                                   # a value; ``set x [create_clock ...]`` is a command and is listed
        scope = re.match(r"current_instance\b\s*(.*)$", cmd, re.S)
        if scope:
            inside = scope.group(1).strip()
            continue
        d = re.match(r"set_property\s+-dict\s+\{(.*?)\}\s+(.+)$", cmd, re.S)
        if d:
            w = d.group(1).split()
            found = [f"set_property {k} {v} {d.group(2)}" for k, v in zip(w[::2], w[1::2])]
        else:
            found = [cmd]
        out += [{"command": (f"current_instance {inside}: " if inside else "") + _tidy(c), "comment": comment} for c in found]
    return out


def _name(cmd: str) -> str:
    w = cmd.split()
    return w[1].upper() if w[0] == "set_property" and len(w) > 1 else w[0]


def _objects(cmd: str, kind: str) -> list[str]:
    out = []
    for m in re.finditer(r"\[get_" + kind + r" (?:-\w+ )*(\{[^{}]*\}|[^\s\[\]{}]+(?:\[[^\]]*\])?)\]", cmd):
        out += m.group(1).strip("{}").split()
    return out


def _same_thing(cmd: str) -> str:
    """What a command is about: two commands with the same answer are one command whose value changed."""
    w = cmd.split()
    targets = " ".join(re.findall(r"\[(?:get_\w+|current_design)[^{}\]]*(?:\{[^{}]*\})?\]", cmd))
    flags = " ".join(sorted(x for x in w[1:] if re.fullmatch(r"-(setup|hold|max|min|from|to|through|rise|fall|clock_fall|add_delay)", x)))
    return f"{w[0]} {_name(cmd) if w[0] == 'set_property' else flags} {targets}"


def _sentences(request: str) -> list[str]:
    return [p for p in re.split(r"[.;!?](?=\s|$)", request) if p.strip()]


def _said(pattern: str, request: str, verb: str | None = None) -> str | None:
    """"yes" a sentence names it (and, with ``verb``, asks for it), "no" the words are there but with a "not" or with no asking, None they are not there."""
    hits = [p for p in _sentences(request) if re.search(pattern, p, re.I)]
    if not hits:
        return None
    return "yes" if any(not re.search(NEGATED, p, re.I) and (verb is None or re.search(verb, p, re.I)) for p in hits) else "no"


def _figures_named(cmd: str, request: str) -> bool:
    """Every value of the command is in the request (a clock period may be asked as a frequency)."""
    words = cmd.split()
    if words[0] == "set_property":
        return len(words) > 2 and bool(re.search(rf"(?<![\w.]){re.escape(words[2])}(?![\w]|\.\w)", request, re.I))
    bare = re.sub(r"\[[^\[\]]*(\{[^{}]*\}|\[[^\]]*\])?[^\[\]]*\]", " ", re.sub(r"-waveform \{[^{}]*\}|-name \S+", " ", cmd))
    asked = [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\d)", request)]
    for v in (float(x) for x in re.findall(r"(?<![\w.\[])-?\d+(?:\.\d+)?(?![\w.\]])", bare)):
        if v and v not in asked and not (cmd.startswith("create_") and any(a and abs(1000 / a - v) < 0.01 for a in asked)):
            return False
    # -setup asked as hold, -max asked as min, and so on
    return not any(f"-{a}" in words and re.search(rf"\b{b}", request, re.I) and not re.search(rf"\b{a}", request, re.I)
                   for a, b in (("setup", "hold"), ("hold", "setup"), ("max", "min"), ("min", "max"))) and not (
        "-hold" in words and not re.search(r"\bhold", request, re.I))


def _word_in(name: str, request: str) -> bool:
    m = re.fullmatch(r"(.*?)(?:\[(\d+|\*)\])?", name)
    base, index = m.group(1), m.group(2)
    if not re.search(r"[A-Za-z]", base) or "*" in base:
        return False
    tail = rf" ?\[?{index}\]?(?!\d)" if index and index != "*" else r"s?(?![A-Za-z0-9_])"
    return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(base)}{tail}", request, re.I))


def _objects_named(op: str, cmd: str, request: str) -> bool:
    """Every object the command acts on is one the request names. Anything code cannot match this way (pins, cells, nets, all_*, -through) is False."""
    if re.search(r"-(?:rise_|fall_)?through\b|\[all_|current_instance", cmd):
        return False
    name = cmd.split()[0]
    rest = re.sub(r"-clock \[get_clocks [^\]]*\]|-clock \S+", " ", cmd) if name in ("set_input_delay", "set_output_delay") else cmd
    getters = set(re.findall(r"\[(get_\w+|current_design)", rest))
    ports, clocks = _objects(rest, "ports"), _objects(rest, "clocks")
    if name == "set_clock_uncertainty":                   # one clock's margin, named or not ("on the 100 MHz clock")
        return getters == {"get_clocks"} and len(clocks) == 1 and "*" not in clocks[0] and not re.search(r" -(from|to) ", cmd)
    if name == "set_clock_groups":
        return getters == {"get_clocks"} and bool(clocks) and all(_word_in(c, request) for c in clocks)
    if name == "set_property" and getters == {"current_design"}:
        return True
    if getters != {"get_ports"} or not ports:
        return False
    if name == "create_clock" and op == "changed":        # the clock that was there, on the port it was on
        return True
    return all(_word_in(p, request) for p in ports)


def _verdict(op: str, cmd: str, request: str, names_something: bool) -> str:
    name = _name(cmd)
    if name.startswith("current_instance") or name in NOT_PLAIN or name == "set" or "$" in cmd:
        return "check"
    named, near = NAMES.get(name, (rf"\b{re.escape(name.lower()).replace('_', '[ _]')}\b", r"(?!x)x"))
    said = _said(named, request, DROPS if op == "removed" else ASKS)
    if said == "yes":
        return "asked" if (op == "removed" or _figures_named(cmd, request)) and _objects_named(op, cmd, request) else "check"
    # not named: only when the request does name some command can code say that it did not ask for this one
    return "check" if said == "no" or _said(near, request) or not names_something else "unasked"


def _all(files: dict[str, str]) -> list[dict[str, str]]:
    env: dict[str, str] = {}
    rows = [{**c, "file": f} for f in sorted(files) for c in commands(files[f], env)]
    last = {_same_thing(c["command"]): i for i, c in enumerate(rows)}          # a property set twice on one object: the last one holds
    return [c for i, c in enumerate(rows) if " set_property " not in f" {c['command']} " or last[_same_thing(c["command"])] == i]


def compare(old: dict[str, str], new: dict[str, str], request: str, closing: str = "") -> list[dict[str, Any]]:
    """``old`` and ``new``: constraint file name -> text. Each command that was added, removed or changed, with the verdict and the agent's own reason."""
    a, b = _all(old), _all(new)
    gone, came = Counter(c["command"] for c in a) - Counter(c["command"] for c in b), Counter(c["command"] for c in b) - Counter(c["command"] for c in a)

    def take(rows: list[dict[str, str]], left: Counter) -> list[dict[str, str]]:
        out = []
        for c in rows:
            if left[c["command"]] > 0:
                left[c["command"]] -= 1
                out.append(c)
        return out

    removed, added = take(a, gone), take(b, came)
    found = []
    for c in added:
        before = next((r for r in removed if _same_thing(r["command"]) == _same_thing(c["command"])), None)
        if before is not None:
            removed.remove(before)
        found.append({"op": "changed" if before else "added", "was": before["command"] if before else None, **c})
    found = [{"op": "removed", "was": None, **c} for c in removed] + found
    names_something = any(_said(n, request) == "yes" for n, _ in NAMES.values())
    out = []
    many = Counter(_name(r["command"]) for r in found)
    for r in found[:MAX_ROWS]:
        v = _verdict(r["op"], r["command"], request, names_something)
        if v == "asked" and many[_name(r["command"])] > 1:          # two of a kind: which figure or object goes with which is not code's to say
            v = "check"
        words = {"asked": "asked for", "unasked": f"{r['op']}, not asked for", "check": "check this one"}[v]
        out.append({"op": r["op"], "file": r["file"], "command": redact.text(r["command"])[:300], "was": redact.text(r["was"])[:300] if r["was"] else None,
                    "verdict": words, "reasons": [] if v == "asked" else reasons(r, closing)})
    if len(found) > MAX_ROWS:
        out.append({"op": "more", "file": "", "command": f"({len(found) - MAX_ROWS} more commands differ: see the file)", "was": None, "verdict": "check this one", "reasons": []})
    return out


def reasons(row: dict[str, Any], closing: str) -> list[str]:
    """The agent's own words about a command: its comment in the file, and the parts of its closing message that name the command."""
    out = [f"In the file: {redact.text(row['comment'])[:400]}"] if row["comment"] and row["op"] != "removed" else []
    name, cmd = _name(row["command"]), row["command"]
    pat = rf"\b{re.escape(name)}\b|" + NAMES.get(name, (r"(?!x)x", ""))[0]
    said = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\s*[-*] )", closing) if re.search(pat, p, re.I)]
    stems = {re.sub(r"\[.*", "", p) for p in _objects(cmd, "ports")}
    said = [p for p in said if any(re.search(rf"(?<![A-Za-z]){re.escape(s)}s?(?![A-Za-z])", p, re.I) for s in stems if s)] or said
    return out + [f"In its closing message: {redact.text(re.sub(r'[*`]+', '', re.sub(r'^[-*] ', '', p)))[:500]}" for p in said[:2]]


def closing_message(run_dir: Path) -> str:
    """What the agent said at the end of its visits to the constraints stage (Claude Code runs keep it; others give none)."""
    out = []
    for f in sorted(Path(run_dir).glob("claude_code/*_constraints.jsonl"))[-4:]:
        try:
            lines = f.read_text().splitlines() if f.stat().st_size < 20_000_000 and not f.is_symlink() else []
            last = next((d for d in (json.loads(x) for x in reversed(lines) if '"result"' in x) if d.get("type") == "result"), {})
        except (OSError, ValueError, AttributeError):
            continue
        out.append(str(last.get("result") or ""))
    return "\n\n".join(out)
