"""What a role is told (brief 411): what failed must be in the message of the role that mends it, and the run says so when it is not.

- :func:`choose` puts a role's failures into one message: whole ones up to a limit, a line for the rest, and the rest first at the next visit.
- :func:`part` notes the run's own part of a message as it is built; :func:`sent` compares it with the prompt that the role was given and records it
  in ``<run>/role_messages.jsonl``, without the private prompt text around it. A cut is a ``told_cut`` routing event.
- :func:`check` ends a visit: a failing line that no role of the visit was given is a ``not_told`` routing event. It changes nothing in the run.
- :data:`ROUTES` says, for every gate of ``agent/graph/stages.py``, who is told and how; a test fails for a gate without one."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Sequence

from agent.core import cut

RECORD = "role_messages.jsonl"
LEFT = "told_left.json"
_lock = threading.Lock()

IN_FAILS = "whole, in the failing lines of the message"
#: gate name -> (role that is told, how). Stages 1 and 3 to 9 have one writer, which is given every failing line; stage 2 routes each line.
ROUTES: dict[str, tuple[str, str]] = {
    "spec_signed": ("clarify", "gate message, the customer's statements still owed, and any failing line that neither holds"),
    "arch_note": ("rtl", IN_FAILS),
    "arch_yaml": ("rtl", IN_FAILS),
    "inventory": ("rtl", IN_FAILS),
    "arch_approved": ("rtl", "stage 1: " + IN_FAILS),
    "lint": ("rtl", "[lint]"),
    "model_contract": ("model", "[model contract]"),
    "simulate": ("the owner of the failure", "[simulate]"),
    "standards_rtl": ("rtl", "[design standards]"),
    "constants": ("rtl", "[derived constants]"),
    "verif_v3": ("tests", "[verification]"),
    "stage_rtl": ("rtl", "[gates]"),
    "customer_reqs": ("tests", "[customer requirements]"),
    "report_gates": ("rtl", "[report gates]"),
    "portable": ("rtl", "[portable]"),
    "constraints_post_synth": ("rtl", IN_FAILS),
    "stage_post_synth": ("rtl", IN_FAILS),
    "standards_post_synth": ("rtl", IN_FAILS),
    "stage_post_place": ("rtl", IN_FAILS),
    "stage_post_route": ("rtl", IN_FAILS),
    "timing": ("rtl", IN_FAILS),
    "power": ("rtl", IN_FAILS),
    "drc": ("rtl", IN_FAILS),
    "bitstream_base": ("rtl", IN_FAILS),
    "bitstream_ila": ("rtl", IN_FAILS),
    "bringup_ready": ("rtl", IN_FAILS),
    "bringup": ("rtl", IN_FAILS),
    "signoff": ("rtl", IN_FAILS),
}

#: lines that ask for no mend by a role: the reviewer's own words go in the note, an approval is a person's
_NOT_A_ROLES = re.compile(r"^(?:reviewer asked for changes$|hardware: awaiting approval)", re.I)
_RECHECK = re.compile(r"^snapshot verification: .*? fail: ", re.S)
_SIM = ("[simulate", "[model contract]", "[block ", "[interface contract]", "[reuse]")      # what stands for a simulation that failed or never started
#: brief 412: what stands for "the simulation did not run": those words, or the failure of the step that kept it from starting
_NOT_RUN = ("the simulation did not run", "[model contract]", "[block ", "[interface contract]", "[reuse]")
#: a gate line that names tests: only a message that names each of them holds it
_NAMES_TESTS = re.compile(r"^V\d (?:failing_tests|planned_tests_missing): \[\d+\] (.*?)(?: \(need [^()]*\))?$")
#: a gate line that says only that something failed -> what holds the finding itself
_STANDS_FOR: tuple[tuple[re.Pattern, tuple[str, ...]], ...] = (
    (re.compile(r"^lint not passing"), ("[lint]",)),
    (re.compile(r"^(?:simulate: did not run|V\d seeds_run: the simulation did not run)"), _NOT_RUN),
    (re.compile(r"^simulate(?: not passing|: (?!did not run))"), _SIM),
    (re.compile(r"^model contract: "), ("[model contract]",)),
    (re.compile(r"^V\d (?:constrained_random_test_ran|assertions_bound_zero_failures):"), _SIM),
    (re.compile(r"^V[23] "), ("[block ", "[interface contract]")),      # a block fails: the whole design was not simulated
    (re.compile(r"^customer requirement .* did not pass \("), _SIM),
    (re.compile(r"^rtl: did not run: lint does not pass"), ("[lint]",)),
    (re.compile(r"^bench cannot fail: "), ("[bench cannot fail]",)),
    (re.compile(r"^block test: "), ("[block ",)),
    (re.compile(r"^spec test: "), ("[spec test]",)),
    (re.compile(r"^fresh-stimulus regrade: "), ("[fresh-stimulus regrade]",)),
    (re.compile(r"^snapshot verification: the simulation"), ("snapshot verification",)),
)
_OWED = re.compile(r"^customer (?:requirement|convention) (CUST-\d+) (?:\([^)]*\) )?(?:has no spec requirement|is not in the spec|is declined without)")
_CREATES = re.compile(r"^omission: requirement (\S+) does not say what it creates")


def _flat(text: str) -> str:
    return " ".join(str(text).split())


def holds(message: str, line: str) -> bool:
    """The message holds the failing line: in its own words, or as the finding that the line stands for."""
    flat, line = _flat(message), _flat(_RECHECK.sub("", str(line)))
    if line in flat:
        return True
    if m := _OWED.match(line):
        return re.search(rf"\b{m[1]} \(", flat) is not None
    if m := _CREATES.match(line):
        return "do not say what they create" in flat and re.search(rf"\b{re.escape(m[1])}(?!\w)", flat) is not None
    if m := _NAMES_TESTS.match(line):
        names = [x.rsplit(":", 1)[-1].rsplit(".", 1)[-1] for x in m[1].split(", ")]
        return all(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", flat) for x in names)
    return any(p.match(line) and any(w in flat for w in ways) for p, ways in _STANDS_FOR)


def lines_for(state: dict, n: int) -> list[str]:
    """The failing lines of the last gate that stage ``n`` is to mend: those routed to it, or all when none names it."""
    from agent.graph.stages import MACHINE, route_lines
    fails = [str(f) for f in state.get("fails") or [] if not _NOT_A_ROLES.match(str(f))]
    at = state.get("fail_stage")
    if not fails or not isinstance(at, int) or not 0 <= at < len(MACHINE):
        return fails
    return [r["line"] for r in route_lines(MACHINE[at], fails) if r["target"] == n] or fails


def stage2_rest(fails: Sequence[str]) -> list[tuple[str, str, str, bool]]:
    """The stage-2 lines that no evidence of a tool names: ``(role, tag, line, only a consequence of a failing simulation)``."""
    out = []
    for f in map(str, fails):
        if f.startswith("portable PORT-"):
            out.append(("rtl", "portable", f, False))
        elif f.startswith("rtl: ") and not f.startswith("rtl: did not run: lint does not pass"):
            out.append(("rtl", "gates", f, False))
        elif f.startswith("customer requirement ") and not _OWED.match(f):
            out.append(("tests", "customer requirements", f, " did not pass (" in f))
        elif f.startswith("harness fault: "):
            out.append(("tests", "customer requirements", f, False))
    return out


# ---- one message ------------------------------------------------------------------------------------------------------------------------

def _read_left(rt: Any) -> dict[str, list[str]]:
    try:
        return json.loads((Path(rt.run_dir) / LEFT).read_text())
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def choose(rt: Any, role: str, items: Sequence[str], limit: int = cut.LIST_CHARS) -> tuple[list[str], list[str]]:
    """``(shown, left)``: the failures of one role, what the last message had no room for first. Each is whole unless it is a log by its size."""
    items = [cut.clip(x) for x in items]
    waiting = set(_read_left(rt).get(_key(rt, role)) or [])
    if waiting:
        items = sorted(items, key=lambda x: cut.name_of(x) not in waiting)
    return cut.choose(items, limit)


def _key(rt: Any, role: str) -> str:
    return f"{getattr(getattr(rt, 'session', None), 'stage', None)}:{role}"


# ---- the record -------------------------------------------------------------------------------------------------------------------------

def begin(rt: Any) -> None:
    rt.told_parts, rt.told_messages = [], []


def part(rt: Any, role: str, name: str, pieces: Sequence[str], left: Sequence[str] = (), shown: Sequence[str] | None = None) -> None:
    """The run's own part ``name`` of a message being built for ``role``: the texts that must be in it; ``left``: the findings it had no room for;
    ``shown``: the findings it holds, when the pieces are not they."""
    if getattr(rt, "told_parts", None) is None:
        begin(rt)
    pieces = [p for p in pieces if p]
    if pieces:
        with _lock:
            rt.told_parts.append({"role": role, "name": name, "pieces": pieces, "left": list(left), "shown": list(shown if shown is not None else pieces)})


def _public(text: str) -> str:
    """``text`` without the wording of the private prompts that some failure texts are formatted with."""
    from agent.core.prompts import load
    for name in ("graph/repair/stage2_owners_1", "graph/repair/stage2_owners_2", "graph/repair/stage2_owners_3", "graph/spectest/gate_3",
                 "graph/spectest/failing_checks_text_1"):
        try:
            fixed = re.split(r"\{[^{}]*\}", load(name))
        except Exception:                                    # noqa: BLE001 (no private prompts here: none is in the text)
            continue
        for words in fixed:
            if len(words.strip()) >= 12:
                text = text.replace(words.strip(), f"[prompt {name}]")
    return text


def sent(rt: Any, role: str, prompt: str, ended: str = "") -> None:
    """A role was given ``prompt``: record the run's parts that are in it, and what they left out. Never raises."""
    from agent.graph import judge
    from agent.graph.run import log_routing_event
    try:
        parts = [p for p in getattr(rt, "told_parts", None) or [] if p["role"] == role and all(x in prompt for x in p["pieces"])]
        if not parts:
            return
        with _lock:
            rt.told_messages.append(prompt)
            row = {"stage": getattr(rt.session, "stage", None), "visit": rt.visit, "role": role, **({"attempt": rt.attempt} if getattr(rt, "attempt", 0) else {}),
                   **({"ended": ended} if ended else {}), "parts": [{"name": p["name"], "text": _public("\n".join(p["pieces"]))} for p in parts]}
            with (Path(rt.run_dir) / RECORD).open("a") as f:
                f.write(json.dumps(row) + "\n")
            rest = [x for p in parts for x in p["left"]]
            left = _read_left(rt)
            had = {cut.name_of(x) for p in parts for x in p["shown"]}
            left[_key(rt, role)] = list(dict.fromkeys([*[x for x in left.get(_key(rt, role)) or [] if x not in had], *map(cut.name_of, rest)]))
            (Path(rt.run_dir) / LEFT).write_text(json.dumps({k: v for k, v in left.items() if v}, indent=1))
            for p in parts:                                  # one message once: a later call of the same visit builds its own parts
                rt.told_parts.remove(p)
        for p in parts:
            said = [x[:400] for x in cut.cuts("\n".join(p["pieces"]))]
            if said or p["left"]:
                log_routing_event(rt, "told_cut", role=role, what=p["name"], cuts=said[:12], findings_left=len(p["left"]))
        judge.delivered(rt, role, prompt)
    except Exception as e:                                   # noqa: BLE001 (a record must never stop the run)
        log_routing_event(rt, "told_error", error=f"{type(e).__name__}: {e}"[:300])


