"""``--ask-form choices`` (brief 487): the interview's questions as short questions with choices, eight at most, then a short second round. docs/ask_form.md.

Default ``proposed``: today's form, one question at a time with one proposed answer; nothing here runs. With ``choices`` and somebody to answer (a person or
the simulated customer):

1. A model reads the request, the board's file and the points the Clarifier left open and writes questions about what only the customer can decide. The
   questions our code adds (registers, reset, clocks, crossings, protocol) go through the same form, with the choices written here, but only where the
   request leaves their own subject open (:func:`route`, brief 499). At most :data:`FIRST` are put, the riskiest; those that need thought come first.
2. The answers are read, first against every long question that a short one replaced and every question that was not put, decision by decision (:func:`split`, brief 501):
   what the customer has settled is closed, with his words; the rest stays open. Then at most :data:`SECOND` more questions, what an answer opened first, then
   a decision that is still open, the one he would notice first in front.
3. Everything else takes today's route: the proposed value, recorded as the agent's own. Where an answer made a proposed value wrong, the value that agrees
   with the answers is used.

A question carries as many choices as there are answers (or none: then it is answered in words), at most one marked "most likely" with its reason, and the
page adds "None of these" and "Don't care". Code checks each question; a faulty one goes back once and is then left out. A round is **one** pause of the
run, so a person can go back and change an answer, and a run started again shows the same questions (``<run>/ask_form.json``, outside the design).

The prompts are private (``graph/ask_form/*``). No model decides here whether anything passes."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable

from agent.core.prompts import load as _p
from agent.graph import interview as IV
from flow import safety_points

FIRST, SECOND = 8, 3
MAX_WORDS, HARD_WORDS, MAX_CHOICES, WHY_WORDS = 25, 32, 6, 20
PROMPTS = tuple(f"graph/ask_form/{n}" for n in ("first_system", "second_system", "mend", "customer", "free_note", "parts_system"))
RECORD = "ask_form.json"
PURPOSE = "asker"
NONE_OF_THESE, DONT_CARE = "None of these: write your own", "Don't care"
#: how "Don't care" is recorded. "No preference" is what keeps it out of the statements the specification owes the customer (flow.customer_ledger)
DONT_CARE_ANSWER = "Don't care: I have no preference, any behaviour will do."
OWN_CHARS = 400
RISK = {"high": 0, "medium": 1, "low": 2}
NO_VALUE = "The engineer chooses the simplest value that fits the request."
AT_START = "What holds after power-up or reset"             # one line for all such values (brief 501)


class Unusable(Exception):
    """The question writer gave nothing that can be used; the message is the reason."""


def on(cfg: Any) -> bool:
    return getattr(cfg, "ask_form", "proposed") == "choices"


def missing_prompts() -> str:
    """Why the form cannot be used here ("": it can)."""
    try:
        for name in PROMPTS:
            _p(name)
    except Exception as e:                                       # noqa: BLE001
        return f"--ask-form choices needs its private prompts, which the pinned knowledge commit does not give: {e}"
    return ""


def refusals(cfg: Any) -> list[str]:
    if not on(cfg) or getattr(cfg, "interview", "off") == "off":
        return []                                                # nobody answers: today's route, no prompt is read
    return [w for w in (missing_prompts(),) if w]


# ---- the questions of our own code, with their choices ------------------------------------------------------------------------------
# Each short question still matches the pattern by which the code finds it again (RESET_MODEL_SEEN, MTBF_SEEN ...), so it is not added a second time.
# ``means`` is what the code reads in the taken choice; ``write``: the choice needs the customer's words as well.

def _c(text: str, see: str, means: str = "", write: bool = False) -> dict[str, Any]:
    return {"text": text, "see": see, **({"means": means} if means else {}), **({"write": True} if write else {})}


def _q(ask: str, why: str, choices: list[dict], risk: str = "high", ours: int = 1, demanding: bool = False) -> dict[str, Any]:
    return {"ask": ask, "why": why, "choices": choices, "risk": risk, "ours": ours, "demanding": demanding}


_REPROGRAM = "reset: {model: reprogram}; the design has no reset input"
PROTOCOL_FORMS = {
    "session": _q("Does the sender expect a login before it sends any messages?", "The request does not say how the link is started.", [
        _c("No, messages just arrive", "The design is ready as soon as it is switched on."),
        _c("Yes, a login first", "The design logs in, keeps the link alive and logs out; you give the messages for it.")], "medium"),
    "delimiting": _q("What marks the end of one message: a length, a terminator or the packet?", "Every later field is found from this.", [
        _c("A length at its start", "The first field says how many bytes follow."),
        _c("A fixed size for each type", "The type of a message says how long it is."),
        _c("A special end mark", "A certain byte or pair of bytes ends each message."),
        _c("The end of the packet", "Each packet holds exactly one message.")]),
    "encodings": _q("In which byte order are numbers of several bytes sent?", "A wrong order gives values that look right and are not.", [
        _c("Highest byte first", "Big-endian, usual on networks: 258 is sent as 1, 2."),
        _c("Lowest byte first", "Little-endian, usual on PCs: 258 is sent as 2, 1.")]),
    "largest": _q("What is the largest message the design must accept?", "It sets how much memory is set aside.", [
        _c("Up to 255 bytes", "Small and quick; a longer message is refused and flagged."),
        _c("Up to 1,500 bytes", "One full Ethernet packet.")], "medium"),
    "sequencing": _q("How are the messages numbered?", "Lost and repeated messages are found from the numbers.", [
        _c("Each message has its own number", "The next message is always one higher."),
        _c("Each packet has the number of its first message", "The design counts on from there inside the packet."),
        _c("They are not numbered", "The design cannot tell that a message was lost.")], "medium", 2),
    "gaps": _q("What should happen when a message is missing (a gap)?", "Going on in silence gives wrong results with no sign of it.", [
        _c("Stop and raise a flag", "No more messages are used until your software restarts it."),
        _c("Carry on and count it", "Later messages are used; a counter shows how many were lost."),
        _c("Ask the sender for it again", "Messages wait until the missing one has come.")]),
}
DMA_FORMS = {
    "direction": _q("In which direction does the data move?", "The request does not say it plainly.", [
        _c("Into memory", "A stream arrives and is stored (stream to memory)."),
        _c("Out of memory", "Stored data is sent out as a stream (memory to stream)."),
        _c("From memory to memory", "A block is copied."),
        _c("Both in and out", "Two engines, one for each direction.")]),
    "size": _q("Is the transfer size always the same?", "It decides how the end of a transfer is found.", [
        _c("Yes, set before it starts", "Your software gives the number of bytes."),
        _c("No, the data says when it ends", "The stream marks its last word, and you can read how much came.")], "medium"),
    "port": _q("Which memory should the data use (the memory port)?", "It sets how fast the data can go.", [
        _c("The processor's memory", "Your software reads the data directly."),
        _c("Memory chips wired to the FPGA", "Large and fast, apart from the processor."),
        _c("Memory inside the FPGA", "Small, and the quickest.")], "medium"),
    "completion": _q("How should your software learn of a transfer's completion?", "The request does not say.", [
        _c("An interrupt each time", "The software reacts at once; many small transfers cost it time."),
        _c("One interrupt for a group", "Less work for the software, a little later."),
        _c("It looks at a status word", "No interrupt; the software polls when it wants to know.")], "medium", 2),
    "pressure": _q("When memory is slow for a moment, can the source of the data wait without being dropped?", "It decides how large the buffer must be.", [
        _c("Yes, it can wait", "The source is held for a moment and nothing is lost."),
        _c("No, it keeps coming", "A larger buffer, and a flag if it ever overflows.")]),
    "coherency": _q("Who keeps the processor's cache in step with the memory?", "Without a rule, old data is read with no sign of an error.", [
        _c("My software", "It clears the cache around each transfer; the simplest hardware."),
        _c("The hardware", "Nothing to do in software; a slower or rarer port."),
        _c("The buffers are not cached", "Nothing to do; the processor reads them more slowly.")]),
}
REGISTER_FORM = _q("Must the registers sit at certain addresses?", "The request names an interface that software uses, but no addresses.", [
    _c("No, you choose", "You get a table of names and addresses with the design."),
    _c("Yes, I have a list", "Software already expects certain addresses: write each name and address.", write=True)])
RESET_FORM = _q("Does anything restart the running design, other than reprogramming the FPGA?", "The request names no reset.", [
    _c("No, nothing does", "It starts afresh when it is switched on or loaded, and at no other time.", _REPROGRAM),
    _c("Yes, an input that is 1 to reset", "For example a button; write which one.", "reset: {polarity: active_high, model: reset}", True),
    _c("Yes, an input that is 0 to reset", "For example a reset button that gives 0 when pressed; write which one.", "reset: {polarity: active_low, model: reset}", True)], "medium")
ASYNC_FORM = _q("Should registers inside the design obey an asynchronous reset at once, against the usual advice?", "The request speaks of an asynchronous reset.", [
    _c("No, only the reset input", "The reset may come at any moment; it is taken in safely and everything follows the clock."),
    _c("Yes, inside the design too", "Harder to make reliable. Write CONFIRM ASYNC RESET: the register names - and why.", write=True)])
MTBF_FORM = _q("How rarely may a signal that crosses between two clocks be read wrongly (MTBF)?", "Such a crossing can never be made perfect, only very rare to fail.", [
    _c("Less than once in a billion years", "For each crossing; the usual choice, and it costs almost nothing.", "1e9 years per chain"),
    _c("About once in 100 years", "For the whole design; a little quicker, fit for a trial.", "100 years for the whole design")], "medium")
PULSE_FORM = _q("How close together can two of these short events come?", "An event that crosses between clocks too soon after another can be lost.", [
    _c("Straight after each other, or not known", "Every event is counted, however close; a few more registers.", "unknown"),
    _c("Never closer than a certain time", "A smaller circuit; write the time, for example 200 ns.", write=True)], "medium")
TARGET_FORM = _q("Must this also work outside an FPGA, as portable RTL?", "Some words of the request can mean another kind of chip.", [
    _c("Yes, in any chip", "Plain code with no vendor parts; some FPGA speed is given up.", "portable"),
    _c("No, only in this FPGA", "It uses what this FPGA offers.", "fpga")])
STYLE_FORM = _q("Which reset style should the portable design have?", "Chip libraries differ in what they prefer.", [
    _c("It acts on the clock", "The usual way in FPGAs (synchronous).", "sync"),
    _c("It acts at once, and ends on the clock", "Often preferred for chips.", "async_assert_sync_release")], "medium")


def _clock_form(spec: dict[str, Any]) -> dict[str, Any]:
    names = IV.spec_clock_names(spec)
    who = f"the clocks {names[0]} and {names[1]}" if len(names) == 2 else "all the clocks"
    return _q(f"Do {who} come from the same source?", "Signals between clocks of different sources need protection.", [
        _c("No, each has its own", "Signals between them are protected; always safe.", "asynchronous"),
        _c("Yes, they are made from one clock", "They keep step, so signals can pass straight across.", "related: outputs of one MMCM or PLL"),
        _c("Only one is used at a time", "The design switches between them.", "exclusive: the inputs of a clock mux"),
        *([_c("Some of them do", "Write which.", write=True)] if len(names) > 2 else [])])


def code_form(o: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any] | None:
    """The short form of one of our own open questions; None for any other question."""
    text, default, reason = (str(o.get(k) or "") for k in ("question", "default", "reason"))
    form = next((PROTOCOL_FORMS[q.topic] for q in IV.PROTOCOL_QUESTIONS if q.text == text), None) or next((DMA_FORMS[q.topic] for q in IV.DMA_QUESTIONS if q.text == text), None)
    if form is None:
        form = (RESET_FORM if default in (IV.RESET_MODEL_DEFAULT, IV.RESET_UNCLEAR_DEFAULT) else ASYNC_FORM if default == IV.ASYNC_RESET_DEFAULT else
                MTBF_FORM if text == IV.MTBF_QUESTION else PULSE_FORM if text == IV.PULSE_QUESTION else _clock_form(spec) if reason == IV.CLOCK_RELATION_REASON else
                TARGET_FORM if reason == IV.TARGET_REASON else STYLE_FORM if text == IV.RESET_STYLE_QUESTION else
                REGISTER_FORM if IV.is_register_question(text) else None)
    if form is None:
        return None
    if default == IV.RESET_UNCLEAR_DEFAULT:
        form = {**form, "risk": "high", "why": "The request does not make plain whether there is a reset."}
    return {**json.loads(json.dumps(form)), "by": "code", "place": "", "likely": None, "replaces": [text], "default": default, "reason": reason, "points": []}


# ---- is the subject of one of our own questions still open? (brief 499) ------------------------------------------------------------------
# A question of ours takes one of the eight places only if the request leaves its own subject open. "point": the request speaks of the subject, so the writer, who reads
# the request, judges whether anything of it is still open. "leave": it is settled, or its default is the safe one: no place, the default stands as in today's route.

_SPEAKS = {                                                      # words of a request on a subject, beside those by which the question itself is recognised (``seen``)
    "session": r"\blog(?:s|ged)?[- ](?:in|on)\b",
    "delimiting": r"\b(?:messages?|packets?|frames?|lines?)\b[^.\n]{0,40}\b(?:ends?|ended|preceded|starts?) (?:with|in|by)\b|\bfixed[- ](?:size|length)\b|\bbytes long\b",
    "encodings": r"\b(?:most|least|high\w*|low\w*)[- ](?:significant )?byte first\b",
    "largest": r"\b(?:up to|at most|no (?:more|longer) than|never (?:more|longer) than)\s+[\d,]+\s*(?:-?\s*)(?:bytes?|octets?)\b",
    "gaps": r"\b(?:miss(?:ed|ing)|lost)\b[^.\n]{0,20}\b(?:messages?|packets?)\b",
    "direction": r"\b(?:into|to|from|out of) (?:the )?(?:DDR\d?|DRAM|(?:\w+ )?memory)\b",
    "port": r"\b(?:DDR\d?|DRAM|BRAM|block RAM|PS memory|processor'?s? memory|on-chip memory)\b"}
_NOT = r"(?i)\b(?:not|no|never|neither|nor|without|don'?t|doesn'?t|isn'?t|aren'?t)\b(?!\s+(?:\w+\s+){0,2}(?:sure|know|known|certain|clear|idea)\b)[^.;,\n]{0,60}"
_CLOCKS_RELATED = (r"(?i)\b(?:same|one|common|single|shared?) (?:\w+ )?(?:source|oscillator|crystal|MMCM|PLL|clock generator)\b|\b(?:MMCM|PLL)\b"
                   r"|\bclocks?\b[^.\n]{0,60}\b(?:(?:derived|generated|made|multiplied) from|divided (?:down|by|from))\b"
                   r"|\bclocks\b[^.\n]{0,40}\b(?:in step|in phase|phase[- ]aligned|locked|related|synchronous)\b|\bclock mux\b"
                   r"|\b(?:switch\w*|select\w*|choose\w*) between\b[^.\n]{0,40}\bclocks?\b|\bone (?:clock )?(?:is used )?at a time\b")
_NO_RESET = r"(?i)\b(?:no|without(?: an?| any)?) reset(?:s|\b(?! (?:values?|states?)))|\bnothing (?:resets|restarts)\b"
_PORTABLE = r"(?i)\bportable (?:rtl|ip|block|core|design)\b|\bvendor[\s-](?:neutral|independent|agnostic)\b"
_SYNC_RESET = r"(?i)(?<!a)\bsynchronous(?:ly)? (?:active[- ]\w+ )?reset"
_ADDRESS_ROW = re.compile(r"(?im)^\W*0x[0-9a-f]+\W+[a-z_]\w*|^\W*[a-z_]\w*(?:\s*\([^)\n]*\))?\W+0x[0-9a-f]+\b|\b[a-z_]\w*(?:\s*\([^)\n]*\))? (?:is )?at (?:address )?0x[0-9a-f]+\b")
#: what a question on registers may ask beside their addresses
_MORE_THAN_ADDRESSES = re.compile(r"(?i)\b(?:reset|start\w*|initial|default|power[- ]?(?:up|on))[- ](?:values?|states?|contents?)\b|\b(?:after|at|on) (?:a |the )?(?:reset|power|switch|start)|\bholds?\b|\bun(?:named|listed|used)\b")


def addresses_open(request: str) -> bool:
    """The request has registers (or another interface that software uses) and does not give their addresses. Two names, each paired with an address, give them."""
    return IV.request_needs_register_map(request) and len(_ADDRESS_ROW.findall(request)) < 2


def route(o: dict[str, Any], spec: dict[str, Any], request: str) -> tuple[str, dict[str, Any] | None]:
    """Where an open question goes: ``("put", form)`` our short question takes its place among the eight, ``("both", form)`` it is put and the question stays a point
    as well (it asks more than that), ``("point", None)`` the writer sees it, ``("leave", form)`` nobody is asked and the default stands."""
    form = code_form(o, spec)
    if form is None:
        return "point", None
    text, says = form["replaces"][0], re.sub(_NOT, " ", request)
    for kind in (IV.PROTOCOL_QUESTIONS, IV.DMA_QUESTIONS):
        if topic := next((q for q in kind if q.text == text), None):
            spoken = re.search(topic.seen, request) or re.search("(?i)" + _SPEAKS.get(topic.topic, r"(?!)"), request)
            return ("point", None) if spoken else ("put", form)
    ask = form["ask"]
    if ask == REGISTER_FORM["ask"]:
        if not addresses_open(request):
            return "point", None                                 # it asks something else, for example what a register holds after reset
        if text != IV._p("graph/interview/ensure_register_question_1") and _MORE_THAN_ADDRESSES.search(text):
            return "both", {**form, "replaces": []}
        return "put", form
    if form["reason"] == IV.CLOCK_RELATION_REASON:
        return "put" if re.search(_CLOCKS_RELATED, says) else "leave", form
    if ask == MTBF_FORM["ask"]:
        said = next((x for x in re.split(r"(?<=[.;])\s+|\n", request) if re.search(IV.MTBF_SEEN, x) and IV.parse_mtbf_answer(x)), None)
        return ("leave", {**form, "default": _flat(said)}) if said else ("put", {**form, "spare": True})
    if ask == PULSE_FORM["ask"]:
        return "put", {**form, "spare": True}
    settled = (ask == RESET_FORM["ask"] and form["default"] == IV.RESET_MODEL_DEFAULT and re.search(_NO_RESET, request)
               or ask == ASYNC_FORM["ask"] and not IV.REQUEST_ASYNC_RESET.search(says)                      # only our own specification speaks of one, or the customer does not want it
               or ask == TARGET_FORM["ask"] and re.search(_PORTABLE, says)
               or ask == STYLE_FORM["ask"] and re.search(_SYNC_RESET, says) and not IV.REQUEST_ASYNC_RESET.search(says))
    return "leave" if settled else "put", form


# ---- one question: read, checked, shown, answered ------------------------------------------------------------------------------------
_ADDED = re.compile(r"(?i)^\W*(?:none of (?:these|the above)|something else|other\b.{0,20}|(?:i )?don'?t (?:care|mind)|no preference|not sure)\W*$")
_MARK = re.compile(r"(?i)\s*[(\[]?\s*(?:judged )?(?:the )?most likely\s*[)\]]?\s*$")
_TWO = re.compile(r"(?i)\?\s*\S.*\?|;|[.!]\s+\S|\band\s+(?:if so|what|when|which|how|should|does|do|is|are|who|where|whether)\b")


def _flat(s: Any) -> str:
    return " ".join(str(s or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').split())


def quoted_in(place: str, text: str) -> bool:
    return bool(_flat(place)) and _flat(place).lower() in _flat(text).lower()


def read_question(x: Any, points: int = 0) -> dict[str, Any]:
    """One question of the writer in our own shape. Marks beyond the first are not guessed at: with two "most likely" there is no most likely."""
    x = x if isinstance(x, dict) else {}
    choices, marks = [], []
    for c in x.get("choices") if isinstance(x.get("choices"), list) else []:
        c = c if isinstance(c, dict) else {"text": c}
        text = _flat(c.get("text"))
        if not text or _ADDED.match(text):
            continue
        choices.append(_c(_MARK.sub("", text) or text, _flat(c.get("see"))))
        if c.get("likely") or _MARK.search(text):
            marks.append({"choice": len(choices), "reason": _flat(c.get("reason"))})
    said = x.get("likely")
    marks += [m for m in (said if isinstance(said, list) else [said]) if isinstance(m, dict)]
    good = [m for m in marks if type(m.get("choice")) is int and 1 <= m["choice"] <= len(choices)]
    one = good[0] if len({m["choice"] for m in good}) == 1 else None
    reason = next((_flat(m.get("reason")) for m in good if _flat(m.get("reason"))), "")
    ours = x.get("ours") if type(x.get("ours")) is int and 1 <= x["ours"] <= len(choices) else (one or {}).get("choice") or (1 if choices else 0)
    return {"ask": _flat(x.get("ask")), "place": _flat(x.get("place")), "why": _flat(x.get("why")), "choices": choices,
            "likely": {"choice": one["choice"], "reason": reason} if one and reason else None, "marks_dropped": len(marks) if marks and not (one and reason) else 0,
            "ours": ours, "demanding": x.get("demanding") is True, "risk": x["risk"] if isinstance(x.get("risk"), str) and x["risk"] in RISK else "medium",
            "points": sorted({n for n in x.get("points") or [] if type(n) is int and 1 <= n <= points}) if isinstance(x.get("points"), list) else [],
            **({"opened_by": x["opened_by"]} if type(x.get("opened_by")) is int else {}), "by": "writer"}


def hard_faults(q: dict[str, Any], words: int = HARD_WORDS) -> list[str]:
    """What keeps a question from being put at all."""
    out, n = [], len(q["ask"].split())
    if not q["ask"].endswith("?") or n < 3:
        out.append("it is not a question")
    if n > words:
        out.append(f"it has {n} words; at most {MAX_WORDS}")
    if _TWO.search(q["ask"]):
        out.append("it asks two things, or is more than one sentence")
    if len(q["choices"]) == 1 or len(q["choices"]) > MAX_CHOICES:
        out.append(f"it has {len(q['choices'])} choice(s); give two to {MAX_CHOICES}, or none if they cannot be listed")
    if len({c["text"].lower() for c in q["choices"]}) < len(q["choices"]):
        out.append("two of its choices are the same")
    return out


def faults(q: dict[str, Any], source: str) -> list[str]:
    """Everything the writer is asked to mend, the hard faults first."""
    out = hard_faults(q, MAX_WORDS)
    if q["marks_dropped"] > 1:
        out.append("more than one choice is marked as likely; at most one")
    if any(not c["see"] for c in q["choices"]):
        out.append("a choice does not say what the customer would see")
    if not quoted_in(q["place"], source):
        out.append("place is not copied word for word from the customer's text")
    return out


def answer_text(c: dict[str, Any], words: str = "") -> str:
    """How a taken choice is recorded: its own text and what the customer was told he would see; with his words where the choice asks for them."""
    return f"{c['text']}: {words.strip()}" if c.get("write") and words.strip() else f"{c['text']}: {c['see']}" if c.get("see") else c["text"]


def _means(c: dict[str, Any], words: str = "") -> str | None:
    return "; ".join(x for x in (c.get("means"), words.strip() if c.get("write") else "") if x) or None


def taken(choices: list[dict], pick: Any, words: str) -> tuple[str, int | None, str | None]:
    """(the answer, the number of the choice, what the code reads in it) of a reply that picks a choice or gives words."""
    pick = int(pick) if isinstance(pick, str) and re.fullmatch(r"\d{1,2}", pick.strip()) else pick
    if type(pick) is int and 1 <= pick <= len(choices):
        c, w = choices[pick - 1], "" if words.strip().lower() == IV.NOT_SPECIFIED else words
        return answer_text(c, w), pick, _means(c, w)
    return words, None, None


def for_customer(choices: list[dict]) -> list[dict[str, Any]]:
    return [{"pick": n, "says": c["text"], "you_would_see": c.get("see", ""), **({"asks_you_to_write": True} if c.get("write") else {})} for n, c in enumerate(choices, 1)]


# ---- the writer's calls ----------------------------------------------------------------------------------------------------------------
def _json(text: str, need: str = "questions") -> dict[str, Any]:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        v = json.loads(m.group()) if m else None
    except ValueError:
        v = None
    if not isinstance(v, dict) or not isinstance(v.get(need), list):
        raise Unusable(f"the reply is not JSON with a list of {need}")
    return v


def _rows(v: dict[str, Any], name: str) -> list[dict[str, Any]]:
    return [x for x in v[name] if isinstance(x, dict)] if isinstance(v.get(name), list) else []


def _points(points: list[dict], only: set[int] | None = None) -> str:
    return "\n".join(f"{n}. {_flat(p['question'])} | proposed: {_flat(p['default'])}" for n, p in enumerate(points, 1) if only is None or n in only) or "(none)"


def write(llm: Callable[[str, str], str], system: str, user: str, source: str, most: int, points: int) -> tuple[list[dict], dict, dict]:
    """(questions, the reply, what was mended). An unreadable reply is asked for once more; the faults code finds go back once; a question that still cannot
    be put is left out, and a place that is not the customer's words is blanked."""
    log: dict[str, Any] = {"calls": 1, "faults": [], "left_out": []}
    try:
        raw = llm(system, user)
        v = _json(raw)
    except Unusable:
        log["calls"] += 1
        raw = llm(system, user)
        v = _json(raw)
    qs = [read_question(x, points) for x in v["questions"]]
    first = qs
    bad = [(n, f) for n, q in enumerate(qs, 1) if (f := faults(q, source))]
    if bad:
        log["faults"] = [{"ask": qs[n - 1]["ask"], "faults": f} for n, f in bad]
        log["calls"] += 1
        try:
            v2 = _json(llm(system, f"{user}\n\n{_p('graph/ask_form/mend').strip()}\n\nThe reply:\n{raw}\n\nFaults:\n" + "\n".join(f"- question {n}: {'; '.join(f)}" for n, f in bad)))
            v, qs = {**v, **v2}, [read_question(x, points) for x in v2["questions"]]
        except Unusable:
            log["mend"] = "unreadable"
    out = []
    for q in qs:
        if h := hard_faults(q):
            log["left_out"].append({"ask": q["ask"], "faults": h})
            continue
        if not quoted_in(q["place"], source):
            q["place"] = ""
        out.append(q)
    log["cut"] = max(0, len(out) - most)
    log["unput"] = [_unput(q) for q in [*(q for q in qs if hard_faults(q)), *out[most:]] if q["ask"]]
    if first is not qs:                                           # the mended reply may leave a question out: what it asked is open unless another asks it or it took up a point
        log["unput"] += [_unput(q) for q in first if q["ask"] and not q["points"] and not any(same_question(q["ask"], x["ask"]) or speaks_of({"part": q["ask"], "from": ""}, x["ask"]) for x in qs)]
    return out[:most], v, log


