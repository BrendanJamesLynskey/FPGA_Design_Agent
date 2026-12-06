"""Requirement-writing rules as code (brief 269): the REQ-STYLE family and the EARS pattern of a requirement. No model is called here.

The rules follow the public parts of requirement-writing practice: the UNSW "Requirements Writing" course (which follows the INCOSE Guide to Writing
Requirements, a members-only text that this module does not claim conformance with) and the EARS patterns of Mavin et al. (RE'09). The rules, their
rationale, the question each asks and the fix are in ``flow/req_style_rules.yaml``; the human text is ``docs/requirements_style.md``.

Advisory by design: a finding is a question to the user (``flow.req_style.questions``), never a refusal; nothing here changes a requirement.
Only what code can decide is decided here. A word that is vague in one sentence and exact in another (``valid``, ``support``) is listed as *doubtful*
and goes to the readiness reviewer (``agent.graph.readiness.style_judge``), which says whether it is vague in its sentence.

Use::

    python -m flow.req_style <design> [<design> ...]       # the findings and the EARS pattern of each requirement
    python -m flow.req_style --corpus [--json out.json]    # every committed design's requirements, counts per rule
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

RULES_FILE = Path(__file__).with_name("req_style_rules.yaml")
CODES = tuple(f"REQ-STYLE-{n:02d}" for n in range(1, 11))


def load_rules() -> dict[str, dict[str, Any]]:
    d = yaml.safe_load(RULES_FILE.read_text())
    return {r["id"]: {**r, "skill": d["skill"]} for r in d["rules"]}


# ---- text helpers -----------------------------------------------------------------------------------------------------------------------
def norm(text: Any) -> str:
    return " ".join(str(text or "").split())


_QUOTED = re.compile(r"`[^`]*`|\"[^\"]*\"|“[^”]*”")


def prose(text: str) -> str:
    """The text with `code` and "quoted names" blanked: a signal or a register name in quotes is a name, not a word of the requirement."""
    return _QUOTED.sub(lambda m: " " * len(m.group(0)), norm(text))


def _words(*ws: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w/-])(" + "|".join(re.escape(w) for w in sorted(ws, key=len, reverse=True)) + r")(?![\w/-])", re.I)


# ---- the word lists ---------------------------------------------------------------------------------------------------------------------
#: REQ-STYLE-01: words that name no value a check can measure (weak modals, fuzzy adjectives and adverbs, filler). ``may not`` is a rule and is left to REQ-STYLE-08.
VAGUE = ("should", "could", "might", "would", "may", "fast", "faster", "quickly", "quick", "slow", "slowly", "efficient", "efficiently", "robust", "robustly",
         "user-friendly", "friendly", "appropriate", "appropriately", "adequate", "adequately", "reasonable", "reasonably", "sufficient", "sufficiently",
         "suitable", "suitably", "flexible", "easy", "easily", "simple", "simply", "optimal", "optimised", "optimized", "minimal", "minimum amount", "approximately",
         "approx", "roughly", "around", "nearly", "almost", "significant", "significantly", "several", "some", "many", "few", "various", "numerous",
         "normally", "typically", "usually", "generally", "mostly", "frequently", "occasionally", "tbd", "tbc", "very", "really", "basically", "actually",
         "just", "quite", "fairly", "in order to", "the ability to", "is able to", "capable of", "user friendly", "state-of-the-art", "best", "better", "good")
#: REQ-STYLE-01 (brief 277): size and degree words that name no value without a number beside them ("a small point", "a large input", "a short loopback", "light load").
#: Closed list, kept short on purpose: it leaves out "long", "high", "low", "wide" and "deep", which are exact in "32 bits wide", "active high" and "N bits long".
VAGUE_SIZE = ("small", "large", "big", "short", "tiny", "huge", "slight", "slightly", "minor", "major", "enough", "excessive", "excessively", "too")
#: REQ-STYLE-01 (brief 281): words and phrases that readers marked vague on four sets of hand labels (briefs 269 and 277, two readers) and that code can find without a model:
#: "light load" (a load with no figure), "at once", "unsafe", "stale", "loose", "loud", "handled" (a requirement that says something is handled and not how).
#: Closed and short on purpose; each is vague in its sentence only because no number or behaviour beside it fixes it.
VAGUE_READER = ("at once", "unsafe", "stale", "loose", "loud", "handled")
VAGUE_RX = _words(*VAGUE, *VAGUE_SIZE, *VAGUE_READER)
#: brief 281, pattern 1: a degree on a property that could be measured, with no figure: "so slow", "so large" ("a sink so slow that ..."), and a load, traffic or activity named light, heavy or moderate
VAGUE_DEGREE_RX = re.compile(r"(?<![\w/-])((?:so\s+(?:slow|fast|large|small|loud|big|different|many|few|short|high|low))|(?:(?:light|heavy|moderate)\s+(?:load|traffic|volume|activity|usage|congestion)))(?![\w/-])", re.I)
#: brief 281, pattern 2: a comparative of a size or speed with nothing to compare against ("wider points are covered by simulation"): not when a "than ..." follows within five words or a number is within
#: three words of it ("two clocks shorter", "wider by 2 bits"), and "no longer" is a negative, not a comparative
VAGUE_COMPARATIVE_RX = re.compile(r"(?<![\w/-])(wider|narrower|larger|smaller|shorter|longer|faster|slower|bigger|heavier|lighter|tighter|looser|deeper|shallower)(?![\w/-])", re.I)
_NUMBERISH = re.compile(r"\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twice|double|half)\b", re.I)
#: weak modals that only describe ("the conventions that a user could guess wrong"): after "that/which/who" or a user/reader inside the same clause they are not a requirement left optional
_MODAL_DESCRIBES = re.compile(r"\b(?:that|which|who|whom|whose|user|users|reader|readers|engineer|someone|anyone|one)\b[^,;:.]{0,40}$", re.I)
_DESCRIPTIVE_MODALS = frozenset({"could", "might", "would"})
#: two words that are vague only in some uses (brief 277): "about" before a number ("about 10 ns"; the preposition "about the clock" is not vague) and "rather" alone ("rather than" is not)
VAGUE_ABOUT_RX = re.compile(r"(?<![\w/-])(about)(?=\s+(?:\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|fifty|hundred|half)\b))", re.I)
VAGUE_RATHER_RX = re.compile(r"(?<![\w/-])(rather)(?!\s+than\b)(?![\w/-])", re.I)


#: brief 288: a vague word that is part of a fixed technical term is a name, not a claim: "fast path" and "slow path" (the fast-path / slow-path split of packet processing), "fast Fourier transform",
#: "fast convolution" (FFT-based convolution), "fast retransmit" (RFC 5681), and a state word before a check object ("a good FCS", "bad CRC": the frame check sequence either matches or not, IEEE 802.3 clause 3,
#: "good frame"; the same sense for a checksum, parity or packet). Closed and short on purpose: the word flags again anywhere outside these terms. The list is mirrored in the rules file (``vague_compound_terms``).
VAGUE_COMPOUNDS = ("fast path", "slow path", "fast fourier transform", "fast convolution", "fast retransmit")
VAGUE_STATE_WORDS = ("good", "bad")
VAGUE_STATE_OBJECTS = ("fcs", "crc", "checksum", "parity", "frame", "packet")
VAGUE_COMPOUND_RX = re.compile(r"(?<![\w/-])(?:(?:" + "|".join(re.escape(w).replace(r"\ ", r"[\s-]+") for w in VAGUE_COMPOUNDS) + r")(?![\w/-])|(?:" + "|".join(VAGUE_STATE_WORDS) + r")\s+(?:" + "|".join(VAGUE_STATE_OBJECTS)
                               + r")(?![\w/-])(?!\s+(?:rate|size|length|count|width|time|budget|margin|quality|throughput)\b))", re.I)
#: brief 288: "would", "could" and "might" in a contact relative clause ("an order the multiply would refuse", "a frame the sink could drop": determiner, noun, determiner, noun, then the modal) describe a case;
#: they do not leave the requirement optional. As the main verb ("The device would drop a frame") they are still read.
_MODAL_RELATIVE = re.compile(r"\b(?:the|a|an|any|every|each|no|that|those)\s+[\w-]+\s+(?:the|a|an|this|that|its|each|every)\s+[\w-]+(?:\s+[\w-]+)?\s*$", re.I)


def vague_matches(t: str) -> list[tuple[int, str]]:
    """``[(position, word)]`` of the vague words of the (already ``prose``-blanked) text, in order of appearance."""
    found = []
    inside = [(m.start(), m.end()) for m in VAGUE_COMPOUND_RX.finditer(t)]
    for m in VAGUE_RX.finditer(t):
        w = m.group(1).lower()
        if any(a <= m.start(1) < b for a, b in inside):
            continue                                    # "fast path", "good FCS": part of a fixed term
        if w in _DESCRIPTIVE_MODALS and (_MODAL_DESCRIBES.search(t[:m.start()]) or _MODAL_RELATIVE.search(t[max(0, m.start() - 80):m.start()])):
            continue                                    # "a user could guess wrong" describes; it does not leave a requirement optional
        found.append((m.start(1), w))
    found += [(m.start(1), re.sub(r"\s+", " ", m.group(1).lower())) for m in VAGUE_DEGREE_RX.finditer(t)]
    for m in VAGUE_COMPARATIVE_RX.finditer(t):
        near = t[max(0, m.start() - 20):m.start()] + " " + t[m.end():m.end() + 20]
        after_words = t[m.end():].split()[:5]
        if any(w.strip(",;:.()").lower() == "than" for w in after_words) or _NUMBERISH.search(near) or re.search(r"\bno\s*$", t[:m.start()], re.I):
            continue
        found.append((m.start(1), m.group(1).lower()))
    for rx in (VAGUE_ABOUT_RX, VAGUE_RATHER_RX):
        found += [(m.start(1), m.group(1).lower()) for m in rx.finditer(t)]
    return sorted(found)
#: words that are exact in one sentence and vague in another; the reviewer decides (the model judgement of brief 269), code only lists them
DOUBTFUL = ("support", "supports", "supported", "handle", "handles", "handled", "manage", "manages", "process", "processes", "valid", "invalid", "correct",
            "correctly", "incorrect", "proper", "properly", "normal", "standard", "high", "low", "long", "immediately", "promptly",
            "corrupt", "clean", "stable", "safe", "safely", "reliable", "reliably", "accurate", "accurately", "good", "unused", "available", "recent")
DOUBTFUL_RX = _words(*DOUBTFUL)

#: REQ-STYLE-02: clauses that leave the scope open, and lists that do not end
ESCAPE_RX = re.compile(
    r"\b(where (?:it is )?(?:possible|practical|practicable|feasible|applicable|appropriate)|if (?:it is )?(?:possible|practical|practicable|feasible|applicable|necessary|required|appropriate|needed)"
    r"|when (?:it is )?(?:possible|practical|practicable|feasible|appropriate|necessary|needed)|as (?:appropriate|necessary|needed|required|applicable|far as (?:possible|practical|practicable))"
    r"|to the (?:extent|degree) (?:possible|practical|practicable|feasible|necessary)|wherever (?:possible|practical)|unless otherwise (?:stated|specified|agreed)"
    r"|at the (?:discretion|option) of|or equivalent|or similar|and so on|and so forth|such as|including but not limited to|but not limited to|for example|e\.g\.|i\.e\.|etc\.?|and the like"
    r"|as (?:much|many|little|few) as (?:possible|practical)|if any|where any|whenever possible|ideally|preferably|where desired|if desired)(?![\w])", re.I)
ANDOR_RX = re.compile(r"(?<![\w])and\s*/\s*or(?![\w])", re.I)
#: REQ-STYLE-07: pronouns. "that" and "which" are left alone (relative clauses name their noun)
PRONOUN_RX = _words("it", "its", "itself", "they", "them", "their", "theirs", "themselves", "he", "she", "his", "her", "this", "these", "those")
#: brief 281: "this", "these", "those" before a noun are determiners ("this requirement"), not pronouns; they stand for a noun only when a verb, a function word or a stop follows
_DEMO_PRONOUN_NEXT = frozenset("""is are was were be been being will would can could may might must shall should has have had does do did gives give means mean uses use makes make holds hold lets
leaves keeps shows states says covers follows requires ensures allows and or but so as in on at by for from of to with without if when where because since while which that than not never also only still
then too are""".split())
#: brief 281: "it" with no referent: "make it possible", "it is possible that ...", "it follows", "it takes 3 clocks" (an expletive or a fixed phrase, not a pronoun standing for a noun)
_EXPLETIVE_IT = re.compile(r"\b(?:(?:make|makes|made|making|find|finds|found|consider|considers|considered|let|lets)\s+it\s+(?:possible|impossible|easy|easier|hard|harder|clear|safe|necessary|known|visible|explicit)"
                           r"|it\s+(?:is|was|will be|would be|should be|remains)\s+(?:not\s+)?(?:possible|impossible|necessary|unnecessary|clear|true|false|likely|unlikely|important|enough|sufficient|the case|safe)"
                           r"|it\s+(?:follows|takes|appears|seems|happens|turns out|holds that|rains)|as it happens|if it is so)\b", re.I)


def pronoun_matches(t: str) -> list[str]:
    """The pronouns of the (``prose``-blanked) text that stand for a noun: not an all-caps name, not a determiner before a noun, not an expletive "it" or a fixed phrase."""
    hole = [(m.start(), m.end()) for m in _EXPLETIVE_IT.finditer(t)]
    out = set()
    for m in PRONOUN_RX.finditer(t):
        w = m.group(1)
        if len(w) > 1 and w.isupper():
            continue                                                      # an all-caps token (IT, THIS) is a name
        lw = w.lower()
        if any(a <= m.start(1) < b for a, b in hole):
            continue
        if lw in ("this", "these", "those"):
            nxt = re.match(r"\s+([A-Za-z][\w-]*)", t[m.end():])
            if nxt and nxt.group(1).lower() not in _DEMO_PRONOUN_NEXT:
                continue                                                  # "this requirement", "these widths", "those points": a determiner
        out.add(lw)
    return sorted(out)
#: REQ-STYLE-08: a requirement written as something that must not happen
NEGATIVE_RX = re.compile(r"(?<![\w])(shall not|must not|will not|should not|may not|cannot|can not|can't|never|does not|do not|doesn't|don't|is not|are not|isn't|aren't|must never"
                         r"|shall never|no longer|not be|nor|neither|without ever)(?![\w'])(?!\s+(?:more|less|fewer|greater|later|earlier|longer|shorter|higher|lower|larger|smaller)\s+than\b)", re.I)
#: (A numeric bound after the old words, "is not more than 3", is not a negative either, since brief 277.)
#: brief 277: absence and negation the first list missed: "no X" ("no shared code"), "nothing", "none", "nobody", "nowhere" and "not" before a verb or participle ("not proved", "not by proof").
#: Not negatives: a numeric bound ("no more than 3", "not less than 2", "not exceed"), "no." as an abbreviation, "or not", "if not", "whether not", "not only", "not yet", "not even".
_NOT_A_NEGATIVE = r"(?:more|less|fewer|greater|later|earlier|longer|shorter|higher|lower|larger|smaller|exceed(?:ing|s)?|only|just|yet|even|until|than|before|after)"
NEGATIVE2_RX = re.compile(r"(?<![\w'-])(nothing|none|nobody|nowhere|no(?=\s+(?!" + _NOT_A_NEGATIVE + r"\b)[\w`\"(])|(?<!or )(?<!if )(?<!whether )not(?!\s+" + _NOT_A_NEGATIVE + r"\b))(?![\w'-])", re.I)
#: REQ-STYLE-09: a reference to other text in place of its content
XREF_RX = re.compile(
    r"(?<![\w])(see (?!also )(?:the |section|table|figure|clause|annex|appendix|req|§|\w+\.\w+)|see also|refer(?:s|red)? to|as (?:in|per|described in|defined in|specified in|stated in|given in|listed in|shown in|detailed in|defined by|specified by)|"
    r"per (?:the |section|table|figure|req)|in accordance with|according to the|defined in|described in|specified in|stated in|given in|listed in|shown in|detailed in|as above|as below|"
    r"(?:section|clause|annex|appendix|table|figure|paragraph|chapter|page)\s+[A-Z]?\d[\d.]*|§\s*\d[\d.]*|(?:the )?(?:above|below|preceding|previous|following|foregoing|aforementioned) (?:requirement|statement|section|paragraph|table|rule)s?|\b\w[\w./-]*\.(?:md|yaml|yml|sv|v|vhd|py|json|csv|pdf)\b)", re.I)
ID_RX = re.compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+[A-Za-z]?\b|\b[A-Z]\d{2,3}-[A-Z]+(?:-[A-Z0-9]+)+\b")

# ---- quantities -------------------------------------------------------------------------------------------------------------------------
#: units of a measured (physical) quantity: these need a range or a tolerance (REQ-STYLE-06)
_PHYS = (r"[kMGT]?Hz|ps|ns|us|µs|μs|ms|sec|seconds?|min|minutes?|hours?|h|[mu]?V|volts?|[mu]?A|amps?|[mun]?W|watts?|%|ppm|dB[mA-Za-z]*|ohms?|Ω|[pnu]F|[nu]H|baud|[kMG]?bps|[kMG]?b/s|[kMG]?B/s|°C|degC"
         r"|[kMG]?(?:Msps|sps)|fps|[MG]T/s|mm|cm|km|inch(?:es)?|MSa/s|GSa/s")
#: units and counted things of a count (exact by nature): a number followed by one of these is complete
_COUNT = (r"clocks?|clks?|cycles?|ticks?|bits?|bytes?|[kMG]i?B|words?|dwords?|beats?|frames?|packets?|messages?|entr(?:y|ies)|bins?|samples?|digits?|channels?|ports?|stages?|lanes?|lines?|pins?|"
          r"LUTs?|FFs?|BRAMs?|DSPs?|slices?|registers?|regs?|flops?|flip-flops?|nibbles?|symbols?|characters?|chars?|chips?|pulses?|edges?|presses|press|transitions?|requests?|orders?|"
          r"banks?|rows?|columns?|cols?|blocks?|slots?|taps?|coefficients?|iterations?|steps?|rounds?|times?|instances?|copies|modules?|levels?|states?|nodes?|bursts?|transfers?|"
          r"packets|segments?|bits/s|mod|x|×|k|M|G|ki|Mi|Gi|MiB|KiB|GiB|ULP|ulp|LSBs?|MSBs?|lsbs?|msbs?|digit|decimal|places?|fractional|integer|sig|significant|elements?|items?|"
          r"counts?|periods?|windows?|phases?|events?|errors?|faults?|bursts|devices?|boards?|runs?|seeds?|vectors?|cases?|tests?|points?|dimensions?|apertures?|ranks?|ways?|bytes/s|chars/s|"
          r"MAC|MACs|ops?|operations?|rows|words/s|wide|deep|long|per|of")
_UNIT_AFTER = re.compile(rf"^\s*[-–]?\s*(?:{_PHYS}|{_COUNT})\b", re.I)
#: a number is a plain count of something when a word before it makes it a name or an index
_NUM_RX = re.compile(r"(?<![\w.#'\[\]:/-])(?:0x[0-9A-Fa-f_]+|\d+'[sS]?[bBhHdDoO][0-9A-Fa-f_xXzZ]+|\d+(?:[_,]\d{3})*(?:\.\d+)?(?:e[+-]?\d+)?)(?![\w'])(?!\.\d)")
_NUM_SKIP_BEFORE = re.compile(r"(?:modulo|mod|version|v|section|clause|table|figure|rule|type|id|number|no\.|rev|revision|by|bit|bits|index|byte|word|stage|port|channel|lane|bank|row|column|"
                              r"letter|case|step|phase|state|level|mode|value|code|opcode|address|addr|offset|register|reg|pin|tap|rank|region|slot|instance|sample|case|digit|class|group|domain|"
                              r"id|ids|ieee|rfc|ug|pg|ds|iso|spec|gen|generation|part|test|lot|build|release|build id"
                              r"|briefs?|decisions?|prs?|pull request|issues?|tickets?|equation|eq|appendix|annex|chapter|lesson|item|milestone|task|commit|sha|rev\.?|release|iteration of brief)\s*$", re.I)
#: brief 281: a number that names a product version ("Icarus 14", "SoupBinTCP 3.00", "OUCH 5.0": a word of three letters or more, capitalised or all caps, then the number),
#: an ordinal ("99.9th"), a tally ("28 in all"), or a fraction of full scale ("1.0", "0.5") is not a quantity missing a unit
_VERSIONED_NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b(?:[A-Z][a-z][A-Za-z0-9]{1,}|[A-Z]{3,}[a-z]?[A-Za-z]*)\s*$")
_TALLY_AFTER = re.compile(r"^\s*(?:in (?:all|total|both|each|every)\b|all told|altogether|in sum)", re.I)
_ORDINAL_AFTER = re.compile(r"^(?:st|nd|rd|th)\b", re.I)
_RANGE_RX = re.compile(r"(?<![\w])(at least|at most|no more than|no less than|not more than|not less than|not (?:greater|exceed(?:ing)?)|within|between|up to|from\s+\S+\s+to|ranges? from|"
                       r"minimum|maximum|min\.?|max\.?|exactly|equal to|tolerance|±|\+/-|\+-|plus or minus|greater than|less than|more than|fewer than|below|above|under|over|"
                       r"or (?:more|less|fewer|greater)|[<>≤≥]=?|bounded|limit|budget|ceiling|floor)(?![\w])", re.I)
#: brief 288: a parameter name directly before a number: an identifier with an underscore ("W_OUT 2", "N_STAGES 4", "s_axis_tready 1") or a one- or two-letter all-caps name ("W 8", "NB 3"). A lowercase word ("delay 2") is not one.
_PARAM_NAME_BEFORE = re.compile(r"(?:\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]*|(?<![\w-])[A-Z][A-Z0-9]?)\s+$")
_PHYS_AFTER = re.compile(rf"^\s*(?:{_PHYS})(?![\w])", re.I)

# ---- EARS -------------------------------------------------------------------------------------------------------------------------------
#: leading clause keywords of each EARS pattern (Mavin et al.): While (state), When (event), Where (optional feature), If ... then (unwanted behaviour)
LEAD = {"while": "state", "during": "state", "when": "event", "whenever": "event", "upon": "event", "once": "event", "where": "option", "if": "unwanted"}
PATTERNS = ("ubiquitous", "state", "event", "option", "unwanted", "complex")
_TRIGGER_RX = re.compile(r"(?<![\w])(while|during|when|whenever|upon|where|if)(?![\w])", re.I)


@dataclass
class Finding:
    id: str
    rule: str
    match: str
    message: str
    fix: str
    skill: str
    source: str = "code"            # code | reviewer (a doubtful word the reviewer judged vague here)

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "rule": self.rule, "match": self.match, "message": self.message, "fix": self.fix, "skill": self.skill, "source": self.source}


@dataclass
class Ears:
    pattern: str                    # ubiquitous | state | event | option | unwanted | complex (for a statement out of EARS shape: the pattern its trailing keyword names)
    form: bool                      # True when the statement already has the EARS shape (a leading trigger clause, or none at all)
    hint: str = ""                  # for a trailing condition: the pattern that its keyword names
    rewrite: str = ""               # an offered rewrite of a trailing condition ("When <condition>, <main clause>"); empty when no mechanical rewrite is safe

    def as_dict(self) -> dict[str, Any]:
        return {"pattern": self.pattern, "form": self.form, "hint": self.hint, "rewrite": self.rewrite}


def _clauses_lead(text: str) -> list[str]:
    """The leading trigger keywords of the statement: 'While A, when B, the X shall ...' gives ['while', 'when']."""
    out: list[str] = []
    t = text.strip()
    while True:
        m = re.match(r"(while|during|when|whenever|upon|once|where|if)\b", t, re.I)
        if not m:
            return out
        out.append(m.group(1).lower())
        i = t.find(",", m.end())
        if i < 0:
            return out
        t = t[i + 1:].strip()
        if re.match(r"then\b", t, re.I):
            t = t[4:].lstrip(" ,")


def _blank_parens(t: str) -> str:
    out, depth = [], 0
    for ch in t:
        if ch == "(":
            depth += 1
        out.append(" " if depth else ch)
        if ch == ")" and depth:
            depth -= 1
    return "".join(out)


def classify_ears(text: str) -> Ears:
    """The EARS pattern of one statement, by its leading trigger clauses. A trigger keyword that comes after the main clause ('X is lit when Y') leaves the statement
    out of EARS shape: its ``hint`` is the pattern the keyword names, and a single trailing condition has an offered ``rewrite``."""
    t = norm(prose(text)).strip()
    t = re.sub(r"^(?:the )?(?:requirement|req)\s*:\s*", "", t, flags=re.I)
    lead = _clauses_lead(t)
    if lead:
        return Ears("complex" if len(lead) > 1 else LEAD[lead[0]], True)
    blank = _blank_parens(t)                                   # a keyword inside brackets belongs to the aside, not to the requirement
    mid = [m for m in _TRIGGER_RX.finditer(blank)]
    if not mid:
        return Ears("ubiquitous", True)
    first = mid[0]
    hint = LEAD[first.group(1).lower()]
    full = norm(text)
    main, cond = norm(full[:first.start()]).rstrip(" ,;"), norm(full[first.end():]).rstrip(" .")
    rewrite = ""
    one_sentence = not re.search(r"[.;:]\s+\S", full.rstrip(" .")) and full.count("(") == full.count(")") and len(full.split()) <= 40
    if (len(mid) == 1 and one_sentence and 3 <= len(main.split()) and cond and first.group(1).lower() != "where" and "," not in cond and "," not in main
            and not re.search(r"\b(so|because|which|that|but)\b", main, re.I)):
        kw = {"when": "When", "whenever": "When", "upon": "Upon", "while": "While", "during": "During", "if": "If"}[first.group(1).lower()]
        rewrite = f"{kw} {cond}, " + ("then " if kw == "If" else "") + main[0].lower() + main[1:] + "."
    return Ears(hint, False, hint=hint, rewrite=rewrite)


# ---- the rules ---------------------------------------------------------------------------------------------------------------------------
def _compound(text: str) -> str | None:
    from agent.graph import spec_schema as SS
    return SS._compound(text)


#: words after a number that do not say what it counts
_FUNCTION = frozenset("is are was were be been to and or of in on at for with the a an but than as from by that which then if when while will shall must can until so not up down "
                      "it its each every all any no only per over under below above through between within after before since across against among near into onto upon via during".split())


def _list_setting(before: str, after: str) -> bool:
    """A number that is a setting in a list of parameter values (brief 277), not a figure: ``name: 2; other: 3`` (a value after a label and a colon), the head of a comma list of
    numbers (``8, 12 and 16``), a number inside ``{...}`` and a number after ``W in`` / ``W ∈`` (a name, an all-caps parameter or a single letter)."""
    return bool(re.search(r"[A-Za-z_]\w*\s*:\s*$", before)
                or re.match(r"^\s*,\s*(?:and\s+|or\s+)?\d", after)
                or before.count("{") > before.count("}")
                or re.search(r"(?:\b[A-Z][A-Z0-9_]*|\b[a-z]|\b\w*_\w*)\s+in\s*$|∈\s*$", before))


def _quantities(text: str) -> list[tuple[str, str]]:
    """``[(number with unit, kind)]``: kind is ``unitless`` or ``physical``. A number is complete when a physical unit or a counted noun follows it. Numbers inside names,
    hexadecimal and Verilog literals, bare 0 and 1, the right-hand side of an assignment or comparison (``N = 64``), a number in arithmetic and a number an index word
    precedes are not quantities: they are parameters, not figures."""
    out: list[tuple[str, str]] = []
    t = prose(text)
    for m in _NUM_RX.finditer(t):
        s = m.group(0)
        before = t[:m.start()]
        if s.lower().startswith("0x") or "'" in s or s in ("0", "1"):
            continue
        if _NUM_SKIP_BEFORE.search(before) or re.search(r"[=<>≤≥*+/^~(-]\s*$", before) or re.search(r"\d\s*(?:,|,? and|,? or|to|\.\.)\s*$", before):
            continue
        after = t[m.end():m.end() + 24]
        if _list_setting(before, after) or _TALLY_AFTER.match(after) or _ORDINAL_AFTER.match(after):
            continue
        if re.match(r"^[01]\.\d+$", s) or (re.match(r"^\d+\.\d+(?:\.\d+)?$", s) and _VERSIONED_NAME.search(before)) or (re.match(r"^\d+$", s) and re.search(r"\b[A-Z][a-z]{3,}\s*$", before) and not re.search(r"(?:^|[.!?]\s+)[A-Z][a-z]+\s*$", before)):
            continue                                       # a fraction of full scale ("1.0"), a version ("SoupBinTCP 3.00"), a product version ("Icarus 14")
        if re.search(r"\b[A-Z][A-Z0-9_]{0,12}\s+(?:up to|from|through)\s*$", before):
            continue                                       # "W_IN up to 9": the bound of a parameter
        if _PARAM_NAME_BEFORE.search(before):
            continue                                       # "W_OUT 2": a parameter name and its value (brief 288)
        pm = _PHYS_AFTER.match(after)
        if pm:
            out.append((norm(t[m.start():m.end() + len(pm.group(0))]), "physical"))
            continue
        nxt = re.match(r"^\s*[-–]?\s*([A-Za-zµμΩ°%×][\w'-]*)", after)
        if nxt and (nxt.group(1).lower() not in _FUNCTION or _UNIT_AFTER.match(after)):
            continue                                  # "13 seeded faults", "16-bit": it says what it counts
        if re.match(r"^\s*[*^/+<>=]", after):
            continue
        out.append((s, "unitless"))
    return out


def check_text(rid: str, text: str, *, method_stated: bool | None = None, rules: dict[str, dict[str, Any]] | None = None) -> list[Finding]:
    """The REQ-STYLE findings of one statement. ``method_stated`` is None to leave REQ-STYLE-10 out (a bare statement has no method field)."""
    R = rules or load_rules()
    full = norm(text)
    t = prose(full)
    out: list[Finding] = []

    def add(code: str, match: str) -> None:
        r = R[code]
        out.append(Finding(rid, code, match, r["ask"].format(id=rid, match=repr(match)), r["fix"], r["skill"]))

    seen = set()
    for pos, w in vague_matches(t):
        if w == "may" and re.match(r"\s+not\b", t[pos + len(w):]):
            continue                                    # "may not" is a rule (REQ-STYLE-08)
        if w not in seen:
            seen.add(w)
            add("REQ-STYLE-01", w)
    for m in ESCAPE_RX.finditer(t):
        w = m.group(1).lower().rstrip(".")
        if w == "i.e" or w == "e.g":
            w += "."
        if w not in seen:
            seen.add(w)
            add("REQ-STYLE-02", w)
    m = ANDOR_RX.search(t)
    if m:
        add("REQ-STYLE-03", "and/or")
    c = _compound(t)
    if c:
        add("REQ-STYLE-04", c)
    quant = _quantities(t)
    for q, kind in quant:
        if kind == "unitless":
            add("REQ-STYLE-05", q)
    phys = [q for q, kind in quant if kind == "physical"]
    if phys and not _RANGE_RX.search(t):
        add("REQ-STYLE-06", phys[0])
    pn = pronoun_matches(t)
    if pn:
        add("REQ-STYLE-07", ", ".join(pn))
    neg = sorted((m.start(1), m.group(1).lower()) for rx in (NEGATIVE_RX, NEGATIVE2_RX) for m in rx.finditer(t))
    if neg:
        add("REQ-STYLE-08", neg[0][1])
    xs = []
    for m in XREF_RX.finditer(t):
        xs.append(m.group(0).strip())
    others = [i for i in ID_RX.findall(t) if i != rid]
    if xs or others:
        add("REQ-STYLE-09", (xs + others)[0])
    if method_stated is False:
        add("REQ-STYLE-10", "none")
    return out


def doubtful_words(text: str) -> list[str]:
    """The doubtful words of a statement that code did not already flag as vague (the reviewer judges these)."""
    t = prose(text)
    flagged = {w for _, w in vague_matches(t)}
    return sorted({m.group(1).lower() for m in DOUBTFUL_RX.finditer(t)} - flagged)


def check_rows(rows: list[dict[str, Any]], *, rules: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Findings and EARS pattern of every row. A row is ``{id, text, ...}``; ``method_stated`` (bool) or ``method``/``proof`` (non-empty) says whether a method is stated.
    Returns ``{"rows": [{id, ears, findings, doubtful}], "counts": {...}}``."""
    R = rules or load_rules()
    out = []
    for r in rows:
        rid = str(r.get("id"))
        text = norm(r.get("text"))
        if not text:
            continue
        if "method_stated" in r:
            ms: bool | None = bool(r["method_stated"])
        elif "method" in r or "proof" in r:
            ms = bool(r.get("method") or r.get("proof"))
        else:
            ms = None
        ears = classify_ears(text)
        out.append({"id": rid, "ears": ears.as_dict(), "findings": [f.as_dict() for f in check_text(rid, text, method_stated=ms, rules=R)], "doubtful": doubtful_words(text)})
    return {"rows": out, "counts": counts(out)}


def counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    per_rule = {c: sum(1 for r in rows for f in r["findings"] if f["rule"] == c) for c in CODES}
    rows_with = {c: sum(1 for r in rows if any(f["rule"] == c for f in r["findings"])) for c in CODES}
    pat = {p: sum(1 for r in rows if r["ears"]["pattern"] == p and r["ears"]["form"]) for p in PATTERNS}
    pat["not_in_ears_form"] = sum(1 for r in rows if not r["ears"]["form"])
    return {"requirements": len(rows), "with_a_finding": sum(1 for r in rows if r["findings"]), "findings": sum(per_rule.values()), "rows_per_rule": rows_with, "findings_per_rule": per_rule,
            "ears": pat, "ears_rewrite_offered": sum(1 for r in rows if r["ears"]["rewrite"]), "doubtful_rows": sum(1 for r in rows if r["doubtful"])}


# ---- the interview's questions ----------------------------------------------------------------------------------------------------------
def questions(rows: list[dict[str, Any]], *, rules: dict[str, dict[str, Any]] | None = None, max_per_row: int = 3) -> list[dict[str, Any]]:
    """The advisory questions of a set of rows, one per finding (at most ``max_per_row`` for a row, in rule order), then one EARS rewrite offer for a row in the wrong shape.
    Each is ``{id, code, text, kind, proposal}``; a ``kind`` of ``ears_offer`` carries the proposed text, which the user accepts or refuses: nothing is changed until then."""
    res = check_rows(rows, rules=rules)
    out = []
    for r in res["rows"]:
        for f in r["findings"][:max_per_row]:
            out.append({"id": r["id"], "code": f["rule"], "text": f["message"], "kind": "style", "proposal": ""})
        e = r["ears"]
        if not e["form"] and e["rewrite"]:
            out.append({"id": r["id"], "code": "REQ-STYLE-EARS", "kind": "ears_offer", "proposal": e["rewrite"],
                        "text": f"{r['id']} puts its condition after the response (EARS pattern: {e['hint']}). Rewrite it as: \"{e['rewrite']}\"? Answer yes to accept, no to keep it as written."})
    return out


