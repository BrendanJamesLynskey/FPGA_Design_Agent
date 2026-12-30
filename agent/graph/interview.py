"""The "grill me" spec interview (owner feature, brief 05b).

The clarify stage asks **one question at a time**, each with a proposed default and the reason for it, until
``spec.yaml`` has no unresolved open question. Who answers:

- a human (``--interview on``, interactive): through a LangGraph interrupt; or
- the **spec oracle** (non-interactive runs): it holds a hidden full spec and answers only from it, saying
  ``not specified`` otherwise, in which case the proposed default is taken and marked ``defaulted``;
- nobody (``--interview off``): every question is defaulted.

Every question is recorded (asked / answered / defaulted, by whom), and the record goes into the build note and
``results/f2/``. The asker is the Clarifier sub-agent; this module holds only the bookkeeping and the oracle, so the
rules are tested without a model.
"""

from __future__ import annotations

from agent.core import prompts as _prompts

from agent.core.prompts import load as _p

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol, Sequence

from flow import spec_read

NOT_SPECIFIED = "not specified"
#: brief 472: what the customer is told when its quote is not in its file. Sent once, in the user message, with its first answer and quote.
ASK_AGAIN = ("Your quote is not in the file; copy the exact words of one line that settles this, or say not specified. Do not write your answer again "
             "in new words: the \"answer\" of your reply must be the text of your_answer copied character for character, or not specified. A changed "
             "answer is not taken.")
QUOTE_REFUSED = "customer answered, quote refused"


@dataclass
class Question:
    id: str
    text: str
    default: str
    reason: str
    answer: str | None = None
    status: str = "open"                # open | answered | defaulted | waived | unresolved (brief 210: the last two only at standard and strict)
    by: str | None = None               # human | oracle | default
    evidence: str | None = None         # the oracle's quoted line from the hidden spec
    fact: str | None = None             # brief 174: the board_facts.yaml key that answered it (by == "package")
    risk: str = "medium"                # brief 210: low | medium | high (agent.graph.requirements.classify)
    risk_rule: str = ""                 # the rule (or "clarifier") that set the class
    risk_reason: str = ""
    waiver: dict[str, Any] | None = None    # brief 210: the recorded user decision that let a default stand (who, when, why)
    clarifier_risk: str | None = None   # brief 210: the class the Clarifier set on the open question, if any
    unsettled: str | None = None        # brief 407 (--customer partial): what the customer said its file does not settle; the default stands for it
    quote_refused: bool = False         # brief 472: the customer answered, and no quote of it stood in its file: the default is ours, not "not specified"
    choices: list[dict[str, Any]] | None = None     # brief 487 (--ask-form choices): the offered choices, each {text, see, ...} (agent.graph.ask_form)
    pick: int | None = None             # brief 487: the number of the choice taken
    means: str | None = None            # brief 487: what the taken choice of one of our own questions says to the code ("1e9 years per chain")
    dont_care: bool = False             # brief 487: any behaviour will do: an answer, never asked again, and no check may fail a design for it
    replaces: list[str] | None = None   # brief 487: the open questions of spec.yaml this one was asked in place of


#: brief 487: fields of a question that a record carries only when they are set, so that a run without them reads as before
WHEN_SET = ("unsettled", "quote_refused", "choices", "pick", "means", "dont_care", "replaces")


def _said(q: dict[str, Any]) -> str:
    """What the code reads in an answer: the meaning of a taken choice (brief 487), else the answer as given."""
    return str(q.get("means") or q.get("answer") or "")


class Answerer(Protocol):
    name: str

    def answer(self, q: Question) -> tuple[str, str | None]: ...   # (answer or NOT_SPECIFIED, quoted evidence)


