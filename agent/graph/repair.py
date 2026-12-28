"""Repair, don't regenerate: route a stage-2 failure to the role that owns it (brief 05c2, fix 1).

Principle (stage-machine design): a failure is evidence about one artefact. Re-running every writer from scratch
re-breaks parts that passed (Opus run 2), and hands the model no signal about what to change. So the graph:

1. traces each failing gate or tool result to the role that wrote the failing artefact, from the evidence only
   (never from the model): the contract check and a traceback in ``model.py`` -> ``model``; a plan or traceability
   failure, or a traceback in the bench -> ``tests``; lint, an HDL compile error, or a behavioural mismatch
   between the RTL and the model -> ``rtl``;
2. runs only those roles, each handed the failures that are its own and its previous output to edit;
3. freezes every other artefact (it is not rewritten by anyone this visit);
4. escalates when a repair did not change the failure: the same signature twice adds the Verifier to a
   behavioural mismatch (the bench may be wrong), three times adds the Modeller.

A failed run-time assertion (brief 359) is a behavioural mismatch, not a compile error, although Verilator heads it ``%Error``: the RTL is the first
suspect, and from the second equal failure the Verifier is asked too, told which file and assertion failed when the file is one of its own.

The Modeller's blindness to the RTL holds: the Modeller is shown its own contract or traceback text, or - on the third
repeat - only the NAME of the test that disagrees, never RTL, RTL output or the other artefacts.

Pure functions over tool results: CI tests them with recorded evidence.
"""

from __future__ import annotations

from agent.graph import history as hist_mod
from agent.core import cut
from agent.core.prompts import load as _p
from agent.graph import visit_cost

import re
from typing import Any

ROLE_ORDER = ("model", "tests", "firmware", "rtl")      # firmware: brief 337B2, only on a design with a supplied soft processor
#: V2 checks that fail only because a simulation test failed (brief 82P6, P1): while the simulation fails they are covered by
#: that failure, so they do not make the Verifier an owner and do not silence the repeat hint
SIM_CONSEQUENCES = ("failing_tests", "planned_tests_missing", "constrained_random_test_ran", "assertions_bound_zero_failures")
_FRAME = re.compile(r'File "([^"]+\.py)", line \d+|^(\S+\.py):\d+:', re.M)
_HDL_ERR = re.compile(r"\.s?vh?:\d+(:\d+)?:\s*(error|syntax error)|%Error|I give up|Unable to bind|Unknown module type", re.I)
#: brief 359: a run-time assertion, which Verilator also heads ``%Error`` (``%Fatal`` for ``$fatal``), the ``Verilog $stop`` line that follows it with the
#: file's full path, and Icarus's ``$fatal`` (the only one of the three that fails an Icarus run)
_RUN_ASSERT = re.compile(r"^.*%(?:Error|Fatal): ([^\s:]+):(\d+): Assertion failed in ([^\s:]+).*$", re.M)
_RUN_STOP = re.compile(r"^.*%Error: (\S+?):(\d+): Verilog \$stop.*$", re.M)
_ICARUS_FATAL = re.compile(r"\bFATAL: (\S+?):(\d+):")
#: a file under the design's ``tests/`` or ``verif/`` (not an ``rtl/`` directory that merely sits below a folder of that name)
_BENCH_FILE = re.compile(r"(?:.*/)?((?:tests|verif)(?:/(?!rtl/)[^/]+)+)$")
_EXC = re.compile(r"\b([A-Za-z_]*(?:Error|Exception|Exit|Interrupt))\b")