def _unput(q: dict[str, Any]) -> dict[str, Any]:
    """A question of the writer that is not put, as a point like those of the first reading: what it asks is still open (brief 501)."""
    return {"question": q["ask"], "default": _ours(q) or NO_VALUE, "reason": q["why"] or "The request leaves it open.", "risk": q["risk"], "points": q["points"]}


def first_round(llm: Callable[[str, str], str], request: str, board: str, points: list[dict], ours: list[dict]) -> tuple[list[dict], dict]:
    """The first round: the writer's questions and our code's, the riskiest :data:`FIRST` of them, those that need thought first."""
    user = (f"The request:\n{request.strip()}\n\nThe board file:\n{board.strip() or '(none)'}\n\nPoints found open:\n{_points(points)}\n\nAsked in any case:\n"
            + ("\n".join(f"- {q['ask']}" for q in ours) or "(nothing)"))
    qs, _, log = write(llm, _p("graph/ask_form/first_system"), user, request, FIRST, len(points))
    for q in qs:
        q["replaces"] = [points[n - 1]["question"] for n in q["points"]]
    # riskiest first; within a risk, the writer's and ours turn about (each list is in its own order of importance); ours with a safe default only where a place is free
    rank = lambda q: len(RISK) if q.get("spare") else RISK[q["risk"]]                                      # noqa: E731
    ranked = sorted([(r, n, k, q) for k, group in enumerate((qs, ours)) for r in range(len(RISK) + 1) for n, q in enumerate(x for x in group if rank(x) == r)], key=lambda t: t[:3])
    put = [q for *_, q in ranked[:FIRST]]
    log["not_put"] = [q["ask"] for *_, q in ranked[FIRST:]]
    log["unput"] += [_unput(q) for *_, q in ranked[FIRST:] if q["by"] == "writer"]
    hard = [q for q in put if q["demanding"]][:2]
    return hard + [q for q in put if q not in hard], log


