"""How much of a requirement line a fault made on purpose has broken (brief 485, docs/customer_pages.md, "Shown, in part").

A line often holds more than one claim ("the pump is off, the alarm is low and the count is 0"), and one fault breaks one of them. Code decides from two records only:
the line's own words, cut into its claims, and the two recordings of the fault's input sequence (which output port differs first, which never differs). What a model
said about the fault is not read. Where these two do not settle it, the answer is "not known", never "whole".

The cutting is careful to one side: a joining word makes a second claim. So a line can be called "not known" although one fault did break all of it. The other way round, a
line whose second claim hangs on no joining word ("it starts at 0 with the lamp off") counts as one claim when it names no second output."""

from __future__ import annotations

import re
from typing import Any, Iterable

WHOLE, PART, UNKNOWN = "whole", "part", "not known"

_ASIDE = re.compile(r"\([^()]*\)")
#: "1 ms or longer" is one limit, not two claims
_LIMIT = re.compile(r"\b(?:or|and) (?:more|longer|less|fewer|higher|lower|larger|smaller|greater|above|below|over|under|later|earlier|sooner|shorter|equal)\b", re.I)
_JOIN = re.compile(r"\s*(?:;|(?<=[\w`)])\.\s+(?=[A-Z`])|(?<!\d),|,(?!\d)|\b(?:and|or|but|then|nor|whereas)\b)\s*", re.I)
_CONDITION = re.compile(r"^(?:when|whenever|while|if|after|before|once|until|as (?:long|soon) as|at|during|on|in|for|with|without|unless|from)\b[^,;:]*,\s*", re.I)
_JOINED = re.compile(r"\b(?:and|or|but|then)\b", re.I)
_ARTICLE = re.compile(r"(?:^|[,;:`(\"]|\b(?:the|a|an|and|or|of|on|at|to|both|its|that|when|if|while|no|with))\s*`?$", re.I)


def _cut(text: str) -> list[str]:
    return [p for x in _JOIN.split(text) if (p := x.strip(" .`"))]


def claims(line: str) -> dict[str, Any]:
    """``{"parts": [the claims], "times": does it hold at more than one time or in more than one case?, "pair": does it speak of two things in one word ("both lamps")?}``."""
    text = _LIMIT.sub("", _ASIDE.sub(" ", " ".join(str(line).split())))
    text = re.sub(r"\s+", " ", text).strip()
    before, _, after = text.partition(": ")
    times, pair, best = False, False, []
    for side in (after, before):                              # what stands after a colon says the same thing again; the side with more in it is the one to go by
        rest = side
        while m := _CONDITION.match(rest):
            if j := _JOINED.search(m.group(0)):
                times = times or not (j.group(0).lower() == "and" and re.search(r"\bboth\b", m.group(0), re.I))      # "while a and b are both high" is one case
            rest = rest[m.end():]
        pair = pair or bool(re.search(r"\b(?:both|either|neither)\b", rest, re.I))
        parts = _cut(rest)
        best = parts if len(parts) > len(best) else best
    return {"parts": best, "times": times, "pair": pair}


def _is_word(name: str, text: str, m: re.Match) -> bool:
    """Is a port's name just the article "a" or "an" here (brief 492)? It is the port when it is written as one: in backticks, with an index or a value, or after "the", "port", "output"."""
    if name not in ("a", "an"):
        return False
    before, after = text[:m.start()], text[m.end():]
    return not ((before.endswith("`") and after.startswith("`")) or re.match(r"\s*(?:\[|=)", after) or re.search(r"\b(?:the|ports?|outputs?|signals?|pins?)\s+$", before, re.I))


def named(text: str, outputs: Iterable[str], loose: bool = False) -> list[str]:
    """The outputs that a text names. An output whose name is also a plain word ("stops") counts only where it stands like a name, not in "the pump stops";
    ``loose``: everywhere."""
    out = []
    for n in outputs:
        for m in re.finditer(r"(?<![\w.])" + re.escape(n) + r"(?![\w])", str(text)):
            if _is_word(n, str(text), m):
                continue
            if loose or not (n.isalpha() and n.islower() and n.endswith("s")) or _ARTICLE.search(text[:m.start()]):
                out.append(n)
                break
    return out


def one_of(text: str, output: str, outputs: Iterable[str]) -> bool:
    """Does a sentence of the customer's make one claim about this output, with every other claim in it plainly about another output?"""
    parts = [p for p in claims(text)["parts"] if named(p, outputs, True) or not re.match(r"(?i)(?:after|for|within|until|before|by|in|at|on)\b(?:\s+[\w.]+){1,4}$", p)]
    return len(parts) == 1 or (all(named(p, outputs, True) for p in parts) and sum(output in named(p, outputs, True) for p in parts) == 1)