def verif_failures(v: dict[str, Any] | None, need: str = "V3") -> list[str]:
    """The failed checks of the first failed verification stage, with their values (untraced spec ids included).
    Empty when the stage ``need`` is reached."""
    if not v or not v.get("stages"):
        return ["verification gates produced no result (verif_gates did not run)"]
    if v.get("reached") is not None and v["reached"] >= need:
        return []
    st = v.get("first_failed")
    if st is None:
        return []
    out = []
    for name, c in ((v["stages"].get(st) or {}).get("checks") or {}).items():
        if c.get("pass"):
            continue
        val = c.get("value")
        if isinstance(val, str) and val.startswith("not evaluated"):
            continue          # a consequence of another failed check (05h): the line that names the cause is enough
        if isinstance(val, list):
            val = cut.value(val)
        if c.get("why"):          # 05j: the reason in plain words (the hidden precondition when the value looks fine)
            out.append(f"{st} {name}: {c['why']} [value {cut.clip(str(val), cut.VALUE_CHARS)}, need {c.get('threshold')}]")
            continue
        out.append(f"{st} {name}: {str(val) if isinstance(c.get('value'), list) else cut.clip(str(val), cut.VALUE_CHARS)} (need {c.get('threshold')})")
    return out or [f"verification stopped at {st}"]


def _failure_text(ff: dict[str, Any], output: str) -> str:
    return "\n".join([str(ff.get("where") or ""), *ff.get("message", []), *ff.get("cause", []), *ff.get("log_errors", []),
                      *ff.get("frames", [])]) or output          # outermost frame first, the innermost last


def _without_run_time_assertions(text: str, whole: str) -> str:
    """``text`` without the lines a failed run-time assertion prints, so that what is left can be searched for a compile error. The assertions are
    looked up in ``whole`` (everything known of the run): ``text`` may be a cut log that starts between an assertion and its ``$stop`` line."""
    at = {(m[1].rsplit("/", 1)[-1], m[2]) for m in _RUN_ASSERT.finditer(whole)}
    text = _RUN_ASSERT.sub("", text)
    return _RUN_STOP.sub(lambda m: "" if (m[1].rsplit("/", 1)[-1], m[2]) in at else m[0], text)


def bench_assertion_note(ff: dict[str, Any] | None, output: str = "") -> str:
    """Brief 359: one line naming each failed assertion whose file is under ``tests/`` or ``verif/`` (the check itself may be wrong); "" when none is."""
    text = _failure_text(ff or {}, output) + "\n" + output
    paths = {(m[1].rsplit("/", 1)[-1], m[2]): m[1] for m in _RUN_STOP.finditer(text)}      # the assertion line gives only the file's name
    found = [(paths.get((m[1], m[2]), m[1]), m[2], m[3]) for m in _RUN_ASSERT.finditer(text)]
    found += [(m[1], m[2], "") for m in _ICARUS_FATAL.finditer(text)]
    named: dict[tuple[str, str], str] = {}
    for path, line, scope in found:
        m = _BENCH_FILE.match(path)
        if m:
            named.setdefault((m[1], line), f"failed assertion in {m[1]} line {line}" + (f" ({scope})" if scope else ""))
    return "[in the verification files] " + "; ".join(list(named.values())[:3]) + "\n" if named else ""


def classify_sim(ff: dict[str, Any] | None, output: str = "") -> tuple[str, str]:
    """(role, kind) for a failed simulate. kind is ``code`` (an exception or compile error: the owner is certain) or
    ``mismatch`` (an assertion between the RTL and the model, or a failed run-time assertion: the RTL is the first suspect)."""
    ff = ff or {}
    text = _failure_text(ff, output)
    whole = text + "\n" + output
    run_time = bool(_RUN_ASSERT.search(whole))       # brief 359: not a compile error
    seen = [_without_run_time_assertions(x, whole) if run_time else x for x in (text, output[-6000:])]
    if any(_HDL_ERR.search(x) for x in seen):
        return "rtl", "code"
    if run_time:
        return "rtl", "mismatch"
    paths = [a or b for a, b in _FRAME.findall(text + "\n" + (output[-6000:] if not ff.get("frames") else ""))]
    own = [p for p in paths if "site-packages" not in p and "/cocotb" not in p and not p.endswith("cocotb_run.py")
           and not p.endswith("/runner.py")]
    cause_excs = [m.group(1) for x in ff.get("cause", []) for m in [re.match(r"^(\w*(?:Error|Exception|Exit))\b", x)] if m]
    msg_excs = [m.group(1) for x in ff.get("message", []) for m in [re.match(r"^(\w*(?:Error|Exception|Exit))\b", x)] if m]
    exc = cause_excs[-1] if cause_excs else (msg_excs[-1] if msg_excs else "")      # the simulator's own, if captured
    assertion = exc == "AssertionError" or (not exc and "assert" in text.lower())
    if own and not assertion:
        last = own[-1]
        if last.endswith("model.py"):
            return "model", "code"
        if "/tests/" in last or "/verif/" in last or last.startswith(("tests/", "verif/")):
            return "tests", "code"
    return "rtl", "mismatch"