def told(q: dict[str, Any], a: dict[str, Any]) -> str:
    """One question with its answer, for the second call."""
    lines = [q["ask"], *(f"   ({n}) {c['text']}: {c.get('see', '')}" for n, c in enumerate(q["choices"], 1))]
    said = ("don't care" if a.get("dont_care") else "no answer" if a.get("status") != "answered" else
            f"choice ({a['pick']}) {a['answer']}" if a.get("pick") else f"none of these; in the customer's own words: {a['answer']}")
    return "\n".join([*lines, f"   Answer: {said}"])


_SMALL = frozenset("a an the this that these those it its is are be was do does did can may must shall should will would how what when which who where whether why long much many and or of in on at to "
                   "for from with by as if then there you your they them after before".split())


def _content(ask: str) -> set[str]:
    return {re.sub(r"(?:ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z0-9_]+", _flat(ask).lower()) if w not in _SMALL}


def same_question(a: str, b: str) -> bool:
    """Two short questions with nearly the same words."""
    x, y = _content(a), _content(b)
    return _flat(a).lower() == _flat(b).lower() or bool(x and y) and len(x & y) >= 0.6 * len(x | y)


# ---- no decision is lost when a long question is made short (brief 501) ---------------------------------------------------------------------
# The model names the decisions in each point and what settles each; code holds the rest: a decision is closed only by words that stand in the answer (or the request) and
# speak of it, or by a short question about it whose own value is listed; what the model leaves out of a point is put back; everything else is listed.