@dataclass
class Interview:
    questions: list[Question] = field(default_factory=list)
    max_questions: int = 12
    facts: list[dict[str, Any]] = field(default_factory=list)   # brief 174: board_facts.yaml rows of a design package
    level: str = "loose"                                         # brief 210: loose | standard | strict (agent.graph.requirements)
    waivers: list[Any] = field(default_factory=list)             # brief 210: agent.graph.requirements.Waiver rows
    kept: dict[str, dict[str, Any]] = field(default_factory=dict)   # brief 440: question text -> the answer the customer has already given (agent.graph.answers_kept)

    def lookup(self, q: Question) -> dict[str, Any] | None:
        """A sourced fact of the design package that answers the question, or None (then the question is asked as before)."""
        from agent.graph.package_facts import fact_for
        return fact_for(q.text, self.facts) if self.facts else None

    def ask(self, q: Question, who: Answerer | None) -> Question:
        """Ask one question. ``who=None`` (interview off) takes the default."""
        if not (q.text.strip() and q.default.strip() and q.reason.strip()):
            raise ValueError("a question needs text, a proposed default and the reason for it")
        from agent.graph import requirements as R
        q.risk, q.risk_rule, q.risk_reason = (k := R.classify(q.text, q.default, q.reason, q.clarifier_risk)).cls, k.rule, k.why
        if (k := self.kept.get(q.text)) is not None:      # brief 440: answered before: the recorded answer stands, nobody is asked again
            q.answer, q.status, q.by, q.waiver, q.unsettled = k.get("answer"), k.get("status"), k.get("by"), k.get("waiver"), k.get("unsettled")
            q.means, q.dont_care, q.pick, q.replaces = k.get("means"), bool(k.get("dont_care")), k.get("pick"), q.replaces or k.get("replaces")
            self.questions.append(q)
            return q
        known = self.lookup(q)
        if known is not None:             # brief 174: a fact with a cited source is not asked again; it does not count against the limit
            from agent.graph.package_facts import answer_text, evidence_text
            q.answer, q.status, q.by, q.fact, q.evidence = answer_text(known), "answered", "package", known["key"], evidence_text(known)
            self.questions.append(q)
            return q
        if len(self.questions) >= self.max_questions and getattr(who, "name", "") != "human":      # brief 388: a person who has answered is not overruled
            # a limit degrades, never crashes the run (a live run died here): the user is not asked, the default is
            # taken, and the record says it was the limit
            q.answer, q.status, q.by = q.default, "defaulted", "limit"
        elif who is None:
            q.answer, q.status, q.by = q.default, "defaulted", "default"
        else:
            a, ev = who.answer(q)
            if a.strip().lower() == NOT_SPECIFIED:
                q.answer, q.status, q.by, q.evidence = q.default, "defaulted", who.name, None
                q.quote_refused = bool(getattr(who, "refused", False))
            else:
                q.answer, q.status, q.by, q.evidence = a, "answered", who.name, ev
                q.unsettled = getattr(who, "unsettled", None)
                if q.choices is not None:         # brief 487
                    q.pick, q.means, q.dont_care = getattr(who, "pick", None), getattr(who, "means", None), bool(getattr(who, "dont_care", False))
        R.apply_policy(q, self.level, self.waivers)     # brief 210: at standard and strict a default may not stand for a question that must be resolved
        self.questions.append(q)
        return q

    def leave_to_us(self, q: Question, level: str | None = None) -> Question:
        """Brief 487: a question that is not put to anyone. A package fact or an answer already given settles it; else the default is taken, as when the limit
        is reached. ``level``: the strictness for this one question."""
        was, limit = self.level, self.max_questions
        self.level, self.max_questions = level or was, 0
        try:
            return self.ask(q, None)
        finally:
            self.level, self.max_questions = was, limit

    def unresolved(self) -> list[Question]:
        """Brief 210: the questions the level does not let a default settle, and no waiver covers."""
        return [q for q in self.questions if q.status == "unresolved"]

    def summary(self) -> dict[str, Any]:
        return {"asked": len(self.questions),
                "answered": sum(q.status == "answered" for q in self.questions),
                "defaulted": sum(q.status == "defaulted" for q in self.questions),
                "waived": sum(q.status == "waived" for q in self.questions),
                "unresolved": sum(q.status == "unresolved" for q in self.questions),
                "level": self.level,
                **({"quote_refused": lost} if (lost := [q.text for q in self.questions if q.quote_refused]) else {}),     # brief 472
                "questions": [{k: v for k, v in asdict(q).items() if k not in WHEN_SET or v} for q in self.questions]}   # briefs 407, 472: only when set

    def resolve_into(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Write the answers into spec.yaml: each question goes to ``resolved_questions`` with its answer and
        who gave it; ``open_questions`` keeps only questions never asked."""
        asked = {t for q in self.questions if q.status != "unresolved" for t in (q.text, *(q.replaces or ()))}     # an unresolved question stays open in spec.yaml
        spec = dict(spec)
        spec["open_questions"] = [o for o in spec.get("open_questions") or [] if o.get("question") not in asked]
        still = {o.get("question") for o in spec["open_questions"]}                       # brief 501: what the short form left open (elsewhere ``replaces`` is None)
        spec["open_questions"] += [{"question": q.text, "default": q.default, "reason": q.reason, "risk": q.risk} for q in self.questions
                                   if q.status == "unresolved" and q.replaces is not None and q.text not in still and not still & set(q.replaces)]
        spec["resolved_questions"] = [*(spec.get("resolved_questions") or []),
                                      *({"question": q.text, "answer": q.answer, "status": q.status, "by": q.by,
                                         "default_reason": q.reason, "risk": q.risk,
                                         **({"unsettled": q.unsettled, "default": q.default} if q.unsettled else {}),
                                         **({"quote_refused": True} if q.quote_refused else {}),
                                         **({"means": q.means} if q.means else {}), **({"dont_care": True} if q.dont_care else {}), **({"pick": q.pick} if q.pick else {}),
                                         **({"replaces": q.replaces} if q.replaces else {}),
                                         **({"waiver": q.waiver} if q.waiver else {})}
                                        for q in self.questions if q.status != "unresolved")]
        return spec


def merge_summaries(prev: dict[str, Any] | None, new: dict[str, Any]) -> dict[str, Any]:
    """07a2 fix 3: the clarify gate can run the interview more than once (the first visit fails on something else, the
    second finds every question already resolved in spec.yaml and asks none). The run summary must count the questions
    of every visit, so the later, empty summary must not replace the earlier one. Questions are kept in order, once
    each (by text)."""
    qs = [*(prev or {}).get("questions", [])]
    for q in new.get("questions", []):
        if q.get("text") not in {x.get("text") for x in qs}:
            qs.append(q)
    return {"asked": len(qs), "answered": sum(q.get("status") == "answered" for q in qs),
            "defaulted": sum(q.get("status") == "defaulted" for q in qs), "waived": sum(q.get("status") == "waived" for q in qs),
            "unresolved": sum(q.get("status") == "unresolved" for q in qs), "level": new.get("level") or (prev or {}).get("level"), "questions": qs,
            **({"quote_refused": lost} if (lost := [q.get("text") for q in qs if q.get("quote_refused")]) else {}),     # brief 472
            **{k: new[k] for k in ("level_source", "waiver_problems", "requirements_stop") if k in new}}


def open_questions(spec: dict[str, Any] | None) -> list[str]:
    return [o.get("question", "") for o in (spec or {}).get("open_questions") or []]


def render_register_map(text: str) -> str:
    """07a2-prep: the hidden spec's ``registers.map`` as plain lines, one per register ("Y: offset 0x08, RO, reset 0: [7:0]
    limited answer"). The YAML flow mappings of the file are hard to quote verbatim, so a question like "which offset is the
    result register?" was answered "not specified" when the quote did not match. The lines are appended to the oracle's text,
    so the oracle can answer register-map questions and quote a line that is really there. "" when there is no map."""
    import yaml
    try:
        spec = yaml.safe_load(text)
    except yaml.YAMLError:
        return ""
    regs = (spec.get("registers") if isinstance(spec, dict) else None) or {}
    rows = [r for r in (regs.get("map") or []) if isinstance(r, dict) and "name" in r and "offset" in r] if isinstance(regs, dict) else []
    if not rows:
        return ""
    def off(v: Any) -> str:
        return f"0x{v:02X}" if isinstance(v, int) else str(v)
    lines = [f"{r['name']}: offset {off(r['offset'])}, {r.get('access', '?')}, reset {r.get('reset', 0)}: {r.get('bits', '')}"
             for r in rows]
    extra = [f"{k}: {v}" for k, v in regs.items() if k not in ("map",) and isinstance(v, (str, int))]
    return "\n".join([_p("graph/interview/render_register_map_1"), *lines, *extra])


REG_TOPIC = re.compile(r"(?is)\b(?:registers?|regs?)\b.{0,80}\b(?:map|offsets?|address(?:es|ing)?|layout)\b"
                       r"|\b(?:offsets?|address(?:es|ing)?)\b.{0,80}\bregisters?\b|\bregister\s+map\b")
REQUEST_REGS = re.compile(r"(?i)\b(?:registers?|regs?|shell|usb[- ]?uart|uart|read(?:ing)?[ -]?back|host\s+(?:interface|bus|port)"
                          r"|command\s+set|axi\w*|apb|wishbone|bus|address(?:es)?)\b")      # 07a2 fix 7: any host-visible interface
REQUEST_OFFSETS = re.compile(r"(?i)\b(?:offsets?)\b|\|\s*(?:0x)?[0-9a-f]+\s*\|")


def is_register_question(text: str) -> bool:
    """07a2 fix 1: a question about register addressing, offsets or the register map."""
    return bool(REG_TOPIC.search(text or ""))


def request_needs_register_map(request: str) -> bool:
    """07a2 fix 1 + fix 6: the request names registers, the shell or the UART host interface but gives no offsets. Only the
    word "offset" or a table row "| 0x.. |" counts as giving them: a hex constant (an LFSR seed, an I2C
    address) is not a register offset (fix 6: three dev specs with such constants were exempted by the old test)."""
    return bool(REQUEST_REGS.search(request or "")) and not REQUEST_OFFSETS.search(request or "")


def proposed_register_default(spec: dict[str, Any]) -> str:
    """The Clarifier's own register map as the default of the question: "NAME: offset 0xNN, ACC, reset R" lines
    (the form ``answer_register_rows`` reads), or a plain sentence when the spec has none."""
    rows = []
    for r in spec_read.register_rows(spec):
        if r.get("name") is not None and r.get("offset") is not None:
            off = _offset_int(r["offset"])
            rows.append(f"{r['name']}: offset {('0x%02X' % off) if off is not None else r['offset']}, "
                        f"{str(r.get('access', 'RW')).upper()}, reset {r.get('reset', 0)}")
    return "; ".join(rows) if rows else _p("graph/interview/proposed_register_default_1")


def ensure_register_question(request: str, spec: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """07a2 fix 7 (1): the harness asks for the register map itself. Whenever the request has a host-visible interface (UART
    command set, bus, "register", "address") and does not give the map, the spec gets an open question asking for it, unless
    the Clarifier already asked one (open or resolved). Softmax run 2 and c14 tiny CNN: the model left the question out,
    so the oracle was never asked and the role's own map reached the hidden bench. Returns (spec, added)."""
    if not request_needs_register_map(request):
        return spec, False
    qs = [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
    if any(isinstance(q, dict) and is_register_question(str(q.get("question", ""))) for q in qs):
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []), {
        "question": _p("graph/interview/ensure_register_question_1"),
        "default": proposed_register_default(spec),
        "reason": _p("graph/interview/ensure_register_question_2")}]
    return spec, True


# ---- brief 190 (item 10): the new-protocol intake -------------------------------------------------------------------------------------------
# A request for a block that speaks an exchange or messaging protocol (a market-data feed, an order-entry session, a framed binary protocol)
# gets six standing questions the Clarifier may not have asked: how a session is set up, how messages are delimited, how each field is encoded,
# the largest message, how sequence numbers behave and how a gap is recovered. Each carries a default and the reason for it, so an interview
# that is off or an oracle that does not know still produces a documented choice. The list is ours, written for this agent; the idea of asking
# for these six things first, and building the golden model and byte map before any RTL, is from Edwards 2026, ch 7. The question text is
# in this public file, not in the pinned private prompts (the register-map question is a private prompt); it names no protocol by brand.
REQUEST_PROTOCOL = re.compile(
    r"(?i:\b(?:wire[- ]format|message[- ](?:format|feed|types?|set)|binary[- ](?:feed|protocol|messages?)|market[- ]data|feed[- ]handler|"
    r"order[- ]entry|(?:stock|trading|exchange)[- ](?:feed|protocol|messages?|venue)|datagrams?|MoldUDP\w*|SoupBinTCP|sequence[- ]numbers?)\b)"
    r"|\b(?:ITCH|OUCH|FIX|SBE)\b")           # the acronyms are matched in capitals only: the word "fix" is not a protocol
# a bare "protocol" or "framing" is not enough: a request for an SPI or UART block would get questions that do not apply


@dataclass(frozen=True)
class ProtocolQuestion:
    topic: str            # session | delimiting | encodings | largest | sequencing | gaps
    seen: str             # regex: an existing question on this topic means it is not asked again
    text: str
    default: str
    reason: str