def sim_owner(sim: dict[str, Any]) -> tuple[str, str]:
    """(role, kind) of a failed simulate gate: ``classify_sim``, except that a cross-check no seed of which finished in its time budget (brief 355) is the bench's
    length: the tests role's, never the RTL role's, which can do nothing about it."""
    if sim.get("kind") == "time_limit":
        return "tests", "time_limit"
    if sim.get("kind") == "bench_build":           # brief 395: the bench passes a parameter the top does not have
        return "tests", "code"
    if sim.get("top_lacks"):                       # brief 463: a parameter that the request or the architecture names
        return "rtl", "code"
    if visit_cost.on("FDA_SIM_REASONS") and visit_cost.too_slow(sim):
        return "tests", "time_limit"               # brief 395: cut with nothing failed: the bench's length
    if sim.get("kind") == "firmware":              # brief 337B2: the program for the supplied processor does not compile or is refused
        return "firmware", "code"
    role, kind = classify_sim(sim.get("first_failure"), str(sim.get("text") or ""))
    if kind == "mismatch" and sim.get("fault_owner"):      # brief 337B2: the maintainers' known-good program on the same RTL says which side
        return str(sim["fault_owner"]), kind
    return classify_sim(sim.get("first_failure"), str(sim.get("text") or ""))


def constants_holder_texts(c: dict | None) -> dict[str, str]:
    """Brief 82P6: a ``CONST-ID-01`` that persisted into a later visit (the gate marks the table ``persisted``) goes to the owner
    of every artefact that carries the wrong value, not only to the RTL role that rewrote its binding. Returns role -> text for
    the Modeller and the Verifier (the RTL role has the finding already; spec.yaml is routed to the clarify stage by
    ``stages.classify``). Each text names only that role's own file and the value derived from the spec's quoted string, so the
    Modeller still never sees the RTL."""
    out: dict[str, str] = {}
    if not (c or {}).get("persisted"):
        return out
    for f in (c or {}).get("findings") or []:
        if f.get("code") != "CONST-ID-01" or not f.get("blocking"):
            continue
        for h in f.get("holders") or []:
            if h.get("role") in ("model", "tests") and h["role"] not in out:
                out[h["role"]] = (
                    f"[derived constants] the shell design ID is derived from the spec's quoted string {f.get('string')!r} (four ASCII "
                    f"characters, most significant first): 0x{f['expected']:08X}. {h['file']} line {h['line']} gives the design ID as "
                    f"0x{f['bound']:08X} ({h['text']!r}). That is a different constant (the endpoint's own identification word, if "
                    f"the spec has one, is separate). Set your design ID to 0x{f['expected']:08X} ({f['expected']}).")
    return out


def report_advisory_text(r: dict | None) -> str:
    """The advisories of the report checks, one line each, for a repair visit's feedback (they never block)."""
    adv = (r or {}).get("advisories") or []
    if not adv:
        return ""
    return "\n[advisories, not blocking] " + cut.listed([f"{a['code']} {a.get('where', '')}: {a.get('message', '')}" for a in adv], cut.LOG_CHARS, "; ")


