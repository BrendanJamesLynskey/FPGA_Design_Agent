"""An answer of "Don't care" on a point that can damage the board is not taken as settled (brief 493).

"Any behaviour will do" is an answer about behaviour. What voltage arrives on a connector pin is not behaviour: the design is the same either way, and the wrong one destroys
the part. So the design goes on and nobody is asked again, but the point stays open: in ``spec.yaml`` (``open_safety_points``), first among the hand-over's open questions, and
first in the bring-up guide, as one plain sentence each time. Everything here is read from ``resolved_questions``, so a later write of the specification cannot lose it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

KEY = "open_safety_points"
_PART = r"(?:boards?|FPGA|chips?|pins?|parts?|devices?|hardware|circuits?|connectors?|regulators?|bank|transistors?|(?:input|output)s? (?:pins?|buffers?|stages?|drivers?)|drivers?)"
_DOES = r"(?:damag(?:e|es|ing)|destroy(?:s|ing)?|harm(?:s|ing)?|burn(?:s|ing)?(?: out)?|blow(?:s|ing)?(?: up)?|kill(?:s|ing)?|ruin(?:s|ing)?|break(?:s|ing)?)"
_DONE = r"(?:damaged|destroyed|harmed|burnt|burned|blown|killed|ruined|broken)"
_HARM = re.compile(rf"\b{_DOES}\s+(?:to\s+)?(?:[\w.'-]+\s+){{0,3}}?{_PART}\b|\b{_PART}\b[^.;?!]*\b{_DOES}\s+(?:it|them)\b"
                   rf"|\b{_PART}\b[^.;?!]{{0,40}}\b(?:be|is|are|gets?)\s+(?:permanently\s+|easily\s+)?{_DONE}\b", re.I)          # what is damaged is a part: not a frame, a count or a reading
_VOLTS = re.compile(r"\bvoltages?\b|\bvolts?\b|\b\d+(?:\.\d+)?[ -]?V\b|\blogic[- ](?:levels?|famil(?:y|ies))\b|\bsignal levels?\b|\blevel[- ]shift\w*|\bhow much current\b|\bcurrent limit\w*", re.I)
_WIRES = re.compile(r"\b(?:signals?|wires?|wiring|cables?|leads?|pins?|connectors?|headers?|plugs?|Pmod|J[A-E]\d*|inputs?|outputs?|lines?|sensors?|modules?|devices?|controllers?|\w*controller|"
                    r"station|adapters?|circuits?|relays?|drivers?)\b", re.I)
_SHOWN = re.compile(r"\b(?:display\w*|shows?|shown|represents?|full[- ]scale|scal(?:e|ing)|threshold|alarm|warn\w*|measur\w*)\b", re.I)     # a voltage that is a value of the design


def is_hazard(question: str, reason: str = "") -> bool:
    """The point can damage the board: its question or reason says so, or it asks for the voltage (or current) on the wires to the board."""
    if _HARM.search(question) or _HARM.search(reason):
        return True
    return bool(_VOLTS.search(question) and _WIRES.search(question) and not _SHOWN.search(question))


def _one_sentence(question: str, reason: str) -> str:
    q = " ".join(question.split())
    said = [s.strip().rstrip(".;") for s in re.split(r"(?<=[.;])\s+", " ".join(reason.split())) if s.strip()]
    why = next((s for s in said if _HARM.search(s)), next((s for s in said if _VOLTS.search(s)), ""))
    first = re.match(r"[A-Z][a-z]*\b", why)
    if first and first.group().lower() in ("the", "a", "an", "this", "these", "it", "if", "any", "every", "some", "most", "all", "because", "its", "their"):
        why = why[0].lower() + why[1:]
    return f"Before anything is connected to the board, find the answer to \"{q}\": it was left open, and " + (f"{why}." if why else "the wrong one can damage the board.")


def points(spec: Any) -> list[dict[str, str]]:
    """The open safety points of a specification: ``question`` and ``point`` (the sentence a person reads), once each."""
    out: dict[str, dict[str, str]] = {}
    asked = spec.get("resolved_questions") if isinstance(spec, dict) else None
    for q in asked if isinstance(asked, list) else []:
        if isinstance(q, dict) and q.get("dont_care") is True and q.get("question") and is_hazard(str(q.get("question") or ""), str(q.get("default_reason") or "")):
            text = str(q["question"])
            out[text] = {"question": text, "point": _one_sentence(text, str(q.get("default_reason") or "")), "status": "open"}
    return list(out.values())


def in_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """``spec`` with ``open_safety_points``; the same object when nothing changes. Never in ``open_questions``: that list is asked."""
    got = points(spec)
    if got == (spec.get(KEY) or []):
        return spec
    return {**{k: v for k, v in spec.items() if k != KEY}, **({KEY: got} if got else {})}


_BEGIN, _END = "<!-- open safety points -->", "<!-- end of open safety points -->"


def put_in_bringup(design: Path, spec: Any) -> bool:
    """The points as the first section of the design's ``BRINGUP.md``, between two marker lines, so a later write of the guide gets them again and never twice. False when
    there is no guide or nothing to change."""
    f = Path(design) / "BRINGUP.md"
    if not f.is_file():
        return False
    was = f.read_text()
    text = re.sub(rf"{re.escape(_BEGIN)}.*?{re.escape(_END)}\n*", "", was, flags=re.S)
    if got := points(spec):
        block = "\n".join([_BEGIN, "## Before you connect anything", "", *(f"{i}. {p['point']}" for i, p in enumerate(got, 1)), _END, "", ""])
        title = re.match(r"\s*# [^\n]*\n+", text)
        at = title.end() if title else 0
        text = text[:at] + block + text[at:]
    if text == was:
        return False
    f.write_text(text)
    return True