PROTOCOL_QUESTIONS: tuple[ProtocolQuestion, ...] = (
    ProtocolQuestion(
        "session", r"(?i)\b(?:sessions?|log(?:in|on|out)|heartbeats?|keep-?alive|reconnect)",
        "How is a session set up, kept alive and ended: is there a login, an identity, heartbeats, a logout, and what happens on a reconnect?",
        "One session for the whole run, already established before the first message; no login or logout message is modelled; heartbeats are "
        "accepted and ignored; a reconnect is a reset of the block.",
        "The smallest model that can be checked end to end. A session state machine is built only when the spec states one, because every state "
        "added is a path the golden model and the testbench must also cover."),
    ProtocolQuestion(
        "delimiting", r"(?i)\b(?:delimit\w*|length[- ]prefix\w*|message length|terminator|packet boundar\w*|span\w* (?:two )?packets?)",
        "How is one message separated from the next: a length prefix, a fixed size per message type, a terminator or a packet boundary? May "
        "several messages share a packet, and may one message span two packets?",
        "Each message starts with a length field that gives the bytes after it; several messages may share a packet; no message spans two packets.",
        "Delimiting decides where every later field is found. Messages that straddle the datapath word, or share a packet, are where decoders go "
        "wrong, so the choice is fixed in writing before the byte map is."),
    ProtocolQuestion(
        "encodings", r"(?i)\b(?:endian\w*|byte[- ]order|encod\w+|field widths?|fixed[- ]point|space[- ]padded|signedness)",
        "For every field: its width, byte order, signedness and encoding (binary integer, fixed-point with a stated scale, text padded with spaces "
        "on the left or right, or a flag bit)?",
        "Binary fields are big-endian and unsigned; prices are integers with the decimal scale the spec states; text is left-justified and padded "
        "with spaces; every field is listed in a byte map (name, offset, length, encoding) before any RTL is written.",
        "Network byte order is the usual choice for these protocols, but it has to be confirmed field by field: a wrong order or scale shows up "
        "only as plausible-looking wrong values. The byte map is the one table the golden model, the decoder and the test stimulus all read."),
    ProtocolQuestion(
        "largest", r"(?i)\b(?:largest|maximum|max\.?) (?:message|packet|frame|payload)|\bMTU\b",
        "What is the largest message in bytes, and the largest packet or frame the block must accept?",
        "The largest message in the spec's own message table; if the spec gives none, a packet of at most 1,500 bytes of payload and a message "
        "of at most 255 bytes.",
        "It sets the buffer depth, the datapath width and the number of clocks a message can take, so it is a design input and not a detail "
        "found during test."),
    ProtocolQuestion(
        "sequencing", r"(?i)\bsequenc\w*|\bnumbered\b",
        "How are messages numbered: per message or per packet, starting at what value, wrapping or not, and shared across sessions or not?",
        "The packet header carries the sequence number of its first message; the next packet's number is that value plus the message count; "
        "numbering starts at 1 and does not wrap during a run; one counter per session.",
        "Gap and duplicate detection are arithmetic on these numbers, so the counting rule has to be exact. A per-packet and a per-message "
        "convention differ by the message count and look alike on a short test."),
    ProtocolQuestion(
        "gaps", r"(?i)\b(?:gaps?|retransmi\w+|re-?request\w*|duplicates?|overlap\w*|recover\w*)",
        "What must the block do on a gap, a duplicate or an overlap: drop, request a retransmission, or continue and flag it?",
        "Drop duplicates and the repeated part of an overlap and count them; on a gap stop applying messages, raise a flag and count it until "
        "software re-synchronises; no retransmission request is made in hardware.",
        "A silently applied gap makes downstream state wrong with no sign of it. Stopping and flagging is safe and observable, and the counters "
        "make each case testable."),
)


# ---- brief 241: the data-movement (DMA) intake -----------------------------------------------------------------------------------------------
# A request that moves blocks of data between memory and a stream (a DMA, a scatter-gather ring, a capture into DDR, a frame buffer) gets six
# standing questions the Clarifier may not have asked. Each has a default and the reason for it, so an interview that is off or an oracle that does
# not know still records a documented choice. The list is ours; the background is the KB skills `dma-engine-selection` and
# `dma-coherency-and-driver-contract` and AMD's AXI DMA (PG021), AXI CDMA (PG034) and the Zynq TRMs (UG585, UG1085).
REQUEST_DMA = re.compile(
    r"(?i:\bDMA\b|scatter[- ]gather|descriptor[s]? ring|ring buffer|frame[- ]?buffers?|burst(?:s)? (?:to|from) (?:DDR|DRAM|memory)|"
    r"(?:capture|stream|write|read)\w* (?:\w+ ){0,4}(?:into|to|from) (?:the )?(?:DDR|DRAM|PS memory|system memory)|\bAXI (?:CDMA|VDMA|MCDMA|DMA)\b)")


@dataclass(frozen=True)
class DmaQuestion:
    topic: str            # direction | size | port | completion | pressure | coherency
    seen: str             # regex: an existing question on this topic means it is not asked again
    text: str
    default: str
    reason: str


DMA_QUESTIONS: tuple[DmaQuestion, ...] = (
    DmaQuestion(
        "direction", r"(?i)\b(?:memory to stream|stream to memory|MM2S|S2MM|direction|who owns|buffer ownership)",
        "Which way does the data move (memory to stream, stream to memory, or memory to memory), and who owns a buffer at each moment: when may software "
        "write it, when may the hardware, and what tells each side the hand-over has happened?",
        "One direction per engine. Software owns a buffer until it publishes the descriptor (the head index), the hardware owns it until the descriptor's "
        "status word shows DONE and the tail index has passed it, and software does not touch it in between.",
        "A buffer written by both sides at once, or read before the hand-over, is the commonest DMA bug and nothing in the protocol checks it, so the contract is "
        "fixed in writing before any RTL."),
    DmaQuestion(
        "size", r"(?i)\b(?:transfer size|packet length|frame size|fixed (?:size|length)|unknown length|bytes per (?:transfer|frame|packet)|tlast)",
        "How large is one transfer, is it fixed or of unknown length (does the stream carry tlast to end it), and how often does one happen?",
        "A fixed length known to software before the transfer, a whole number of memory-bus beats, one transfer at least every few thousand clocks; the stream's "
        "tlast is not used to end a buffer.",
        "Size and rate decide whether a descriptor ring is worth its overhead, whether a plain register-driven engine is enough, and whether the engine must "
        "end a buffer on tlast (which needs a received-length report)."),
    DmaQuestion(
        "port", r"(?i)\b(?:HP[0-3]|HPC|ACP|S_AXI_HP|memory port|PS port|DDR controller|MIG|data width|bandwidth|MB/s|GB/s)",
        "Which memory does it reach (PS DDR through which PS port, a MIG-driven DDR or on-chip RAM), and what sustained bandwidth and worst-case latency "
        "must it meet?",
        "The memory the request names, at its bus's full width (PS DDR, on a device that has one: through a high-performance (HP) port), with the bandwidth the stream needs plus 25 percent; no latency bound "
        "beyond finishing before the next transfer starts.",
        "The port fixes the data width, the burst limit (16 beats on a Zynq-7000 PS port, 256 on UltraScale+), whether the caches are snooped and the "
        "ceiling the engine can reach; a bandwidth figure with no port is not a requirement."),
    DmaQuestion(
        "completion", r"(?i)\b(?:interrupt|coalesc\w*|polling|poll\b|doorbell|completion)",
        "How does software learn a transfer has finished: an interrupt per transfer, a coalesced interrupt, or polling a status word, and what is the longest "
        "it may wait?",
        "One interrupt per drained ring, or every N completions, with the status word in each descriptor as the source of truth; software may also poll "
        "the tail index.",
        "An interrupt per small transfer can cost the processor more than the copy, while a coalesced one adds latency; the choice sets the interrupt "
        "threshold and whether the engine needs an idle-flush rule."),
    DmaQuestion(
        "pressure", r"(?i)\b(?:back[- ]?pressure|overrun|underrun|stall|drop\w*|lossless|FIFO depth|sink (?:is )?not ready|source (?:is )?not ready)",
        "What happens when the other side stalls: may the stream source be held off (tready low) without losing data, or does it arrive at a fixed rate that "
        "cannot wait, and what must happen if memory is slow or answers an error?",
        "The stream is held off with tready (no data is lost); a memory error is recorded in the descriptor's status word and the engine goes on, "
        "while a failed descriptor fetch halts it until software clears the error.",
        "A source that cannot wait (an ADC, a video input) needs a buffer deep enough to cover the worst memory stall and an overrun flag; one that can wait "
        "needs only the handshake, and the two designs differ."),
    DmaQuestion(
        "coherency", r"(?i)\b(?:cache|coheren\w*|flush|invalidate|clean\b|snoop\w*|software cache)",
        "If the buffers are in PS memory, who keeps the processors' caches consistent with what the PL reads and writes: software cleans and invalidates "
        "around each transfer, a coherent port does it, or the buffers are uncached?",
        "If they are in PS memory: software cleans (flushes) a buffer before the PL reads it and invalidates it after the PL writes it, on a non-coherent HP port; the contract is "
        "written in spec.yaml as dma.cache_contract.",
        "Without a stated contract the PL reads stale data or the processor reads stale cache lines, with no error anywhere; the `dma_coherency` check "
        "flags a non-coherent port with no contract."),
)


def request_is_dma(request: str) -> bool:
    """The request moves blocks of data between memory and a stream (a DMA, a ring of descriptors, a capture into DDR, a frame buffer)."""
    return bool(REQUEST_DMA.search(request or ""))