def failing_test_names(verif: dict) -> str:
    """Brief 412: every failing test of the verification gate, and every planned one that did not run, by name: the log of a simulation shows the first ones."""
    checks = (((verif or {}).get("stages") or {}).get("V2") or {}).get("checks") or {}
    said = []
    for name, head in (("failing_tests", "failing tests"), ("planned_tests_missing", "planned tests that did not run")):
        c, seeds = checks.get(name) or {}, {}
        for x in (c.get("value") if c.get("pass") is False and isinstance(c.get("value"), list) else None) or []:
            seed, _, test = str(x).partition(":")
            seeds.setdefault(test, []).append(seed)
        if seeds:
            said.append(f"{head} ({len(seeds)}): " + ", ".join(f"{t} ({' '.join(s)})" for t, s in seeds.items()) + "\n")
    return "".join(said)


#: what the maintainers' known-good program (flow/softcpu/selftest) does not check, so its pass says nothing about it
SELF_TEST_BLIND = "the processor's input pins, its second output port, the timer and the interrupts"


def self_test_note(verdict: str, role: str, why: str = "") -> str:
    """Brief 463: why this failure is given to ``role`` (the program's writer or the RTL's) on a design with a supplied processor."""
    if verdict == "did not run":
        return ("The known-good program did not run on this RTL, so nothing says whether the program or the RTL is at fault: both writers are asked. "
                "Change your own files only if the failure is theirs.\n")
    said = "passes" if verdict == "passed" else "fails"
    first = "firmware" if verdict == "passed" else "rtl"
    if role == first:                                             # said here: the log, whose head says it, is cut to its last lines
        return ("A known-good program passes on this RTL, so look at the program (fw/) first.\n" if verdict == "passed" else
                f"A known-good program fails on this RTL{' (' + why + ')' if why else ''}, so look at how the top wires the processor first.\n")
    who = {"firmware": "the program", "rtl": "the RTL"}
    return (f"A known-good program {said} on this RTL, which points at {who[first]}, but the same failure came back after a repair there. That program does not "
            f"check {SELF_TEST_BLIND}, and it does not judge what the bench expects, so {who[role]} is asked too. Change your own files only if the failure is theirs.\n")