def turns(rt: Any) -> int:
    """The model turns the run has used; 0 when it keeps no meter."""
    return int((getattr(getattr(rt, "meter", None), "run", None) or {}).get("turns") or 0)


def check(rt: Any, state: dict, n: int) -> list[str]:
    """The failing lines of the last gate that no role of this visit was given. One ``not_told`` event for them. Never raises."""
    from agent.graph.run import log_routing_event
    try:
        said = "\n".join(getattr(rt, "told_messages", None) or [])
        missed = [f for f in lines_for(state, n) if not holds(said, f)]
        if missed:
            log_routing_event(rt, "not_told", count=len(missed), from_stage=state.get("fail_stage"), lines=[x[:300] for x in missed[:20]])
        return missed
    except Exception as e:                                   # noqa: BLE001 (a record must never stop the run)
        log_routing_event(rt, "told_error", error=f"{type(e).__name__}: {e}"[:300])
        return []


def summary(events: Sequence[dict]) -> dict:
    """For the run's summary: failing lines that no message held, messages that lost something to a limit, and faults of the count itself (with one, a
    ``not_told`` of 0 is not known to be complete: brief 412)."""
    return {"not_told": sum(int(e.get("count") or 0) for e in events if e.get("event") == "not_told"),
            "messages_cut": sum(1 for e in events if e.get("event") == "told_cut"),
            "told_errors": sum(1 for e in events if e.get("event") == "told_error")}