def ensure_dma_questions(request: str, spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Brief 241: for a data-movement request, add the six DMA intake questions the spec does not already ask (open or resolved), each with its default and
    reason, to ``open_questions``. Returns (spec, topics added). Any other request, or a spec that has asked all six, is returned unchanged. The Interview's
    question limit (12) still applies: later questions are defaulted by the limit and the record says so."""
    if not request_is_dma(request):
        return spec, []
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    add = [q for q in DMA_QUESTIONS if not re.search(q.seen, asked)]
    if not add:
        return spec, []
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              *({"question": q.text, "default": q.default, "reason": q.reason} for q in add)]
    return spec, [q.topic for q in add]


RESET_MODEL_SEEN = r"(?i)\breset model\b|\breprogram\w*|\breconfigur\w*"
RESET_MODEL_QUESTION = ("This design has no reset input. Is every reset a reconfiguration of the FPGA (the device is reprogrammed, so every register "
                        "starts from its initial value), or does something restart the running design (then it needs a reset input)?")
RESET_MODEL_DEFAULT = ("Every reset is a reconfiguration of the FPGA (reset model: reprogram): registers get initial values, control state "
                       "included, and the design has no reset input. Record it in spec.yaml as reset: {model: reprogram}; a design that restarts while it runs "
                       "is reset: {model: reset} with a reset port.")
RESET_MODEL_REASON = ("With no reset input, a register can start only from its initial value, which the FPGA loads at configuration (owner, "
                      "2026-11-26: particularly useful for designs whose every reset reprograms the device). A design that must restart while "
                      "running needs a reset input and resets its control state; the two models are checked by different rules (STD-INIT-02).")


#: brief 413: put when the spec does not settle whether there is a reset input; ``{why}`` is a clause that is true of this spec
RESET_UNCLEAR_QUESTION = ("{why}. Does an input reset the running design (then which port, and is it active low or active high), or is every reset a "
                          "reconfiguration of the FPGA (the device is reprogrammed, so every register starts from its initial value)?")
RESET_UNCLEAR_DEFAULT = ("Not settled: this default does not say that the design has no reset input. A reset input the request asks for stays, recorded in spec.yaml as "
                         "reset: {port: <its port>, polarity: active_low or active_high, model: reset}. Only when the request asks for none is every reset a "
                         "reconfiguration of the FPGA, recorded as reset: {model: reprogram}.")
RESET_UNCLEAR_REASON = ("A reset input restarts the running design and resets its control state; without one a register can start only from its initial value, which "
                        "the FPGA loads at configuration. The two models are checked by different rules (STD-INIT-02), so the spec states which it is.")


def ensure_reset_model_question(spec: dict[str, Any], request: str = "") -> tuple[dict[str, Any], bool]:
    """Brief 231 (owner, 2026-11-26): a spec with no reset input gets the reset-model question (reset or reprogram), with its default and
    reason, unless the spec already states the model (``reset.model``) or asked it. Returns (spec, whether it was added).
    Brief 413: "no reset input" is said only when the spec has none and ``request`` names none (:func:`flow.spec_read.reset`). When the two leave it
    open, the question says what they do say, and its default claims nothing about the design."""
    r = spec_read.reset(spec, request)
    if r.state == "input" or r.model:
        return spec, False
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    if re.search(RESET_MODEL_SEEN, asked):
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              {"question": RESET_MODEL_QUESTION, "default": RESET_MODEL_DEFAULT, "reason": RESET_MODEL_REASON} if r.state == "none" else
                              {"question": RESET_UNCLEAR_QUESTION.format(why=r.why), "default": RESET_UNCLEAR_DEFAULT, "reason": RESET_UNCLEAR_REASON}]
    return spec, True


REQUEST_ASYNC_RESET = re.compile(r"(?i)\basync(?:hronous)?(?:ly)?[\s-]*(?:(?:active[\s-]*(?:low|high)|negative|positive)[\s-]*)?reset\b|\breset\b[^.\n]{0,30}\basynchronous|\bnegedge\s+rst|\bposedge\s+rst|\barst\w*")
ASYNC_RESET_SEEN = r"(?i)\basync(hronous)?\b.{0,40}\breset\b|\breset\b.{0,40}\basync(hronous)?\b"
ASYNC_RESET_CONFIRM = re.compile(r"(?is)\bconfirm(?:ed|s)?\b.{0,60}?\basync(?:hronous)?\b.{0,25}?\breset\b")
ASYNC_RESET_QUESTION = ("The request or the spec speaks of an asynchronous reset (\"{words}\"). If that means the design's own registers, it is not done by default: AMD recommends synchronous resets "
                        "(UG949), an asynchronous reset costs timing closure (a recovery/removal check on every register and a reset tree that must be timed), and it "
                        "overrides our standard (gate STD-RST-01). A reset that arrives asynchronously from the board (a button, a PS reset, an external chip) is "
                        "fine: it is synchronised at the boundary and every register inside uses a synchronous reset. Do you want asynchronous resets on internal "
                        "registers anyway? Only an emphatic answer counts: write 'CONFIRM ASYNC RESET: <register names> - <why>'.")
ASYNC_RESET_DEFAULT = ("No. Every register inside uses a synchronous reset; a reset input that is asynchronous to the clock is taken through a reset "
                       "synchroniser at the top boundary (spec.yaml reset.asynchronous_input: true).")
ASYNC_RESET_REASON = ("House rule, owner 2026-11-27: a wording in the request alone is not accepted. The confirmation is recorded verbatim in spec.yaml "
                      "(reset.async_waivers) as the waiver of STD-RST-01 for the named registers.")


def _words(m: re.Match) -> str:
    """The words a pattern matched, for a question that quotes them instead of stating what they mean (brief 413)."""
    return " ".join(m.group(0).replace('"', "'").split())


def ensure_async_reset_question(request: str, spec: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Brief 246 (house rule 2026-11-27): a request (or spec) that wants an asynchronous reset on internal registers gets ONE plain question with the
    cost stated and the synchronous default, unless the spec already asked it or records a waiver. Returns (spec, whether it was added)."""
    text = (request or "") + " \n " + " ".join(str(v) for v in (spec.get("summary"), spec.get("reset")) if v)
    said = REQUEST_ASYNC_RESET.search(text)
    if not said:
        return spec, False
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    if re.search(ASYNC_RESET_SEEN, asked) or (isinstance(spec.get("reset"), dict) and spec["reset"].get("async_waivers")):
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              {"question": ASYNC_RESET_QUESTION.format(words=_words(said)), "default": ASYNC_RESET_DEFAULT, "reason": ASYNC_RESET_REASON}]
    return spec, True


def apply_async_reset_answer(spec: dict[str, Any]) -> dict[str, Any]:
    """Record an emphatic confirmation as the STD-RST-01 waiver: a resolved async-reset question whose answer reads 'CONFIRM ASYNC RESET: regs - why'
    (given by a person, never defaulted) becomes ``reset.async_waivers: [{registers, confirmation, by, rule}]``, the answer kept verbatim. Any other
    answer (including the default) records nothing, so the synchronous rule stands."""
    out = [w for w in ((spec.get("reset") or {}).get("async_waivers") or []) if isinstance(w, dict)] if isinstance(spec.get("reset"), dict) else []
    for q in spec.get("resolved_questions") or []:
        if not isinstance(q, dict) or not re.search(ASYNC_RESET_SEEN, str(q.get("question", ""))):
            continue
        ans, said = str(q.get("answer") or ""), _said(q)
        if q.get("status") != "answered" or q.get("by") in ("default", "oracle") or not ASYNC_RESET_CONFIRM.search(said):
            continue
        tail = re.split(r"(?i)confirm(?:ed|s)?[^:]*:", said, maxsplit=1)
        names = re.split(r"\s+-+\s+|\s+\u2014\s+|\n", tail[1].strip(), maxsplit=1)[0] if len(tail) > 1 else ""
        regs = [r for r in re.split(r"[,\s]+", names) if re.fullmatch(r"[A-Za-z_]\w*(\[[^\]]*\])?", r)]
        if regs and not any(w.get("confirmation") == ans for w in out):
            out.append({"rule": "STD-RST-01", "registers": regs, "confirmation": ans, "by": q.get("by") or "human"})
    if not out:
        return spec
    spec = dict(spec)
    rst = dict(spec["reset"]) if isinstance(spec.get("reset"), dict) else ({"port": spec_read.reset(spec).port or str(spec["reset"])} if spec.get("reset") else {})
    rst["async_waivers"] = out
    spec["reset"] = rst
    return spec


CLOCK_RELATION_SEEN = r"(?i)\b(asynchronous|related|exclusive|same (MMCM|PLL|source)|clock relation|clock groups?)\b"
CLOCK_RELATION_REASON = ("The flow writes set_clock_groups from the declared relation of each clock pair (brief 242): asynchronous, related (outputs of one MMCM, "
                         "timed together) or exclusive (inputs of a clock mux). Without it Vivado times unrelated clocks against each other and the methodology "
                         "gate (TIMING-6/7) fails; a wrong answer would hide a real crossing, so the flow writes a group only where every crossing goes through "
                         "a recognised synchroniser.")


def spec_clock_names(spec: dict[str, Any]) -> list[str]:
    return [c["name"] for c in spec_read.clock_entries(spec)]