def stage2_owners(ev: dict[str, Any], repeat: int = 0, events: list[dict[str, Any]] | None = None) -> tuple[dict[str, list[str]], str]:
    """Which roles must act on a failed stage-2 visit, with the failure text each one is given, and a signature of
    the failure (equal signatures on consecutive visits mean the last repair did not change it).

    One finding is one reason, whole (brief 411): the limit on the message is applied to whole reasons where the message is written (agent/graph/told.py).
    ``ev["other_fails"]`` holds the gate's lines that no evidence below names (:func:`agent.graph.told.stage2_rest`).

    ``repeat`` is how many consecutive earlier visits had this same signature. ``events`` (82P6), when given, receives one dict per
    routing decision of the P1 and constants-routing paths, for the run record."""
    owners: dict[str, list[str]] = {}
    sig: list[str] = []

    def add(role: str, text: str, tag: str) -> None:
        owners.setdefault(role, []).append(text)
        sig.append(f"{role}:{tag}")

    def add_each(role: str, head: str, findings: list[str], tag: str, after: str = "") -> None:
        owners.setdefault(role, []).extend([f"{head} {f}" for f in findings])
        owners[role][-1] += after
        sig.append(f"{role}:{tag}")

    lint = ev.get("lint") or {}
    if not lint.get("ok"):
        add("rtl", "[lint] " + str(lint.get("log") or cut.log(str(lint.get("text") or "lint not passing"))), "lint")
    std = ev.get("standards_fails") or []
    if std:
        add_each("rtl", "[design standards]", std, "standards")
    from agent.graph.stages import constants_stage
    k_ok, k_why = constants_stage(ev.get("constants"))
    if not k_ok:
        add_each("rtl", "[derived constants]", k_why, "constants")
        for role, text in constants_holder_texts(ev.get("constants")).items():     # 82P6: a persisting CONST-ID-01
            add(role, text, "constants")
            if events is not None:
                events.append({"event": "const_id_routed_to_holder", "role": role})
    from agent.graph.stages import report_gates_stage
    g_ok, g_why = report_gates_stage(ev.get("report_gates"))
    if not g_ok:                                       # brief 209a: the synthesis report says the design cannot close
        add_each("rtl", "[report gates]", g_why, "report_gates", report_advisory_text(ev.get("report_gates")))
    om = (ev.get("omission") or {}).get("problems")          # brief 396: a port or signal the request names is not in the elaborated design
    if om:
        add_each("rtl", "[omission]", om, "omission")
    if ev.get("vacuous_bench"):                               # brief 396: a bench that cannot fail is the Verifier's
        add("tests", "[bench cannot fail] No test of " + ", ".join(ev["vacuous_bench"]) + " can fail, whatever the design does: every test "
            "needs a check that fails when the behaviour it names is wrong.", "vacuous_bench")
    c = ev.get("contract") or {}
    if not c.get("ok"):
        add("model", "[model contract] " + cut.log(str(c.get("error") or "not checked")), "contract")
    sim = ev.get("simulate") or {}
    mismatch_test, sim_text = None, ""
    if c.get("ok") and not sim.get("ok"):
        ff = sim.get("first_failure")
        role, kind = sim_owner(sim)
        head = (f"first failing test {ff['test']}: " + " | ".join(ff.get("message", [])) + (f" ({ff['where']})" if ff.get("where") else "")
                + "".join("\n  cause: " + x for x in ff.get("cause", [])[:8])) if ff else ""
        fc = (sim.get("first_check") or {}).get("text")           # brief 213 (R1): the first failing check replaces the raw log tail
        note = bench_assertion_note(ff, str(sim.get("text") or "")) if kind == "mismatch" else ""      # brief 359: both roles are told
        text = "[simulate] " + note + head + "\n" + (fc if fc else str(sim.get("log") or cut.log(str(sim.get("text") or ""))))
        if names := sim.get("no_parameter"):                              # brief 395
            text = (f"[simulate] the bench passes parameters the top module does not have: {', '.join(names)}. Pass only parameters of the top; "
                    "the top's interface is not the bench's to change.\n" + str(sim.get("log") or cut.log(str(sim.get("text") or ""))))
        if names := sim.get("top_lacks"):                                 # brief 463
            text = (f"[simulate] the request or the architecture names parameters that the top module does not have: {', '.join(names)}. The bench passes them, so nothing "
                    "was simulated. Add them to the top.\n" + str(sim.get("log") or cut.log(str(sim.get("text") or ""))))
        if not sim.get("not_run") and (names := failing_test_names(ev.get("verif") or {})):
            text = "[simulate] " + names + text.removeprefix("[simulate] ")
        whole = sim.get("kind") == "time_limit" and sim.get("cut")        # brief 463: only a design with a processor has both
        if whole:                                                         #: everything the cut run had shown, once
            text = "[simulate] " + str(sim.get("log") or sim.get("text") or "")
        told, st = text, sim.get("self_test") if kind == "mismatch" else None
        if st:                                                            # brief 463: why this writer
            told = "[simulate] " + self_test_note(st, role, str(sim.get("self_test_why") or "")) + text.removeprefix("[simulate] ")
        if names := sim.get("bench_invents"):                             # beside parameters that were asked for, some that were not
            add("tests", f"[simulate] the bench also passes parameters that nothing asked for and the top does not have: {', '.join(names)}. Leave them out.", "sim:bench_invents")
        if whole:                                                         # two cuts at different places are not the same failure
            sig.append(f"tests:cut:{(whole.get('test') or {}).get('index')}:{len(whole.get('failed') or [])}")
        add(role, told, f"sim:{(ff or {}).get('test')}:{'|'.join((ff or {}).get('message', [])[:1])[:120]}")
        if st and (repeat >= 1 or st == "did not run"):                   # the rule cannot tell, or a repair by its first choice changed nothing: the other
            other = "rtl" if role == "firmware" else "firmware"           # writer is asked too (no signature, as the hint below: the count of repeats goes on)
            owners.setdefault(other, []).append("[simulate] " + self_test_note(st, other) + text.removeprefix("[simulate] "))
        if not whole and (cut_said := visit_cost.cut_note(sim)):                          # brief 395: whoever else owns it, the bench's writer is told of the cut
            if "tests" in owners:
                owners["tests"][-1] += "\n" + cut_said                    # after it: "[simulate]" at the start marks the text (brief 396)
            else:
                add("tests", cut_said, "sim:time_limit")
        if kind == "mismatch":
            mismatch_test, sim_text = (ff or {}).get("test"), text
    v = ev.get("verif") or {}
    need = ev.get("verif_level") or "V3"
    if not (v.get("reached") and v["reached"] >= need):
        fails = verif_failures(v, need)
        # the sim failure already covers `failing_tests`; everything the plan or bench lacks is the Verifier's
        # (a missing model is the Modeller's)
        covered = sim.get("ok") is False
        if sim.get("kind") == "time_limit" and sim.get("cut"):        # brief 463: no seed finished because the run was cut, which its writer has been told
            fails = [f for f in fails if "seeds_run: no seeded results" not in f]
        # brief 412: "the simulation did not run" is said by what stopped it (its refusal, the model contract, a block), to the owner of that
        plan = [f for f in fails if not (covered and (any(k in f for k in SIM_CONSEQUENCES) or "seeds_run: the simulation did not run" in f))]
        if events is not None and covered and len(plan) < len(fails):
            events.append({"event": "p1_consequences_covered", "checks": [k for k in SIM_CONSEQUENCES if any(k in f for f in fails)]})
        if any("model_present" in f for f in plan):
            add("model", "[verification] " + "; ".join(f for f in plan if "model_present" in f), "model_present")
            plan = [f for f in plan if "model_present" not in f]
        if plan:
            add_each("tests", "[verification]", plan, "verif:" + (v.get("first_failed") or "none"))
    if mismatch_test and repeat >= 1:
        # P1 (82P6): the bench's owner always gets the repeat hint with the failing assertion, whatever else it owns
        if events is not None:
            events.append({"event": "p1_hint_sent", "test": mismatch_test, "bench_owner_for_other_reasons": "tests" in owners})
        owners.setdefault("tests", []).append(_p("graph/repair/stage2_owners_1").format(mismatch_test) + cut.clip(sim_text, cut.LOG_CHARS))
    if mismatch_test and repeat >= 2 and "model" not in owners:
        owners["model"] = [_p("graph/repair/stage2_owners_2").format(mismatch_test)]
    rg = ev.get("regrade") or {}
    if rg.get("blocking") and rg.get("digest"):             # brief 213 (R3): a calibrated fresh-stimulus divergence on a design every gate accepted
        add("rtl", "[fresh-stimulus regrade] " + str(rg["digest"]), "regrade")
    stt = ev.get("spec_test") or {}
    if stt.get("blocks") and not owners:             # 08f: the independent spec-only bench failed and triage blamed the design
        add("rtl", "[spec test] " + str(stt.get("evidence") or _p("graph/repair/stage2_owners_3")), str(stt.get("sig") or "spectest"))
    told_by_tools = bool(owners)
    for role, tag, line, consequence in ev.get("other_fails") or []:        # brief 411: gate lines with no evidence above; each used to be "a gate failed", or nothing
        if consequence and sim.get("ok") is False:
            continue                                         # the failing simulation says it, and it is not a fault of the bench (82P6)
        owners.setdefault(role, []).append(f"[{tag}] {line}")
        if role == "tests" and not told_by_tools and "tests:customer" not in sig:
            sig.append("tests:customer")
    if not told_by_tools and (set(owners) - {"tests"} or not owners):
        built = ("\n[build output]\n" + cut.log(ev["build_output"])) if ev.get("build_output") else ""
        if owners.get("rtl"):
            owners["rtl"][-1] += built
        else:
            owners["rtl"] = ["[gates] a gate failed" + built]
        sig.append("rtl:other")
    owners = {r: owners[r] for r in ROLE_ORDER if r in owners}
    return owners, "|".join(sorted(sig))