_LINKS = frozenset("whether happen happens get gets got go goes give gives given take takes work works need needs let use used uses using set sets should your our my we us he his also just only same "
                   "any all each every one two more most than so no not yes still while during once again exactly particular value values thing things kind".split())
_AT_START = re.compile(r"(?i)\b(?:after|at|on|following) (?:a |the |every |each )?(?:power|reset|switch|start[- ]?up)|\b(?:reset|start(?:ing|[- ]up)?|initial|power[- ]?(?:up|on)) (?:value|state|content|setting)s?\b")


_CASE = re.compile(r"(?i)\s*(?:if|unless|while|once|after|for example|such as|when(?! (?:do|does|is|are|will|may|can|should|must)\b))\b")


def _says(*texts: Any) -> set[str]:
    return {w for t in texts for w in _content(str(t or "")) if w not in _LINKS and len(w) > 1}


def speaks_of(part: dict[str, Any], *texts: Any, beside: tuple | list = ()) -> bool:
    """Do these texts speak of the decision: do they hold two in five of the words that name it, as the model put it or as the point did, and, with other decisions of the
    same point ``beside`` it, a word that sets it apart from them? A pin and its active level share every other word; that is how a half got lost."""
    have, others = _says(*texts), _says(*beside)
    return any(w and 5 * len(w & have) >= 2 * len(w) and (not w - others or bool((w - others) & have)) for w in (_says(part["part"]), _says(part["from"])))