def ensure_clock_relation_question(spec: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Brief 242: a spec with two or more clocks and no stated relation (``clock_relations``, or a question that asks it) gets the clock-relation
    question, with the safe default (asynchronous), unless the spec already states the relations. Returns (spec, whether it was added)."""
    names = spec_clock_names(spec)
    if len(names) < 2 or spec.get("clock_relations"):
        return spec, False
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    if re.search(CLOCK_RELATION_SEEN, asked) or any(isinstance(c, dict) and c.get("relation") for c in spec.get("clocks") or []):
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              {"question": "How do the clocks of this design relate to each other: " + ", ".join(names) + "? For each pair say asynchronous "
                                           "(no common source), related (outputs of one MMCM or PLL), or exclusive (the inputs of a clock mux).",
                               "default": "Every pair is asynchronous unless both clocks come from one MMCM or PLL (then related) or are the inputs of a clock mux (then exclusive).",
                               "reason": CLOCK_RELATION_REASON}]
    return spec, True


# ---- brief 251: the synchroniser MTBF requirement --------------------------------------------------------------------------------------------
# A design with an asynchronous crossing gets one question: how long must a synchroniser go between failures (years, per chain or for the whole design).
# The answer is spec.yaml ``mtbf_requirement`` and flow/cdc_margin.py gates on it (UltraScale+ from Vivado's report_synchronizer_mtbf; 7-series, where the
# tool reports none, from the settling slack per stage). The default is stated with its unit: years.
MTBF_DEFAULT_YEARS = 1e9
REQUEST_ASYNC_CROSSING = re.compile(r"(?i)\bclock[- ]domain[- ]crossing|\bCDC\b|\bsynchroni[sz]\w*|\bmetastab\w*|\basynchronous (?:input|clock|signal|domain|interface)|\basync (?:fifo|clock|input)|\bdual[- ]clock\b|\bcross(?:es|ing)? (?:between )?(?:the )?clock")
MTBF_SEEN = r"(?i)\bMTBF\b|mean time between failures"
MTBF_QUESTION = ("If a signal of this design crosses between unrelated clocks, or arrives from outside its clock, that crossing has a failure rate: a flip-flop that samples a changing signal can "
                 "go metastable and pass a wrong value on. How long must a synchroniser run, on average, between failures (MTBF, in YEARS), for each chain or for the whole design? "
                 "Answer like '1e9 years per chain' or '100 years for the whole design'.")
MTBF_DEFAULT = "1e9 years per chain (a chain is one synchroniser on one crossing), checked after routing."
MTBF_REASON = ("The flow checks the requirement after routing. On UltraScale and UltraScale+ it reads Vivado's report_synchronizer_mtbf; on 7-series Vivado reports no MTBF "
               "and AMD publishes no device constants, so the check there is on the settling slack of every synchroniser stage (stated in the report as such, with no MTBF figure). "
               "A low value costs nothing; a high one may need more stages, which cost latency (Edwards 2026 ch. 5, AMD UG949).")
_MTBF_NUM = re.compile(r"(?i)(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(?:x\s*10\^?(\d+)\s*)?(years?|yrs?|days?|hours?|seconds?|secs?)\b")


def spec_has_async_crossing(request: str, spec: dict[str, Any]) -> bool:
    """The request or the spec describes a crossing between unrelated clocks: two or more clocks not all declared related or exclusive, or the request says so."""
    kinds = [str(r.get("kind", "")) for r in spec.get("clock_relations") or [] if isinstance(r, dict)]
    if len(spec_clock_names(spec)) >= 2 and (not kinds or any(k.startswith("async") for k in kinds)):
        return True
    return bool(REQUEST_ASYNC_CROSSING.search((request or "") + " \n " + str(spec.get("summary") or "")))


def ensure_mtbf_question(request: str, spec: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Brief 251: a design with an asynchronous crossing and no stated MTBF requirement (``mtbf_requirement``, or a question that asks it) gets the MTBF question
    with its default (1e9 years per chain). Returns (spec, whether it was added)."""
    if spec.get("mtbf_requirement") or not spec_has_async_crossing(request, spec):
        return spec, False
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    if re.search(MTBF_SEEN, asked):
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              {"question": MTBF_QUESTION, "default": MTBF_DEFAULT, "reason": MTBF_REASON}]
    return spec, True


def parse_mtbf_answer(text: str) -> dict[str, Any] | None:
    """``{years, scope}`` from an answer such as '1e9 years per chain' or '100 years for the whole design'; None when no figure with a time unit is found.
    The unit is converted to years (seconds, hours and days are accepted); the scope is ``system`` for 'whole design / overall / system', else ``per_chain``."""
    m = _MTBF_NUM.search(text or "")
    if not m:
        return None
    v = float(m.group(1)) * (10.0 ** int(m.group(2)) if m.group(2) else 1.0)
    unit = m.group(3).lower()
    v *= 1.0 if unit.startswith(("year", "yr")) else 1 / 365.25 if unit.startswith("day") else 1 / 8766.0 if unit.startswith("hour") else 1 / 31557600.0
    scope = "system" if re.search(r"(?i)whole|overall|entire|system|design-wide|total", text) else "per_chain"
    return {"years": v, "scope": scope}


def apply_mtbf_answer(spec: dict[str, Any]) -> dict[str, Any]:
    """Write the answered (or defaulted) MTBF question into spec.yaml ``mtbf_requirement: {years, scope, source, answer}``. ``source`` is ``stated`` for an answer
    a person gave and ``default`` for the default or the oracle; a spec that already has the field is unchanged."""
    if isinstance(spec.get("mtbf_requirement"), dict):
        return spec
    for q in spec.get("resolved_questions") or []:
        if not isinstance(q, dict) or not re.search(MTBF_SEEN, str(q.get("question", ""))):
            continue
        ans = str(q.get("answer") or "")
        got = parse_mtbf_answer(_said(q)) or parse_mtbf_answer(MTBF_DEFAULT)
        spec = dict(spec)
        spec["mtbf_requirement"] = {**got, "unit": "years", "source": "default" if q.get("status") == "defaulted" or q.get("by") in ("default", "oracle") or not parse_mtbf_answer(_said(q)) else "stated",
                                    "answer": ans}
        return spec
    return spec


# ---- brief 252: the closest spacing of pulses across a crossing ----------------------------------------------------------------------------
# A one-off event (a strobe, trigger, command, clear) that crosses between unrelated clocks as a pulse needs the closest spacing of two source pulses: a pulse synchroniser
# loses a pulse that follows another too soon (AMD UG974 v2026.1, xpm_cdc_pulse src_pulse: at least 2 x the larger clock period from the falling edge to the next rising edge).
# The answer is spec.yaml ``pulse_spacing`` ({unknown, min_spacing_ns | min_spacing_src_cycles, source, answer}); the default is "unknown", which means no pulse synchroniser:
# a counter or FIFO crossing instead. flow/pulse_spacing.py computes the minimum from the clock periods and flow/standards_check.py STD-CDC-04 checks it.
REQUEST_PULSE_CROSSING = re.compile(r"(?i)\b(?:pulse|strobe|doorbell|one[- ]shot|single[- ]cycle|trigger|event|toggle)\w*\b")
PULSE_SEEN = r"(?i)closest spacing|pulse spacing|spacing of (?:two )?(?:source )?pulses|how close together"
PULSE_QUESTION = ("If this design has one-off events (a pulse, strobe, trigger or command) that cross between unrelated clocks: a pulse crossing loses a pulse that follows another too soon, "
                  "so the design needs the CLOSEST SPACING of two such pulses on each crossing (from the start of one pulse to the start of the next). "
                  "Answer with a time or a count, like '200 ns', '5 us' or '16 source clock cycles', for each crossing, or 'unknown' if pulses can come back to back.")
PULSE_DEFAULT = "unknown: pulses may come back to back, so each such event crosses by a counter (the source counts events, the destination sees the difference) or an asynchronous FIFO, never a pulse synchroniser."
PULSE_REASON = ("A pulse synchroniser (xpm_cdc_pulse or a toggle synchroniser) is correct only when two source pulses are at least a minimum time apart, set by the two clock periods "
                "(flow/pulse_spacing.py: at least the pulse width plus twice the larger period, AMD UG974 v2026.1). A design that cannot state the spacing cannot use one; "
                "a counter or FIFO crossing has no such limit and costs a few flip-flops (Edwards 2026 ch. 5.4).")
_PULSE_NUM = re.compile(r"(?i)(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(ns|nanoseconds?|us|\u00b5s|microseconds?|ms|milliseconds?|(?:source\s+)?(?:clock\s+)?cycles?|(?:source\s+)?clocks?)\b")


def request_has_pulse_crossing(request: str, spec: dict[str, Any]) -> bool:
    """An asynchronous crossing (as for the MTBF question) and a pulse-like event named in the request or the spec summary."""
    text = (request or "") + " \n " + str(spec.get("summary") or "")
    return spec_has_async_crossing(request, spec) and bool(REQUEST_PULSE_CROSSING.search(text))