_GATE_OF_TAG = {"lint": "lint", "standards": "design standards", "constants": "derived constants", "contract": "model contract",
                "model_present": "verification (model present)", "spectest": "spec test", "other": "other gates",
                "sim": "simulate", "omission": "omission", "vacuous_bench": "bench cannot fail", "report_gates": "report gates", "regrade": "fresh-stimulus regrade", "customer": "customer requirements"}


def last_failure(state: dict[str, Any]) -> dict[str, Any] | None:
    """Brief 234: the most recent FAILED gate set of the run that is still open, with its stage and where the failure was routed.

    Read from the history: the last entry that was gated and did not pass, skipping a failure that the same stage passed on a later
    visit (it was repaired; p4 run 1's stage 2 failed once after the loop and then passed, and it is stage 4's failure that sent the run
    back). When every failure was repaired, the latest one. The refused entry of a visit-limit stop ran no gate and is never that entry
    (p4 run 1 reported "none recorded" because the last gate evaluation held was stage 2's, which had passed). ``routed_to`` is the
    entry's own record (``routed_to``, written by the advance node) or, in an older record, the stage of the next entry."""
    hist = hist_mod.view(state)
    found = None
    for i in range(len(hist) - 1, -1, -1):
        h = hist[i]
        if not h.get("gated", True) or h.get("passed", True):
            continue
        if found is None:
            found = i
        if not any(x["n"] == h["n"] and x.get("passed") and x.get("gated", True) for x in hist[i + 1:]):
            found = i
            break
    if found is None:
        return None
    h = hist[found]
    nxt = hist[found + 1]["n"] if found + 1 < len(hist) else None
    repaired = any(x["n"] == h["n"] and x.get("passed") and x.get("gated", True) for x in hist[found + 1:])
    return {"repaired": repaired, "stage": h["n"], "stage_name": h.get("stage"), "visit": h.get("visit"), "fails": list(h.get("fails") or []), "cause": h.get("cause"),
            "routed_to": h.get("routed_to") or ({"stage": nxt} if nxt is not None and nxt != h["n"] else None)}