def left_out(question_: str, parts: list[dict[str, Any]]) -> list[str]:
    """The clauses of a point's question that none of its parts speaks of."""
    have, out = _says(*(x for p in parts for x in (p["from"], p["part"]))), []
    asked = [x for x in re.split(r"(?<=[.?!])\s+", _flat(question_)) if x.endswith("?")] or [_flat(question_)]
    for clause in re.split(r"[,;:()]|\band\b|\bor\b|(?<=\?)", " ".join(asked)):
        if _CASE.match(clause) and not clause.rstrip().endswith("?"):      # it names a case, and what is asked about it follows
            continue
        w = _says(clause)
        if len(w) >= 2 and 2 * len(w & have) < len(w):
            out.append(_flat(clause).rstrip("?"))
    return out


def _part(n: int, x: dict[str, Any], point: dict[str, Any], put: list[dict], answers: list[dict], request: str, others: list[dict]) -> tuple[dict[str, Any], str]:
    """One decision as the model gave it, held against the records: ``(the part, why it was not taken as given)``."""
    p = {"point": n, "from": _flat(x.get("from")), "part": _flat(x.get("part")).rstrip(".?"), "state": "ours", "value": _flat(x.get("value")),
         "notice": x["notice"] if isinstance(x.get("notice"), str) and x["notice"] in RISK else "medium"}
    why = "" if quoted_in(p["from"], point["question"]) else "from is not copied word for word from the point's question"
    if why:
        p["from"] = ""
    if x.get("state") != "answered":
        return p, why
    by, words = x.get("question"), _flat(x.get("words"))
    # with words of its own the answer says something on this decision; with words that settle another decision of the point as well, or with none, it must name what sets this one apart
    same = lambda y: by == y.get("question") and (IV._norm(words) in IV._norm(_flat(y.get("words"))) or IV._norm(_flat(y.get("words"))) in IV._norm(words))      # noqa: E731
    beside = [str(y.get("part")) for y in others] if not words or any(same(y) for y in others) else []
    if type(by) is not int or not 0 <= by <= len(put):
        return p, "question is not the number of a short question"
    if by == 0:
        near = next((s for s in re.split(r"(?<=[.;?!])\s+|\n", request) if quoted_in(words, s)), "")
        if len(words.split()) >= 2 and near and speaks_of(p, near, beside=beside):
            return {**p, "state": "answered", "by": 0, "words": words}, why
        return p, "the words are not in the request, or do not speak of this decision: quote those that do, or it is ours"
    q, a = put[by - 1], answers[by - 1]
    p["by"] = by
    if a.get("status") != "answered":                             # its own line lists the value taken, if it has one; with several points each keeps its own
        return ({**p, "state": "listed"}, why) if len(q["points"]) < 2 and _ours(q) and speaks_of(p, q["ask"], _ours(q), beside=beside) else (p, why)
    said = str(a.get("answer") or "")
    if a.get("dont_care"):
        return ({**p, "state": "answered", "words": said}, why) if speaks_of(p, q["ask"], beside=beside) else (p, "that question does not ask for this decision: it is ours")
    if quoted_in(words, said):
        if speaks_of(p, q["ask"], words, beside=beside):
            return {**p, "state": "answered", "words": words}, why
        p["near"] = q["ask"]                                      # the customer sees which answer the value was read from
    return p, "the words are not in that answer, or do not speak of this decision: quote those that do, or it is ours"


def read_parts(v: dict[str, Any], points: list[dict], put: list[dict], answers: list[dict], request: str) -> tuple[list[dict[str, Any]], list[str]]:
    """``(every decision of every point, the faults)``. A point the reply leaves out is one open decision; so is a clause of its question that no part speaks of."""
    given: dict[int, list[dict]] = {}
    for row in _rows(v, "points"):
        if type(row.get("point")) is int and 1 <= row["point"] <= len(points):
            given.setdefault(row["point"], []).extend(x for x in _rows(row, "parts") if _flat(x.get("part")))
    out, bad = [], []
    for n, point in enumerate(points, 1):
        mine = []
        for k, x in enumerate(rows := given.get(n, [])):
            p, why = _part(n, x, point, put, answers, request, [y for j, y in enumerate(rows) if j != k])
            mine.append(p)
            if why:
                bad.append(f"point {n}, \"{p['part']}\": {why}")
        if not mine:
            bad.append(f"point {n} is missing")
            out.append({"point": n, "from": _flat(point["question"]), "part": _flat(point["question"]).rstrip("?."), "state": "ours", "value": "", "notice": ""})
            continue
        for clause in left_out(point["question"], mine):
            bad.append(f"point {n}: no part takes up \"{clause}\"")
            mine.append({"point": n, "from": clause, "part": clause, "state": "ours", "value": "", "notice": ""})
        if any(p["state"] != "ours" for p in mine):
            bad += [f"point {n}, \"{p['part']}\": it needs a value" for p in mine if p["state"] == "ours" and not p["value"]]
        out += mine
    return out, bad


def split(llm: Callable[[str, str], str], request: str, points: list[dict], put: list[dict], answers: list[dict]) -> tuple[list[dict[str, Any]], dict]:
    """The decisions in the points and what has become of each. Faults go back once; what is still faulty is ours, and listed. Without a usable reply every point stays open whole."""
    log: dict[str, Any] = {"calls": 1, "faults": []}
    system = _p("graph/ask_form/parts_system")
    user = (f"The request:\n{request.strip()}\n\nThe short questions, with the customer's answers:\n" + "\n".join(f"{n}. {told(q, a)}" for n, (q, a) in enumerate(zip(put, answers), 1))
            + f"\n\nPoints:\n{_points(points)}")
    best, bad = read_parts({}, points, put, answers, request)
    try:
        raw = llm(system, user)
        try:
            v = _json(raw, "points")
        except Unusable:
            log["calls"] += 1
            raw = llm(system, user)
            v = _json(raw, "points")
        best, bad = read_parts(v, points, put, answers, request)
        if bad:
            log["calls"], log["faults"] = log["calls"] + 1, bad
            again = read_parts(_json(llm(system, f"{user}\n\n{_p('graph/ask_form/mend').strip()}\n\nThe reply:\n{raw}\n\nFaults:\n" + "\n".join(f"- {b}" for b in bad)), "points"), points, put, answers, request)
            if len(again[1]) <= len(bad):
                best, bad = again
    except Unusable as e:
        log["unusable"] = str(e)
    log["left"] = bad
    return best, log