# ---- the corpus -------------------------------------------------------------------------------------------------------------------------
CORPUS_ROOTS = ("designs", "arith", "showcase", "ip_lib")


def corpus_designs(root: Path) -> list[Path]:
    out = []
    for top in CORPUS_ROOTS:
        base = root / top
        if not base.is_dir():
            continue
        for d in sorted(base.iterdir()):
            if d.is_dir() and ((d / "spec.yaml").is_file() or (d / "verif" / "testplan.yaml").is_file()):
                out.append(d)
    return out


def design_rows(design: Path) -> list[dict[str, Any]]:
    """The requirements of a design as the generated REQUIREMENTS.md reads them (spec.yaml, else the test plan), with whether a method is stated."""
    from agent.graph import gendocs as G
    f = G.facts_requirements(design)
    return [{"id": r["id"], "text": r["text"], "modal": r["modal"], "method_stated": r["method"] != "none stated"} for r in f["rows"] if r["text"]]


def run_corpus(root: Path) -> dict[str, Any]:
    designs = []
    allrows: list[dict[str, Any]] = []
    for d in corpus_designs(root):
        try:
            rows = design_rows(d)
        except Exception as e:                                  # noqa: BLE001 (a design whose records do not load is listed, not hidden)
            designs.append({"design": str(d.relative_to(root)), "error": f"{type(e).__name__}: {str(e)[:120]}"})
            continue
        if not rows:
            continue
        res = check_rows(rows)
        for r in res["rows"]:
            r["design"] = str(d.relative_to(root))
        allrows += res["rows"]
        designs.append({"design": str(d.relative_to(root)), "counts": res["counts"]})
    return {"standard": "FDA-REQ-STYLE", "rules_version": yaml.safe_load(RULES_FILE.read_text())["version"], "designs": designs, "rows": allrows, "counts": counts(allrows)}


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="REQ-STYLE findings and EARS patterns of requirements (advisory; no model)")
    ap.add_argument("design", nargs="*")
    ap.add_argument("--corpus", action="store_true", help="every committed design's requirements (designs, arith, showcase, ip_lib)")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--json", help="write the full result here")
    a = ap.parse_args(argv)
    root = Path(a.root)
    if a.corpus:
        res = run_corpus(root)
    else:
        rows = []
        for d in a.design:
            for r in design_rows(Path(d)):
                rows.append({**r, "id": r["id"]})
        res = {"standard": "FDA-REQ-STYLE", **check_rows(rows)}
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    c = res["counts"]
    print(f"{c['requirements']} requirements, {c['with_a_finding']} with a finding ({c['findings']} findings); rows per rule: "
          + ", ".join(f"{k[-2:]}={v}" for k, v in c["rows_per_rule"].items()) + f"; EARS: {c['ears']}")
    if not a.corpus:
        for r in res["rows"]:
            for f in r["findings"]:
                print(f"{f['rule']} {r['id']}: {f['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