def stop_diagnosis(n: int, limit: int, state: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Brief 82P6, P3: the stop reason of a stage that ran out of visits, and the same facts as a record. The reason keeps the
    prefix ``stage N visited more than L times`` (the handover reads it) and adds what the last gate evaluation says: the failing
    gate(s), the role(s) that owned the failure, the failing assertion, and how many consecutive visits had the same failure
    signature. Facts only, from the evidence the graph already holds (tool output, never a prompt)."""
    ev = state.get("evidence") or {}
    lf = last_failure(state)
    # brief 317 (review 315 F5): ``sig``, ``owners`` and the simulate evidence are written by the stage 2 gate only, so after a failure of any other stage they
    # are the last stage 2 failure's. The stop names the gate, role and assertion of the stage whose failure it is (``fail_stage``, or the last failed gate
    # in the history for a record without it), from that gate's own result (``fail_gates``, ``fails``), never from the leftovers.
    src = state.get("fail_stage")
    if src is None and lf:
        src = lf["stage"]
    own2 = src in (None, 2)
    owners = (state.get("owners") or {}) if own2 else {}
    sig = str(state.get("sig") or "") if own2 else ""
    gates: list[str] = []
    roles: list[str] = []
    for part in sig.split("|") if sig else []:
        role, _, tag = part.partition(":")
        key = tag.split(":")[0].split(" ")[0]
        if key.startswith("verif"):
            g = "verification " + (tag.partition(":")[2] or "V2")
        else:
            g = _GATE_OF_TAG.get(key) or key
        if g and g not in gates:
            gates.append(g)
        if role and role not in roles:
            roles.append(role)
    if not gates and not own2:                           # another stage: the gates that failed, by their own names (the gate's own result)
        gates = [str(g) for g in (state.get("fail_gates") or [])[:4]] or [str(f)[:90] for f in (state.get("fails") or [])[:2]]
    elif not gates:
        gates = [str(f)[:90] for f in (state.get("fails") or [])[:2]]
    stale = bool(lf and lf.get("repaired") and visit_cost.on("FDA_STOP_OPEN_ONLY")
                 and not [f for f in (state.get("fails") or []) if f != "reviewer asked for changes"])
    ff = ((ev.get("simulate") or {}).get("first_failure")) or {} if own2 else {}
    assertion = ""
    if ff:
        msgs = [m for m in ff.get("message", []) if "cocotb run failed" not in m] or ff.get("message", [])    # skip the wrapper's line
        assertion = f"{ff.get('test')}: " + " | ".join(msgs[:2]) + (f" ({ff['where']})" if ff.get("where") else "")
    elif own2 and (ev.get("verif") or {}).get("first_failed"):
        vf = verif_failures(ev.get("verif"), ev.get("verif_level") or "V3")
        assertion = vf[0] if vf else ""
    assertion = assertion[:240]
    if not gates and lf:                                 # the entry was refused before any gate ran: name the failure that led here
        gates = [str(f)[:90] for f in (lf.get("fails") or [])[:3]] or [f"stage {lf['stage']} {lf.get('stage_name') or ''} (gate names not recorded)".replace("  ", " ")]
    rep = int(state.get("repeat") or 0) if own2 else 0
    fails_now = [str(f) for f in (state.get("fails") or []) if f != "reviewer asked for changes"] or [str(f) for f in ((lf or {}).get("fails") or [])]
    detail = {"kind": "visit_limit", "stage": n, "limit": limit, "gates": gates, "failing_line": fails_now[0][:240] if fails_now else None,
              "failed_stage": src, "roles": roles, "owners_last_visit": sorted(owners),
              "last_failing_assertion": assertion or None, "same_signature_visits": rep + 1 if sig else None,
              "last_fails": [str(f)[:200] for f in (state.get("fails") or [])[:4]],
              "last_failed_gate": ({"stage": lf["stage"], "stage_name": lf.get("stage_name"), "visit": lf.get("visit"),
                                    "fails": [str(f)[:200] for f in (lf.get("fails") or [])[:6]], "routed_to": lf.get("routed_to")}
                                   if lf else None),
              **({"ledger": state["ledger"]} if state.get("ledger") else {})}
    why = f"stage {n} visited more than {limit} times; last failing gate: {', '.join(gates) or 'none recorded'}"
    if stale:                                            # brief 395: a gate that has since passed is not the reason the run stops
        why = (f"stage {n} visited more than {limit} times; no gate is failing now: the last failure (stage {lf['stage']} {lf.get('stage_name') or ''}) passed on a "
               "later visit, so the visits were used by the routes back").replace("  ", " ")
        return why, {**detail, "gates": [], "failing_line": None, "roles": [], "last_failing_assertion": None, "same_signature_visits": None,
                     "last_fails": [], "last_failed_gate": None, "since_passed": {"stage": lf["stage"], "visit": lf.get("visit"), "fails": lf["fails"][:4]}}
    if not own2 and fails_now and gates and fails_now[0][:90] not in "".join(gates):
        why += f" (failing line: {fails_now[0][:160]})"        # brief 317: the gate's own line, for a gate name alone does not say what failed
    if lf and lf["stage"] != n:                          # the failed stage is not the refused one: say which stage failed and where it sent the run
        to = lf.get("routed_to") or {}
        why += (f"; the failure was in stage {lf['stage']} {lf.get('stage_name') or ''}".replace("  ", " ")
                + (f" (visit {lf['visit']})" if lf.get("visit") else "")
                + (f", routed to stage {to['stage']}" + (f" {to['stage_name']}" if to.get("stage_name") else "") if to.get("stage") is not None else "")
                + f"; stage {n} was refused before any gate ran")
    if roles:
        why += f"; owned by the {'/'.join(roles)} role"
    if assertion:
        why += f"; last failing assertion: {assertion}"
    if sig and rep >= 1:
        why += f"; the same failure on {rep + 1} consecutive visits"
    return why, detail