def ensure_pulse_spacing_question(request: str, spec: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Brief 252: a design with an asynchronous crossing and a pulse-like event, and no stated spacing (``pulse_spacing``, or a question that asks it), gets the pulse-spacing question
    with its default (unknown: no pulse synchroniser). Returns (spec, whether it was added)."""
    if spec.get("pulse_spacing") or not request_has_pulse_crossing(request, spec):
        return spec, False
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    if re.search(PULSE_SEEN, asked):
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              {"question": PULSE_QUESTION, "default": PULSE_DEFAULT, "reason": PULSE_REASON}]
    return spec, True


def parse_pulse_spacing_answer(text: str) -> dict[str, Any] | None:
    """``{unknown: True}`` for 'unknown' (or 'not sure', 'back to back'), ``{min_spacing_ns}`` for a time ('200 ns', '5 us', '2 ms') or ``{min_spacing_src_cycles}`` for a count of source clock
    cycles; None when neither is found. The first figure in the answer is taken."""
    t = text or ""
    m = _PULSE_NUM.search(t)
    if m:
        v = float(m.group(1))
        u = m.group(2).lower()
        if u.endswith(("cycle", "cycles", "clock", "clocks")):
            return {"min_spacing_src_cycles": v}
        return {"min_spacing_ns": v * (1.0 if u.startswith("n") else 1e3 if u.startswith(("us", "\u00b5", "micro")) else 1e6)}
    if re.search(r"(?i)\bunknown\b|not sure|don'?t know|do not know|back[- ]to[- ]back|no idea|cannot say", t):
        return {"unknown": True}
    return None


def apply_pulse_spacing_answer(spec: dict[str, Any]) -> dict[str, Any]:
    """Write the answered (or defaulted) pulse-spacing question into spec.yaml ``pulse_spacing: {unknown | min_spacing_ns | min_spacing_src_cycles, source, answer}``. ``source`` is ``stated`` for an
    answer a person gave and ``default`` for the default or the oracle; a spec that already has the field is unchanged."""
    if isinstance(spec.get("pulse_spacing"), dict):
        return spec
    for q in spec.get("resolved_questions") or []:
        if not isinstance(q, dict) or not re.search(PULSE_SEEN, str(q.get("question", ""))):
            continue
        ans = str(q.get("answer") or "")
        got = parse_pulse_spacing_answer(_said(q))
        defaulted = q.get("status") == "defaulted" or q.get("by") in ("default", "oracle") or got is None
        spec = dict(spec)
        spec["pulse_spacing"] = {**(got or {"unknown": True}), "source": "default" if defaulted else "stated", "answer": ans}
        return spec
    return spec


def request_is_protocol(request: str) -> bool:
    """The request names an exchange or messaging protocol (market data, order entry, a framed binary protocol, sequence numbers)."""
    return bool(REQUEST_PROTOCOL.search(request or ""))


def ensure_protocol_questions(request: str, spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Brief 190: for a protocol request, add the six intake questions the spec does not already ask (open or resolved), each with its default
    and reason, to ``open_questions``. Returns (spec, topics added). A request with no protocol wording, or a spec that has asked all six, is
    returned unchanged. The Interview's question limit (12) still applies: later questions are defaulted by the limit and the record says so."""
    if not request_is_protocol(request):
        return spec, []
    asked = " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
                        if isinstance(q, dict))
    add = [q for q in PROTOCOL_QUESTIONS if not re.search(q.seen, asked)]
    if not add:
        return spec, []
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []),
                              *({"question": q.text, "default": q.default, "reason": q.reason} for q in add)]
    return spec, [q.topic for q in add]


def _offset_int(t: str) -> int | None:
    try:
        return int(str(t), 0)
    except ValueError:
        return None


def register_map_errors(request: str, spec: dict[str, Any]) -> list[str]:
    """07a2 fix 1, the clarify gate: a request that names shell registers without offsets needs a question about the
    register map in the spec (open, or resolved by the interview), and, once that question is answered with a map, the
    spec's ``registers.map`` must carry every offset of the answer. Empty list: nothing to fix."""
    if not request_needs_register_map(request):
        return []
    qs = [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
    mine = [q for q in qs if isinstance(q, dict) and is_register_question(str(q.get("question", "")))]
    if not mine:
        return [_p("graph/interview/register_map_errors_1")]
    have = {_offset_int(r.get("offset")) for r in spec_read.register_rows(spec)}
    errs = []
    for q in mine:
        if q.get("status") == "answered":
            want = {r["offset"] for r in answer_register_rows(str(q.get("answer", "")))}
            miss = sorted(w for w in want if w not in have)
            if miss:
                errs.append(_p("graph/interview/register_map_errors_2")
                            + ", ".join(f"0x{m:02X}" for m in miss) + _p("graph/interview/register_map_errors_3"))
            extra = sorted(h for h in have if h is not None and want and h not in want) if q.get("by") == "oracle" else []
            if extra and unread_register_lines(str(q.get("answer", ""))):
                extra = []                         # brief 379: a register the unread line may list is not called invented (register_map_notes says so)
            if extra:                              # 07a2 fix 6: the oracle's map is the whole map; invented registers are wrong
                errs.append(_p("graph/interview/register_map_errors_4")
                            + ", ".join(f"0x{m:02X}" for m in extra) + _p("graph/interview/register_map_errors_5"))
    return errs


def register_map_notes(spec: dict[str, Any]) -> list[str]:
    """Brief 379: one note per register-like line of an answered map that was not understood (information, never a failure): while such a line
    stands, ``register_map_errors`` calls no register invented and ``apply_register_answer`` drops none."""
    qs = [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])]
    return [f"the register-map answer has a line that was not read, so no register is judged invented or removed: {line!r}"
            for q in qs if isinstance(q, dict) and q.get("status") == "answered" and q.get("by") == "oracle"
            and is_register_question(str(q.get("question", ""))) for line in unread_register_lines(str(q.get("answer", "")))]


#: brief 379: the access is any text up to ", reset" ("RO + W1C", "RO + write clears")
REG_LINE = re.compile(r"^\s*([\w.]+): offset (0x[0-9a-fA-F]+|\d+)(?:\s*-\s*(0x[0-9a-fA-F]+|\d+))?, (.+?), reset (\S+?): (.*)$")
#: brief 379: "ROW1-ROW15 at 0x01-0x0F the same, in order", written inside another register's text
SAME_RANGE = re.compile(r"(?<![\w.])([A-Za-z_]+)(\d+)\s*(?:-|\.\.)\s*\1(\d+) at (0x[0-9a-fA-F]+|\d+)\s*(?:-|\.\.)\s*(0x[0-9a-fA-F]+|\d+) the same(?:, in order)?\.?")
#: an offset range or a "the same" left over in a line that was read: registers it names that were not expanded
_LEFT_OVER = re.compile(r"\bat\s+0x[0-9a-fA-F]+\s*(?:-|\.\.|to)\s*0x[0-9a-fA-F]+|\bat\s+0x[0-9a-fA-F]+\s+the same\b", re.I)
#: a line that was not read but reads like a register: an offset, an "at 0x..", a table row, or a name followed by a hex number
_LIKE_REGISTER = re.compile(r"\boffsets?\b\s*:?\s*(?:0x[0-9a-fA-F]+|\d+)|(?:\bat|@)\s*0x[0-9a-fA-F]+|^\s*\|?\s*0x[0-9a-fA-F]+\b|^\s*[\w.\[\]]+\s*[:=]?\s*0x[0-9a-fA-F]+", re.I)
NAME_RANGE = re.compile(r"^(\D*?)(\d+)\.\.(\D*?)(\d+)$")


def _same_rows(host: str, access: str, reset: Any, bits: str) -> tuple[list[dict[str, Any]], str]:
    """The registers a ``SAME_RANGE`` mention of ``bits`` adds (copies of ``host``), and ``bits`` without the mentions that were expanded."""
    rows: list[dict[str, Any]] = []

    def take(m: re.Match) -> str:
        prefix, a, b, lo, hi = m.group(1), int(m.group(2)), int(m.group(3)), _offset_int(m.group(4)), _offset_int(m.group(5))
        if lo is None or hi is None or b < a or hi - lo != b - a or not re.fullmatch(re.escape(prefix) + r"\d+", host):
            return m.group(0)                          # not understood: left in the text, so the line counts as unread
        rows.extend({"offset": lo + i, "name": f"{prefix}{a + i}", "access": access, "reset": reset} for i in range(b - a + 1))
        return ""
    rest = SAME_RANGE.sub(take, bits).strip()
    for r in rows:
        r["bits"] = f"as {host}: {rest}"
    return rows, rest


def unread_register_lines(answer: str) -> list[str]:
    """Brief 379: the lines of an answered register map that read like registers and were not (wholly) understood. "unmapped:" lines are not registers."""
    out = []
    for line in str(answer).splitlines():
        if line.strip().lower().startswith("unmapped:"):
            continue
        m = REG_LINE.match(line)
        if m:
            first, last = _offset_int(m.group(2)), _offset_int(m.group(3) or m.group(2))
            if first is None or last is None or last < first or _LEFT_OVER.search(_same_rows(m.group(1), m.group(4), 0, m.group(6))[1]):
                out.append(line.strip())
        elif _LIKE_REGISTER.search(line):
            out.append(line.strip())
    return out