def recorded(a: list, b: list) -> dict[str, Any]:
    """Of the recording on the delivered design and the one on the copy with the fault: ``first`` the outputs that differ on the first clock on which anything differs,
    ``later`` those that differ only after it (a consequence, perhaps), ``values`` every value an output of several bits took in either."""
    def ports(rows: list) -> dict[str, list]:
        m: dict[str, list] = {}
        for k, c, n, v in rows:
            if k == "port":
                m.setdefault(n, []).append((c, v))
        return m
    pa, pb = ports(a), ports(b)
    at: dict[str, int] = {}
    for n in sorted(set(pa) | set(pb)):
        x, y = pa.get(n, []), pb.get(n, [])
        if x != y:
            i = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
            at[n] = min(z[i][0] for z in (x, y) if i < len(z))
    t = min(at.values(), default=0)
    values = {n: sorted({int(v, 2) for _, v in [*pa.get(n, []), *pb.get(n, [])] if re.fullmatch("[01]+", v)}) for n in set(pa) | set(pb)
              if any(len(v) > 1 for _, v in [*pa.get(n, []), *pb.get(n, [])])}
    return {"first": sorted(n for n, c in at.items() if c == t), "later": sorted(n for n, c in at.items() if c != t), "values": values}


def _and(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _never(parts: list[str], outs: list[str], seen: list[dict]) -> list[tuple[str, str, int]]:
    """Claims about a value that the line's one output never took in the recordings: whatever was broken, it was not that."""
    if len(outs) != 1 or not all(outs[0] in r["values"] for r in seen):
        return []
    took = {v for r in seen for v in r["values"][outs[0]]}
    return [(p, outs[0], int(m.group(1))) for p in parts if (m := re.search(r"(?<![\w.,\[:])(\d+)(?![\w.%\]:]|,\d)(?!\s*(?:ns|us|ms|s|seconds?|minutes?|clocks?|cycles?|[kM]?Hz)\b)", p))
            and int(m.group(1)) not in took]


def cover(line: str, seen: list[dict[str, Any]], outputs: Iterable[str]) -> dict[str, Any]:
    """``{"cover": "whole"|"part"|"not known", "say": what to print, "broken", "clean": outputs whose one claim was broken}`` for a line and the recordings of those of its
    faults that the bench noticed."""
    c = claims(line)
    parts, outs = c["parts"], named(_ASIDE.sub(" ", str(line)), outputs)
    first = sorted({n for r in seen for n in r["first"]})
    later = {n for r in seen for n in r["later"]}
    either = bool(re.search(r"\bor\b", _LIMIT.sub("", _ASIDE.sub(" ", str(line))), re.I))
    per = {n: sum(n in named(p, outs) for p in parts) for n in outs}
    clean = [n for n in outs if n in first and per[n] == 1 and not c["times"] and not either]
    out = {"cover": WHOLE, "say": "", "broken": first, "clean": clean}
    if not seen:
        return {**out, "cover": UNKNOWN, "say": "the recordings do not say what was broken"}
    if len(parts) == 1 and not c["times"] and not c["pair"] and not either and len(outs) < 2:
        return {**out, "clean": first}
    if not first:
        return {**out, "cover": UNKNOWN, "say": "the line says more than one thing, and the record does not tell which was broken"}
    if len(outs) == len(parts) and sorted(clean) == sorted(outs):          # each claim has an output of its own, and each of them was broken
        return out
    same = [n for n in outs if n not in first and n not in later]
    if same:
        more = "" if len(clean) == len([n for n in outs if n in first]) and clean else "; the line says more than one thing of it, and the record does not tell which was broken"
        return {**out, "cover": PART, "say": f"{_and(first)} {'was' if len(first) == 1 else 'were'} broken, {_and(same)} {'was' if len(same) == 1 else 'were'} not{more}"}
    if gone := _never(parts, outs, seen):
        rest = [p for p in parts if p not in [g[0] for g in gone]]
        return {**out, "cover": PART, "say": f"not broken: {'; '.join(f'“{p}” ({n} never reached {v} in the recordings)' for p, n, v in gone)}"
                + (f"; broken: “{rest[0]}”" if len(rest) == 1 and not c["times"] and not either else "; which of the other parts was broken is not known")}
    return {**out, "cover": UNKNOWN, "say": "the line says more than one thing, and the record does not tell which was broken"}
