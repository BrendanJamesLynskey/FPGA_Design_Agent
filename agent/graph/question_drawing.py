"""Brief 464: the small drawing beside an interview question, made by code from a description. Plain black-on-white SVG that prints.

A description is ``{"type": "timing", "rows": [{"name": "BTNC", "wave": "00111000"}]}``: each character of a wave is one equal step, ``0`` low, ``1`` high,
``x`` not known, ``.`` as before. Or ``{"type": "boxes", "ordered": true, "rows": [{"name": "A", "cells": ["floor 1", "floor 3"]}]}``: cells side by side, for an
order (arrows between them) or a position (none). ``note`` is one line below. A row that belongs to a choice begins with its letter ("A: LED[0]")."""

from __future__ import annotations

from html import escape
from typing import Any

MAX_ROWS, MAX_STEPS, MAX_CELLS, MAX_NAME, MAX_CELL, MAX_NOTE = 8, 40, 16, 22, 14, 90


def problems(d: Any) -> list[str]:
    if not isinstance(d, dict) or d.get("type") not in ("timing", "boxes"):
        return ["type is timing or boxes"]
    rows = d.get("rows")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS or not all(isinstance(r, dict) and isinstance(r.get("name"), str) and 0 < len(r["name"]) <= MAX_NAME
                                                                               for r in rows):
        return [f"1 to {MAX_ROWS} rows, each with a name of at most {MAX_NAME} characters"]
    if not isinstance(d.get("note") or "", str) or len(d.get("note") or "") > MAX_NOTE:
        return [f"a note of at most {MAX_NOTE} characters"]
    if d["type"] == "timing":
        w = [r.get("wave") for r in rows]
        if not all(isinstance(x, str) and x and set(x) <= set("01x.") and x[0] != "." for x in w) or len({len(x) for x in w}) != 1 or not 2 <= len(w[0]) <= MAX_STEPS:
            return [f"waves of one length, 2 to {MAX_STEPS} steps of 0, 1, x or ."]
    elif not all(isinstance(r.get("cells"), list) and 1 <= len(r["cells"]) <= MAX_CELLS and all(isinstance(c, str) and len(c) <= MAX_CELL for c in r["cells"]) for r in rows):
        return [f"1 to {MAX_CELLS} cells of at most {MAX_CELL} characters"]
    return []


def _text(x: float, y: float, t: str, anchor: str = "start", size: int = 12) -> str:
    return f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" font-size="{size}">{escape(t)}</text>'


def svg(d: dict[str, Any]) -> str:
    """The drawing. Raises ValueError on a description that :func:`problems` refuses."""
    if bad := problems(d):
        raise ValueError("; ".join(bad))
    rows, left, h = d["rows"], 12 + 7.2 * max(len(r["name"]) for r in d["rows"]), 34
    body: list[str] = []
    if d["type"] == "timing":
        n = len(rows[0]["wave"])
        step = max(12.0, min(28.0, 420 / n))
        width = left + n * step + 10
        for i in range(n + 1):
            body.append(f'<line x1="{left + i * step:g}" y1="6" x2="{left + i * step:g}" y2="{len(rows) * h + 4}" stroke="#ccc" stroke-width="0.5"/>')
        for k, r in enumerate(rows):
            hi, lo, at, path = k * h + 11, k * h + 31, "", ""
            for i, c in enumerate(r["wave"]):
                now, x = at if c == "." else c, left + i * step
                y = {"1": hi, "0": lo, "x": (hi + lo) / 2}[now]
                if now == "x":
                    body.append(f'<rect x="{x:g}" y="{hi}" width="{step:g}" height="{lo - hi}" fill="#ddd"/>')
                path += (f"M{x:g} {y:g}" if not at else f"V{y:g}") + f"H{x + step:g}"
                at = now
            body += [_text(4, k * h + 26, r["name"]), f'<path d="{path}" fill="none" stroke="#000" stroke-width="1.6"/>']
    else:
        cell = 14 + 7.0 * max([2, *(len(c) for r in rows for c in r["cells"])])
        gap = 18 if d.get("ordered") else 0
        width = left + max(len(r["cells"]) for r in rows) * (cell + gap) - gap + 10
        for k, r in enumerate(rows):
            y = k * h + 8
            body.append(_text(4, y + 16, r["name"]))
            for i, c in enumerate(r["cells"]):
                x = left + i * (cell + gap)
                body += [f'<rect x="{x:g}" y="{y}" width="{cell:g}" height="24" fill="none" stroke="#000"/>', _text(x + cell / 2, y + 16, c, "middle")]
                if gap and i:
                    body.append(f'<path d="M{x - gap + 2:g} {y + 12}H{x - 3:g}m-5 -4l5 4l-5 4" fill="none" stroke="#000"/>')
    height = len(rows) * h + 10
    if d.get("note"):
        height += 18
        width = max(width, 8 + 6.4 * len(d["note"]))
        body.append(_text(4, height - 6, d["note"], size=11))
    names = escape(", ".join(r["name"] for r in rows), quote=True)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height}" width="{width:g}" height="{height}" role="img" '
            f'aria-label="Drawing: {names}" font-family="sans-serif" fill="#000">' + "".join(body) + "</svg>")