def answer_register_rows(answer: str) -> list[dict[str, Any]]:
    """07a2 fix 6: the registers of an answered register-map question, one dict per register. A line reads "NAME: offset
    0xNN, ACC, reset R: bits"; a range line ("X0..X3: offset 0x00-0x03, ...", "OUT0..OUT3: offset 0x20-0x23") is expanded
    to one register per offset (X0, X1, X2, X3). Softmax run 2: the oracle's range lines were not parsed, so the role's own
    one-register-per-score map stayed and the hidden bench found different registers."""
    rows: list[dict[str, Any]] = []
    for line in str(answer).splitlines():
        m = REG_LINE.match(line)
        if not m:
            continue
        name, lo, hi, acc, reset, bits = m.groups()
        first = _offset_int(lo)
        last = _offset_int(hi) if hi else first
        if first is None or last is None or last < first:
            continue
        n = last - first + 1
        nm = NAME_RANGE.match(name)
        if nm and int(nm.group(4)) - int(nm.group(2)) + 1 == n:
            names = [f"{nm.group(1)}{int(nm.group(2)) + i}" for i in range(n)]
        else:
            names = [name] if n == 1 else [f"{name}{i}" for i in range(n)]
        value = _offset_int(reset) if _offset_int(reset) is not None else reset
        for i, nme in enumerate(names):
            rows.append({"offset": first + i, "name": nme, "access": acc, "reset": value, "bits": bits})
        rows += _same_rows(name, acc, value, bits)[0]
    return rows


def apply_register_answer(spec: dict[str, Any]) -> dict[str, Any]:
    """07a2 fix 5 C + fix 6: a register map supplied in an answer overrides what the Clarifier proposed. Every line of the
    answered register-map question that reads "NAME: offset 0xNN, ACC, reset R: bits" (ranges expanded, see
    ``answer_register_rows``) replaces the name, access, reset and bits of the spec's entry at that offset; an offset the
    spec lacks is added. When the oracle gave the answer (the whole map of the hidden spec) the role's registers at other
    offsets are dropped: they were guesses (softmax run 2 kept an invented ID/CTRL/SCORE1..7 map beside the real one).
    Free-form human answers match no line and change nothing."""
    qs = [q for q in (spec.get("resolved_questions") or []) if isinstance(q, dict) and q.get("status") == "answered"
          and is_register_question(str(q.get("question", "")))]
    rows = [(r, q.get("by") == "oracle" and not unread_register_lines(str(q.get("answer", "")))) for q in qs
            for r in answer_register_rows(str(q.get("answer", "")))]
    if not rows:
        return spec
    spec = dict(spec)
    regs = dict(spec["registers"]) if isinstance(spec.get("registers"), dict) else {}
    entries = spec_read.register_rows(spec)
    if any(whole for _, whole in rows):
        keep = {r["offset"] for r, whole in rows if whole}
        entries = [e for e in entries if isinstance(e, dict) and _offset_int(e.get("offset")) in keep]
    for r, _ in rows:
        hit = next((e for e in entries if isinstance(e, dict) and _offset_int(e.get("offset")) == r["offset"]), None)
        if hit is None:
            hit = {"offset": r["offset"], "name": r["name"]}
            entries.append(hit)
        hit.update(r)
    regs["map"] = entries
    spec["registers"] = regs
    return spec


#: The oracle answers a register-addressing question with the whole map, one register per line.
def register_map_answer(rendered: str) -> tuple[str, str] | None:
    lines = rendered.splitlines()
    if len(lines) < 2:
        return None
    return "\n".join(lines[1:]), lines[1]


def _norm(t: str) -> str:
    return " ".join(str(t).replace("\u2019", "'").split()).strip(" \"'`-")


def _tokens(t: str) -> str:
    """Brief 376: the text as its words, numbers and marks, one space between them: two texts that differ in white space only give the same string. Digits and letters
    are separate tokens, so ``500ms`` is ``500 ms``; a word or a number is never split or joined (``5 00`` is not ``500``)."""
    return " ".join(re.findall(r"\d+|[^\W\d_]+|[^\w\s]|_", str(t).replace("\u2019", "'")))


#: how a quote made of several places is taken apart, coarsest first: lines, lines joined by a bar, sentences
_QUOTE_JOINS = (r"\n+", r"\s\|\s", r"(?<=[.;])\s+")


def quote_found(quote: str, texts: Sequence[str], whole_lines: frozenset[str] = frozenset()) -> bool:
    """The quote stands word for word in one of the (normalised) ``texts``; or, brief 352, every part of it does, wherever each stands. A part is a line, a stretch
    between bars or a sentence, tried whole before it is cut further, and needs four words to count. One part that is not there refuses the whole quote.
    Brief 376: a difference in white space only does not refuse (:func:`_tokens`, compared at token boundaries).

    Brief 407, only when ``whole_lines`` is given (``--customer quote_mend``, :func:`file_lines`): places may also be joined by a slash with a space
    each side, and a part under four words counts if it is a whole line of the file, provided another part of the quote has four words or more."""
    tokens = [f" {_tokens(t)} " for t in texts]

    def there(p: str) -> bool:
        return any(p in t for t in texts) or bool(_tokens(p)) and any(f" {_tokens(p)} " in t for t in tokens)

    long_part = []

    def part(p: str, joins: tuple[str, ...]) -> bool:
        if len(_norm(p).split()) >= 4 and there(_norm(p)):
            long_part.append(p)
            return True
        if whole_lines and len(_norm(p).split()) < 4 and _tokens(_norm(p)) in whole_lines:
            return True
        for k, j in enumerate(joins):
            cut = [x for x in re.split(j, p) if _norm(x)]
            if len(cut) > 1:
                return all(part(x, joins[k + 1:]) for x in cut)
        return False

    if not _norm(quote):
        return False
    if there(_norm(quote)):
        return True
    joins = _QUOTE_JOINS + (r"\s/\s",) if whole_lines else _QUOTE_JOINS
    return part(quote.strip(), joins) and bool(long_part)


def file_lines(text: str) -> frozenset[str]:
    """Brief 407: every line of the file as a short quoted part may give it: as it stands, or without its list dash or its trailing comment."""
    out = set()
    for line in text.splitlines():
        for v in (line, re.sub(r"^\s*-\s+", "", line), re.sub(r"\s+#.*$", "", line), re.sub(r"\s+#.*$", "", re.sub(r"^\s*-\s+", "", line))):
            if _tokens(_norm(v)):
                out.add(_tokens(_norm(v)))
    return frozenset(out)


def _yaml_strings(text: str) -> str:
    """Every string value of the YAML document, one per line: a single-quoted scalar holds ``two''s`` in the file
    and ``two's`` once parsed, and the oracle's model quotes the parsed form (07a2 fix 5 B, c10_dds_sine)."""
    import yaml
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        return ""
    out: list[str] = []

    def walk(x: Any) -> None:
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(k)
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)

    walk(doc)
    return "\n".join(out)


def choices_of(q: Any) -> list[dict[str, Any]] | None:
    """The offered choices of a question; None for the questions of the readiness rounds (``readiness.Q``), which never carry any."""
    return getattr(q, "choices", None)