def rows_of(points: list[dict], parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The lines that list what is still ours: one a point, under its own question when nothing of it is settled, else under the decisions that are left; the values after
    power-up or reset together in one line. ``{"question", "default", "reason", "risk", "replaces", "parts"}``."""
    out, start = [], []
    for n, point in enumerate(points, 1):
        mine = [p for p in parts if p["point"] == n]
        ours = [p for p in mine if p["state"] == "ours"]
        if not IV.is_register_question(point["question"]) and code_form(point, {}) is None:        # those are found again by their words
            start += [(point, p) for p in ours if p["value"] and _AT_START.search(f"{p['part']} | {p['from']}")]
    if len(start) < 2:
        start = []
    grouped = {id(p) for _, p in start}
    for n, point in enumerate(points, 1):
        mine = [p for p in parts if p["point"] == n]
        ours = [p for p in mine if p["state"] == "ours" and id(p) not in grouped]
        if not ours:
            continue
        whole = len(ours) == len(mine)
        near = list(dict.fromkeys(p["near"] for p in ours if p.get("near")))
        reason = "; ".join(f'Read from the answer to "{x}", which does not say it in so many words.' for x in near) or point["reason"]
        text = point["question"] if whole else "; ".join(p["part"] for p in ours)
        given = [p for p in ours if p["value"]]
        each = " ".join(f"{p['part']}: {p['value'].rstrip('.')}." for p in given)
        if len(ours) == 1:
            value = ours[0]["value"] or point["default"]
        elif whole and len(given) < len(ours):                    # the proposal stands, but for what an answer changed
            value = point["default"] + (f" After the answers: {each}" if given else "")
        elif given:                                               # the line's question names the decisions, in this order
            value = " ".join(dict.fromkeys(f"{p['value'].rstrip('.')}." for p in given))
        else:
            value = point["default"]
        out.append({"question": text, "default": value, "reason": reason, "risk": point.get("risk"), "replaces": [] if whole else [point["question"]], "parts": ours})
    if start:
        risks = [x["risk"] for x, _ in start if x.get("risk") in RISK]
        out.append({"question": AT_START, "default": " ".join(f"{p['part']}: {p['value'].rstrip('.')}." for _, p in start), "reason": "The answers leave it open.",
                    "risk": min(risks, key=RISK.get) if risks else None, "replaces": list(dict.fromkeys(x["question"] for x, _ in start)), "parts": [p for _, p in start]})
    return out


def second_round(llm: Callable[[str, str], str], request: str, board: str, points: list[dict], put: list[dict], answers: list[dict], spec: dict[str, Any],
                 remaining: set[int]) -> tuple[list[dict], dict[int, str], dict[str, int], dict]:
    """(questions, values for points, requirements a "don't care" sets free, log). What an answer opened comes first; free places go to decisions still open.
    Left out: a question that names an answer it cannot come from, and one that puts again what was asked (brief 499)."""
    reqs = [r for r in spec.get("requirements") or [] if isinstance(r, dict) and r.get("id")]
    user = (f"The request:\n{request.strip()}\n\nThe board file:\n{board.strip() or '(none)'}\n\nThe questions, with the customer's answers:\n"
            + "\n".join(f"{n}. {told(q, a)}" for n, (q, a) in enumerate(zip(put, answers), 1))
            + f"\n\nPoints found open:\n{_points(points)}\n\nRemaining, not taken up by any question: {', '.join(map(str, sorted(remaining))) or 'none'}\n"
            + "\n".join(f"Question {n} took up: {', '.join(map(str, q['points']))}" for n, q in enumerate(put, 1) if q["points"])
            + "\n\nRequirements written so far:\n" + ("\n".join(f"{r['id']}: {_flat(r.get('text'))}" for r in reqs) or "(none)"))
    source = "\n".join([request, *(str(a.get("answer") or "") for a in answers)])
    qs, v, log = write(llm, _p("graph/ask_form/second_system"), user, source, FIRST, len(points))
    told_us = [a.get("status") == "answered" and not a.get("dont_care") for a in answers]
    opened, still, log["not_opened"], log["asked_before"] = [], [], [], []
    for q in qs:
        by = q.get("opened_by")
        if by is not None and not (1 <= by <= len(put) and told_us[by - 1]):
            log["not_opened"].append(q["ask"])                   # it names an answer that was not given
        elif any(same_question(q["ask"], p["ask"]) or not ok and set(q["points"]) & set(p["points"]) for p, ok in zip(put, told_us) if by is None or not ok):
            log["asked_before"].append(q["ask"])                 # "no answer" and "don't care" are not asked again, nor is what was answered
        else:
            (still if by is None else opened).append(q)
    log["cut"] += max(0, len(opened) + len(still) - SECOND)
    told_notice = [p.get("notice") for p in points]
    still.sort(key=lambda q: min([RISK[told_notice[n - 1]] for n in q["points"] if told_notice[n - 1]] or [RISK[q["risk"]]]))      # brief 501: what the customer would notice first
    log["unput"] += [_unput(q) for q in [*opened, *still][SECOND:]]
    opens = [*opened, *still][:SECOND]
    settle = {s["point"]: _flat(s.get("value")) for s in _rows(v, "settle") if type(s.get("point")) is int and 1 <= s["point"] <= len(points) and _flat(s.get("value"))}
    ids, idle = {str(r["id"]) for r in reqs}, {n for n, a in enumerate(answers, 1) if a.get("dont_care")}
    free = {str(f["requirement"]): f["question"] for f in _rows(v, "free") if str(f.get("requirement")) in ids and type(f.get("question")) is int and f["question"] in idle}
    for q in opens:
        q["points"] = [n for n in q["points"] if n in remaining]
        q["replaces"] = [points[n - 1]["question"] for n in q["points"]]
    return opens, settle, free, log


# ---- a round, as one pause of the run -------------------------------------------------------------------------------------------------
HOW = ("python -m agent resume {run} --reply '{{\"answers\": {{\"1\": 2, \"2\": \"your own words\", \"3\": \"don'\\''t care\"}}}}' "
       "(the number of a choice, your own words, or don't care; questions left out are asked again)")


def payload(run_id: str, no: int, items: list[tuple[int, dict]], total: int, request: str, notes: dict[int, str]) -> dict[str, Any]:
    """What the pause carries: enough for the page and for a person at a terminal."""
    return {"kind": "question", "form": "choices", "id": f"round{no}", "round": no, "question": f"{len(items)} question(s) before the build", "default": "", "reason": "",
            "request": request, "total": total, "how": HOW.format(run=run_id),
            "questions": [{"n": n, "ask": q["ask"], "place": q["place"], "why": q["why"], "likely": q["likely"], **({"note": notes[n]} if n in notes else {}),
                           "choices": [{"text": c["text"], "see": c.get("see", ""), **({"write": True} if c.get("write") else {})} for c in q["choices"]]} for n, q in items]}


def as_text(p: dict[str, Any]) -> str:
    """The round for a person at a terminal."""
    out = []
    for q in p["questions"]:
        out += ["", f"{q['n']}. {q['ask']}", *([f"   You wrote: \"{q['place']}\""] if q["place"] else []), *([f"   Why: {q['why']}"] if q["why"] else [])]
        for n, c in enumerate(q["choices"], 1):
            mark = f"  [most likely: {q['likely']['reason']}]" if q["likely"] and q["likely"]["choice"] == n else ""
            out.append(f"     {n}  {c['text']}: {c['see']}{mark}")
        out.append("     or your own words, or: don't care")
        if q.get("note"):
            out.append(f"   {q['note']}")
    return "\n".join([*out, "", "Answer with:", "  " + p["how"], ""])


def read_reply(reply: Any, items: list[tuple[int, dict]]) -> tuple[dict[int, dict], dict[int, str]]:
    """({number: {pick, words, dont_care}}, {number: why it was not taken}). A reply names questions by number; a single answer is for the first."""
    if isinstance(reply, dict) and isinstance(reply.get("answers"), dict):
        given = reply["answers"]
    else:
        given = {str(items[0][0]): reply.get("answer") if isinstance(reply, dict) else reply}
    got, why = {}, {}
    for n, q in items:
        v = given.get(str(n))
        if v is None:
            continue
        if isinstance(v, dict):
            pick, words, idle = v.get("pick"), str(v.get("words") or ""), v.get("dont_care") is True
        else:
            t = str(v).strip()
            pick, words, idle = (int(t), "", False) if q["choices"] and re.fullmatch(r"\d{1,2}", t) else (None, t, bool(re.fullmatch(r"(?i)(?:i )?don['\u2019]?t (?:care|mind)\.?", t)))
        words = " ".join(words.split())[:OWN_CHARS]
        if idle:
            got[n] = {"dont_care": True}
        elif pick is not None:
            if type(pick) is not int or not 1 <= pick <= len(q["choices"]):
                why[n] = f"There is no choice {pick}."
            elif q["choices"][pick - 1].get("write") and not words:
                why[n] = "That choice needs a few words of yours as well."
            else:
                got[n] = {"pick": pick, "words": words}
        elif words:
            got[n] = {"words": words}
        else:
            why[n] = "The answer was empty."
    return got, why


class Person:
    """A person's reply to one question, as the interview's answerer."""
    name = "human"

    def __init__(self, q: dict[str, Any], a: dict[str, Any], waived: bool = False):
        self.dont_care = bool(a.get("dont_care"))
        self._answer, self.pick, self.means = (DONT_CARE_ANSWER, None, None) if self.dont_care else taken(q["choices"], a.get("pick"), a.get("words") or "")
        if waived:
            self._answer, self.pick, self.means = IV.NOT_SPECIFIED, None, None

    def answer(self, _q: Any) -> tuple[str, None]:
        return self._answer, None


# ---- the record: the same questions when the run starts again --------------------------------------------------------------------------
def load(rt: Any) -> dict[str, Any]:
    try:
        return json.loads((Path(rt.run_dir) / RECORD).read_text())
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _save(rt: Any, rec: dict[str, Any]) -> None:
    f = Path(rt.run_dir) / RECORD
    t = f.with_suffix(".tmp")
    t.write_text(json.dumps(rec, indent=1) + "\n")
    t.replace(f)


def _key(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _board(rt: Any) -> str:
    from agent.core.session import ROOT
    try:
        return (ROOT / "boards" / str(rt.cfg.board) / "board.yaml").read_text()
    except OSError:
        return ""


def _ours(q: dict[str, Any]) -> str:
    """What is built if nobody answers this question; "" when it has no such value."""
    return q.get("default") or (answer_text(q["choices"][q["ours"] - 1]) if q["choices"] and q["ours"] else "")


def question(q: dict[str, Any], qid: str) -> IV.Question:
    return IV.Question(id=qid, text=q["ask"], default=_ours(q) or NO_VALUE,
                       reason=q.get("reason") or q["why"] or "The request leaves it open.", clarifier_risk=q["risk"], choices=q["choices"], replaces=q.get("replaces") or None)


def put_round(rt: Any, iv: IV.Interview, no: int, qs: list[dict], who: Any, request: str, level: str) -> list[dict[str, Any]]:
    """Put a round to the person (one pause, repeated for what the reply left out) or to the simulated customer; the answers, in the order of ``qs``."""
    from agent.graph import requirements as RQ
    objs = [question(q, f"{'ab'[no - 1]}{n}") for n, q in enumerate(qs, 1)]
    if rt.cfg.interview == "on":
        from langgraph.types import interrupt
        got: dict[int, dict] = {}
        notes: dict[int, str] = {}
        ask = [n for n, o in enumerate(objs, 1) if o.text not in iv.kept and iv.lookup(o) is None]
        while left := [n for n in ask if n not in got]:
            items = [(n, qs[n - 1]) for n in left]
            new, notes = read_reply(interrupt(payload(rt.run_id, no, items, len(ask), request, notes)), items)
            got.update(new)
        for n, (q, o) in enumerate(zip(qs, objs), 1):
            if n not in got:                                     # answered before, or a fact of the design package
                iv.ask(o, None)
                continue
            waived = RQ.waiver_from_human(got[n].get("words") or "", o)            # "accept default", typed as an answer
            if waived is not None:
                iv.waivers.append(waived)
            iv.ask(o, Person(q, got[n], waived is not None))
    else:
        for o in objs:
            iv.ask(o, who)
    return [{"answer": o.answer, "status": o.status, "pick": o.pick, "dont_care": o.dont_care, "by": o.by} for o in objs]


def run(rt: Any, iv: IV.Interview, spec: dict[str, Any], opened: list[dict], who: Any, level: str, level_source: str) -> dict[str, Any] | None:
    """Both rounds over the open questions of the specification. Returns ``{"free": {requirement: question}}``, or None when the writer gave nothing usable
    and the interview goes on in today's form."""
    from agent.graph.run import log_routing_event
    md = Path(rt.design) / "spec.md"
    request, board = md.read_text(errors="replace") if md.is_file() else "", _board(rt)
    soft = "loose" if level_source == "default" else level      # a question that was not put cannot have been left unanswered, unless the user asked for that strictness
    from agent.graph.lab_interview import TAG
    taken_up = {t: k for k in iv.kept.values() for t in k.get("replaces") or []}      # a point answered in an earlier visit under the short question's words
    known, ours, settled, points, lab, again, long_ones = [], [], [], [], [], {}, []
    for o in opened:
        o = {**o, "question": str(o.get("question") or ""), "default": str(o.get("default") or ""), "reason": str(o.get("reason") or o.get("default") or "")}
        q = IV.Question(id=f"q{len(known) + 1}", text=o["question"], default=o["default"], reason=o["reason"], clarifier_risk=o.get("risk") if o.get("risk") in RISK else None)
        if q.text in iv.kept or iv.lookup(q) is not None:
            known.append(q)
        elif q.text in taken_up:
            again.setdefault(str(taken_up[q.text]["question"]), []).append(q)
        elif TAG.search(q.text):
            lab.append(q)                                        # its tag is what writes lab.yaml: never reworded, and not one of the eight
        else:
            way, form = route(o, spec, request)
            if form and form["ask"] == REGISTER_FORM["ask"] and rt.cfg.interview == "on" and not IV.spec_read.register_rows(spec):
                way = "point"                                    # a person is asked about addresses only when the design has registers
            if way in ("point", "both"):
                points.append(o)
            elif way == "put" and form["ask"] == REGISTER_FORM["ask"] and o["question"] != IV._p("graph/interview/ensure_register_question_1"):
                long_ones.append(o)                              # it may ask more than our short question does (brief 501)
            if way == "leave":
                settled.append(form)
            elif way != "point" and (twin := next((x for x in ours if x["ask"] == form["ask"]), None)):
                twin["replaces"] += form["replaces"]             # two open questions on one subject are one short question
            elif way != "point":
                ours.append(form)
    rec = load(rt)
    key = _key(request, [o["question"] for o in points], [q["ask"] for q in ours])
    llm = None

    def model(system: str, user: str) -> str:
        nonlocal llm
        llm = llm or getattr(rt, "ask_llm", None) or rt.resolver.text(PURPOSE, label=PURPOSE, claude_log=Path(rt.run_dir) / "claude_code_calls.jsonl")
        return llm(system, user)

    def step(name: str, k: str, make: Callable[[], dict]) -> dict:
        """The stored result of a call, or the call: a run that pauses starts this stage again from its top each time it is answered."""
        if (rec.get(name) or {}).get("key") != k:
            try:
                made = make()
            except Unusable as e:
                made = {"unusable": str(e)}
            rec[name] = {"key": k, **made}
            _save(rt, rec)
            log_routing_event(rt, "ask_form", round=name, **{x: made[x] for x in ("log", "unusable") if x in made}, put=len(made.get("questions") or []))
        return rec[name]

    done = (rec.get("first") or {}).get("key") not in (None, key) and rec.get("finished")
    if done or not (points or ours or settled):                          # the customer has had both rounds: what a later visit opens is settled by us and listed
        one = {"questions": []}
    else:
        def make_first() -> dict:
            qs, log = first_round(model, request, board, points, ours)
            return {"questions": qs, "log": log}
        one = step("first", key, make_first)
        if one.get("unusable"):
            return None
    iv.max_questions = len(known) + len(again) + FIRST + SECOND                # the form has its own limits
    for q in known:
        iv.ask(q, None)
    for text, qs in again.items():                                # the answer stands, and with it the point is closed
        iv.ask(IV.Question(id=qs[0].id, text=text, default=qs[0].default, reason=qs[0].reason), None)
    for q in lab:
        iv.leave_to_us(q, soft)
    put = one["questions"]
    answers = put_round(rt, iv, 1, put, who, request, level) if put else []
    log = one.get("log") or {}
    # what the second round and the list have to account for: the points, the long questions on registers that ours took the place of, and what was written and not put
    points = [*points, *(o for o in long_ones if any(o["question"] in q["replaces"] for q in put)),
              *(x for x in log.get("unput") or [] if not speaks_of({"part": x["question"], "from": ""}, *(points[n - 1]["question"] for n in x["points"])))]
    parts: list[dict[str, Any]] = []
    settle: dict[int, str] = {}
    free: dict[str, str] = {}
    if points and put:
        def make_parts() -> dict:
            got, plog = split(model, request, points, put, answers)
            return {"parts": got, "log": plog}
        parts = json.loads(json.dumps(step("parts", _key(key, answers, [p["question"] for p in points]), make_parts)["parts"]))
    else:
        parts = read_parts({}, points, [], [], request)[0]
    # the second call sees the decisions in place of the points: numbered as they stand, those the customer has settled as taken up
    alone = {n for n in range(1, len(points) + 1) if sum(p["point"] == n for p in parts) == 1}
    items = [{"question": points[p["point"] - 1]["question"] if p["point"] in alone else p["part"], "default": p["value"] or points[p["point"] - 1]["default"], "notice": p["notice"]} for p in parts]
    left = {k for k, p in enumerate(parts, 1) if p["state"] == "ours"}
    if any(a["status"] == "answered" for a in answers):
        def make_second() -> dict:
            asked = [{**q, "points": [k for k, p in enumerate(parts, 1) if p.get("by") == n]} for n, q in enumerate(put, 1)]
            qs, s, f, log2 = second_round(model, request, board, items, asked, answers, spec, left)
            for q in qs:                                          # it closes the long question as well; what is left of that gets its own line
                q["replaces"] = list(dict.fromkeys(points[parts[k - 1]["point"] - 1]["question"] for k in q["points"]))
            return {"questions": qs, "settle": {str(k): v for k, v in s.items()}, "free": {k: put[n - 1]["ask"] for k, n in f.items()}, "log": log2}
        two = step("second", _key(key, answers, items), make_second)
        settle, free = {int(k): v for k, v in (two.get("settle") or {}).items()}, two.get("free") or {}
        risky = {q["ask"] for q in put if safety_points.is_hazard(q["ask"], str(q.get("why") or ""))}
        free = {k: ask for k, ask in free.items() if ask not in risky}                  # brief 493: nothing is set free by a point that can damage the board
        for k, v in settle.items():
            if parts[k - 1]["state"] != "answered":               # what the customer settled stands; a value nobody answered may be changed by an answer to another question
                parts[k - 1].update(state="ours", value=v)
        for q, a in zip(two.get("questions") or [], put_round(rt, iv, 2, two["questions"], who, request, level) if two.get("questions") else []):
            for p in (parts[k - 1] for k in q["points"]):          # closed only by an answer that speaks of it, as in the first round
                beside = [x["part"] for x in parts if x is not p and x["point"] == p["point"]]
                if a["status"] == "answered" and speaks_of(p, q["ask"], "" if a.get("dont_care") else a["answer"], beside=beside):
                    p.update(state="answered", words=a["answer"], round=2)
                elif a["status"] == "answered" and not a.get("dont_care"):         # put for this decision, answered in other words: the line carries the answer
                    p.update(near=q["ask"], value=f'As answered to "{q["ask"]}": {a["answer"].rstrip(".")}. Where that does not settle it: {p["value"] or points[p["point"] - 1]["default"]}')
                elif a["status"] != "answered" and len(q["points"]) < 2 and _ours(q) and speaks_of(p, q["ask"], _ours(q), beside=beside):
                    p.update(state="listed", round=2)
        for x in (two.get("log") or {}).get("unput") or []:       # a new decision that found no place is listed as well
            if not {k for k in x["points"] if k <= len(parts)} & left:
                points = [*points, x]
                parts.append({"point": len(points), "from": x["question"], "part": x["question"].rstrip("?"), "state": "ours", "value": "", "notice": ""})
    for form in [*settled, *(f for f in ours if f["ask"] not in {q["ask"] for q in put})]:
        for text in form["replaces"]:
            iv.leave_to_us(IV.Question(id=f"r{len(iv.questions) + 1}", text=text, default=form["default"], reason=form["reason"]), soft)
    rows = rows_of(points, parts)
    closed = {t for x in rows for t in (x["question"], *x["replaces"])} | {t for q in iv.questions for t in (q.text, *(q.replaces or []))}
    for n, p in enumerate(points, 1):                             # settled by the request itself: it is listed under its own question, with those words
        if p["question"] not in closed:
            mine = [x for x in parts if x["point"] == n]
            rows.append({"question": p["question"], "default": " ".join(dict.fromkeys(f"{(x['value'] or p['default']).rstrip('.')}." for x in mine)), "risk": p.get("risk"), "replaces": [], "parts": [],
                         "reason": "The request says: " + "; ".join(dict.fromkeys(f'"{x["words"]}"' for x in mine if x.get("words")))})
    for x in rows:
        got = iv.leave_to_us(IV.Question(id=f"r{len(iv.questions) + 1}", text=x["question"], default=x["default"], reason=x["reason"],
                                         clarifier_risk=x["risk"] if x["risk"] in RISK else None, replaces=x["replaces"]), soft)
        for p in x["parts"]:
            p.update(state="open" if got.status == "unresolved" else "own choice", line=x["question"])
    own = list(dict.fromkeys([*(rec.get("own") or []), *(q.text for q in iv.questions if q.status == "defaulted")]))
    if rec.get("finished") and own != rec.get("own"):             # what a later visit listed is kept as well
        rec["own"] = own
        _save(rt, rec)
    if not rec.get("finished"):                                   # what became of every decision, and the lines of ours that a later write of spec.yaml must not lose
        rec["ledger"] = [{"question": points[p["point"] - 1]["question"], **{k: p[k] for k in ("part", "state", "by", "words", "line") if p.get(k) not in (None, "")}} for p in parts]
        rec["own"] = own
        log_routing_event(rt, "ask_form_points", **{k.replace(" ", "_"): sum(p["state"] == k for p in parts) for k in ("answered", "listed", "own choice", "open")}, lines=len(rows))
    iv.max_questions = len(iv.questions) + 12                    # what is still asked in today's form (settings to confirm) has today's limit
    if not rec.get("finished"):
        rec["finished"] = True
        _save(rt, rec)
    return {"free": free, "level": soft}


# ---- "Don't care" ------------------------------------------------------------------------------------------------------------------------
def set_free(spec: dict[str, Any], free: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    """The requirements that rest on a point the customer does not care about leave ``requirements`` (what is tested and gated) for ``free_choices``. One that is
    linked to a statement of the customer's (``from``) stays whatever the writer says, and so does the last one."""
    reqs, out = list(spec.get("requirements") or []), []
    for rid, ask in free.items():
        keep = [r for r in reqs if not (isinstance(r, dict) and str(r.get("id")) == rid)]
        gone = next((r for r in reqs if isinstance(r, dict) and str(r.get("id")) == rid), None)
        if gone is None or not keep or gone.get("from"):
            continue
        out.append({"id": rid, "text": gone.get("text"), "question": ask})
        reqs = keep
    return ({**spec, "requirements": reqs, "free_choices": [*(spec.get("free_choices") or []), *out]}, [x["id"] for x in out]) if out else (spec, [])


def keep_free(rt: Any, spec: dict[str, Any]) -> dict[str, Any]:
    """At the clarify gate, after a later write of the specification: a requirement set free does not come back under its old text, unless it is now
    linked to the customer's words."""
    if not on(rt.cfg):
        return spec
    gone = load(rt).get("free") or []
    texts = {_flat(g.get("text")).lower() for g in gone}
    reqs = spec.get("requirements") or []
    keep = [r for r in reqs if not (isinstance(r, dict) and not r.get("from") and _flat(r.get("text")).lower() in texts)]
    if not gone or not keep or (len(keep) == len(reqs) and spec.get("free_choices")):
        return spec
    return {**spec, "requirements": keep, "free_choices": gone}


def own_lines(rt: Any) -> set[str]:
    """The questions whose value this form listed as the agent's own choice (brief 501): :func:`agent.graph.answers_kept.put_back` keeps them in the specification."""
    return set(load(rt).get("own") or []) if on(getattr(rt, "cfg", None)) else set()


def remember_free(rt: Any, spec: dict[str, Any]) -> None:
    rec = load(rt)
    if spec.get("free_choices") and rec.get("free") != spec["free_choices"]:
        _save(rt, {**rec, "free": spec["free_choices"]})


def note(rt: Any, role: str) -> str:
    """What every writing role is told about the points the customer does not care about. "" without one, so a run without the form sends what it sent."""
    if not on(getattr(rt, "cfg", None)) or role not in ("clarify", "model", "tests", "rtl"):
        return ""
    from agent.graph import answers_kept
    asks = [str(r["question"]) for r in answers_kept.load(getattr(rt, "run_dir", None)) if r.get("dont_care")
            and not safety_points.is_hazard(str(r["question"]), str(r.get("default_reason") or ""))]                # brief 493: that one is open, not free
    return _p("graph/ask_form/free_note") + "\n".join(f"- {a}" for a in asks) + "\n" if asks else ""