class SpecOracle:
    """Answers only from a hidden full spec file. ``llm`` is a callable (system, user) -> dict with keys
    ``answer`` and ``quote``; the quote must appear verbatim in the hidden spec (or every line or sentence of it), else the answer is refused and
    counted as ``not specified`` (the oracle cannot invent requirements). The hidden file never enters any
    agent's state: the oracle is outside the graph's sub-agents."""

    name = "oracle"
    SYSTEM = _prompts.Lazy("graph/interview/oracle_system")
    PARTIAL = _prompts.Lazy("graph/interview/oracle_partial")     # brief 407: added to SYSTEM with --customer partial only
    CHOICES = _prompts.Lazy("graph/ask_form/customer")            # brief 487: added to SYSTEM for a question that carries choices only

    def __init__(self, hidden_spec: Path, llm: Callable[[str, str], dict[str, Any]], text: str | None = None,
                 quote_mend: bool = True, partial: bool = False, ask_again: bool = True):
        self._quote_mend, self._partial, self._ask_again = quote_mend, partial, ask_again
        self.refused = False                                      # brief 472: the last question was answered and the quote refused
        self.unsettled: str | None = None
        self._file = hidden_spec.read_text() if text is None else text
        rendered = render_register_map(self._file)                # 07a2-prep: register-map questions
        self._rendered = rendered
        self._text = self._file + ("\n\n" + rendered + "\n" if rendered else "")
        self._flat = _norm(self._text)
        self._decoded = _norm(_yaml_strings(self._file))     # 07a2 fix 5 B: quotes are checked against parsed values too
        self._llm = llm
        self._lines = file_lines(self._text) if quote_mend else frozenset()
        self.log: list[dict[str, Any]] = []

    def _read(self, out: dict[str, Any], q: Question | None = None) -> tuple[str, Any]:
        a, quote = str(out.get("answer", NOT_SPECIFIED)), out.get("quote")
        if q is not None and choices_of(q) is not None:            # brief 487: a picked choice, or the customer's own words
            from agent.graph import ask_form
            a, self.pick, self.means = ask_form.taken(choices_of(q), out.get("pick"), a)
            a = a if a.strip() else NOT_SPECIFIED                  # neither a choice that is there nor words: no answer
        if self._quote_mend and isinstance(quote, list) and quote and all(isinstance(x, str) for x in quote):
            quote = "\n".join(quote)                              # brief 407: several places given as a list; each is still checked
        if quote is not None and not str(quote).strip():
            quote = None                                           # briefs 407, 472: blank text is "in" every file; it is no quote
        return a, quote

    def _quoted(self, quote: Any) -> bool:
        return bool(quote) and (str(quote).strip() in self._text or quote_found(str(quote), (self._flat, self._decoded), self._lines))

    def answer(self, q: Question) -> tuple[str, str | None]:
        self.unsettled, self.refused, self.pick, self.means = None, False, None, None
        if self._rendered and is_register_question(q.text):          # 07a2 fix 1: the whole map, no model call
            ans, quote = register_map_answer(self._rendered)
            self.log.append({"question": q.text, "answer": ans, "by": "register map"})
            return ans, quote
        system = self.SYSTEM + ("\n" + self.PARTIAL if self._partial else "") + ("\n" + self.CHOICES if choices_of(q) is not None else "")
        system += "\n\n--- specification ---\n" + self._text
        asked = {"question": q.text, "proposed_default": q.default}
        if choices_of(q) is not None:                              # brief 487: neither our own choice nor a mark on one is shown
            from agent.graph import ask_form
            asked = {"question": q.text, "choices": ask_form.for_customer(choices_of(q))}
        out = self._llm(system, json.dumps(asked))
        a, quote = self._read(out, q)
        if a.strip().lower() != NOT_SPECIFIED and not self._quoted(quote):
            self.log.append({"question": q.text, "refused": "quote not in the hidden spec", "raw": a})
            first, a, quote = a, NOT_SPECIFIED, None
            if self._ask_again:                                      # brief 472: once more, then the point is recorded as refused
                again = self._llm(system, json.dumps({**asked, "your_answer": first, "your_quote": out.get("quote"), "note": ASK_AGAIN}))
                took = (self.pick, self.means)
                a2, quote2 = self._read(again, q)
                if took[0] and _tokens(str(again.get("answer") or "")) == _tokens(first):
                    a2 = first                                       # brief 487: the taken choice copied as text, as it was told to
                self.pick, self.means = took
                same = _tokens(a2).lower().rstrip(" .") == _tokens(first).lower().rstrip(" .")
                if same and self._quoted(quote2):
                    a, quote = first, quote2
                    self.log.append({"question": q.text, "taken": "at the second asking"})
                else:
                    self.refused, self.pick, self.means = True, None, None
                    self.log.append({"question": q.text, "refused": "second quote not in the hidden spec" if same else "second answer differs", "raw": a2})
        rest = out.get("unsettled") if self._partial else None
        if a.strip().lower() != NOT_SPECIFIED and isinstance(rest, str) and rest.strip().lower() not in ("", "none", "null", "nothing", "n/a"):
            self.unsettled = " ".join(rest.split())[:300]
            a = f"{a.rstrip()} Not settled by the specification: {self.unsettled.rstrip('.')}. The specification gives no answer for that part: it is still an assumption."
        self.log.append({"question": q.text, "answer": a, **({"unsettled": self.unsettled} if self.unsettled else {})})
        return a, quote

# ---- brief 268: the portable target (rtl.target) and its reset style (rtl.reset_style) ------------------------------------------
REQUEST_PORTABLE = re.compile(r"(?i)\b(?:asic|standard[\s-]cell|std[\s-]cell|tape[\s-]?out|foundry|sky130|gf180|(?:another|other|different) (?:vendor|fpga vendor|system|flow)|"
                              r"non[\s-]fpga|not (?:an? )?fpga|(?:ip|block|core)s? (?:to be used )?(?:for|in) (?:another|other|a different) system|any system|"
                              r"portable (?:rtl|ip|block|core|design)|vendor[\s-](?:neutral|independent|agnostic))\b")
TARGET_SEEN = r"(?i)\brtl\.target\b|\bportable rtl\b|\bportable target\b|\btarget\b.{0,40}\b(?:fpga|portable)\b"
RESET_STYLE_SEEN = r"(?i)\brtl\.reset_style\b|\breset style\b|\bassert\b.{0,30}\brelease\b"
TARGET_QUESTION = ("The request or the spec has words that can mean a system other than one vendor's FPGA (\"{words}\"). Should the RTL be written for an "
                   "FPGA (the default behaviour: AMD's design guidance, vendor primitives, XPM macros, synthesis attributes and initial values allowed) or as portable RTL for any system "
                   "(no vendor primitives, macros or attributes; no initial values; a reset on every state register; memories and clock-domain synchronisers behind swappable wrapper "
                   "modules named <name>_mem and <name>_sync; no tri-states or clock gates)? Answer 'portable' or 'fpga'.")
TARGET_DEFAULT = "portable"
TARGET_REASON = ("rtl.target (brief 268). Portable RTL is checked by open tools (a text scan, a Yosys elaboration and Yosys generic synthesis) and verified in simulation; it is not ASIC "
                 "sign-off: no scan or DFT, no power intent, no library-cell clock-crossing sign-off, no physical design. The FPGA stages can still run as a cross-check of size and timing.")
RESET_STYLE_QUESTION = ("Which reset style should the portable RTL use? 'sync': synchronous resets (the house rule for FPGAs). 'async_assert_sync_release': asynchronous assert, synchronous "
                        "release through one reset-synchroniser module (standard-cell libraries often prefer it). Answer 'sync' or 'async_assert_sync_release'.")
RESET_STYLE_DEFAULT = "sync"
RESET_STYLE_REASON = ("rtl.reset_style (brief 268). The FPGA house rule stays the default; portable asks because ASIC libraries often prefer an asynchronous assert. With the second style "
                      "every state register has an asynchronous reset behind one reset synchroniser, which is the one place an asynchronous reset is allowed.")


def _asked(spec: dict[str, Any]) -> str:
    return " \n ".join(str(q.get("question", "")) for q in [*(spec.get("open_questions") or []), *(spec.get("resolved_questions") or [])] if isinstance(q, dict))


def ensure_target_question(request: str, spec: dict[str, Any], target: str = "") -> tuple[dict[str, Any], bool]:
    """Brief 268: a request that mentions an ASIC, a standard-cell flow, another vendor or IP for another system gets ONE question about ``rtl.target``
    (default portable), unless the spec states it or already asked. A portable target (given or answered) gets the reset-style question, default sync.
    ``target`` is the command-line value (``--target``), which states the target and so is never asked. Returns (spec, whether anything was added)."""
    rtl = spec.get("rtl") if isinstance(spec.get("rtl"), dict) else {}
    text = (request or "") + " \n " + " ".join(str(v) for v in (spec.get("summary"), spec.get("description")) if v)
    asked = _asked(spec)
    qs: list[dict[str, Any]] = []
    stated = target or rtl.get("target")
    said = REQUEST_PORTABLE.search(text)
    if not stated and said and not re.search(TARGET_SEEN, asked):
        qs.append({"question": TARGET_QUESTION.format(words=_words(said)), "default": TARGET_DEFAULT, "reason": TARGET_REASON})
    will_be_portable = str(stated or "") == "portable" or (not stated and qs)
    if will_be_portable and not rtl.get("reset_style") and not re.search(RESET_STYLE_SEEN, asked):
        qs.append({"question": RESET_STYLE_QUESTION, "default": RESET_STYLE_DEFAULT, "reason": RESET_STYLE_REASON})
    if not qs:
        return spec, False
    spec = dict(spec)
    spec["open_questions"] = [*(spec.get("open_questions") or []), *qs]
    return spec, True


def apply_target_answer(spec: dict[str, Any], target: str = "") -> dict[str, Any]:
    """Record the answered (or defaulted) target and reset-style questions in spec.yaml ``rtl: {target, reset_style, source}`` (``source`` says ``human``, ``default``
    or ``command line``). A spec that states the field is unchanged; an answer that names neither value records nothing."""
    rtl = dict(spec["rtl"]) if isinstance(spec.get("rtl"), dict) else {}
    src = dict(rtl.get("source") or {}) if isinstance(rtl.get("source"), dict) else {}
    if target and not rtl.get("target"):
        rtl["target"], src["target"] = target, "command line"
    for q in spec.get("resolved_questions") or []:
        if not isinstance(q, dict) or q.get("status") != "answered":
            continue
        who = "default" if q.get("by") in ("default", "oracle") else "human"
        ans = _said(q).lower()
        if re.search(TARGET_SEEN, str(q.get("question", ""))) and not rtl.get("target"):
            if "portable" in ans:
                rtl["target"], src["target"] = "portable", who
            elif "fpga" in ans:
                rtl["target"], src["target"] = "fpga", who
        elif re.search(RESET_STYLE_SEEN, str(q.get("question", ""))) and not rtl.get("reset_style"):
            if "async" in ans:
                rtl["reset_style"], src["reset_style"] = "async_assert_sync_release", who
            elif "sync" in ans:
                rtl["reset_style"], src["reset_style"] = "sync", who
    if not rtl:
        return spec
    if src:
        rtl["source"] = src
    spec = dict(spec)
    spec["rtl"] = rtl
    return spec
