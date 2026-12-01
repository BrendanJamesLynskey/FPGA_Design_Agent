"""Brief 264: every published requirement carries a rationale entry, and no entry names a requirement that does not exist."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))

import rationale  # noqa: E402

DATA = SITE / "data"


def _published():
    out = {}
    for p in sorted((DATA / "tasks").glob("*.json")):
        d = json.loads(p.read_text())
        out[d["id"]] = [r["id"] for r in d["requirements"]]
    for g in json.loads((DATA / "traceability.json").read_text())["content"]["designs"]:
        out[g["design"]] = [r["id"] for r in g["requirements"]]
    out["worked_kr260"] = [r["id"] for r in json.loads((DATA / "kr260.json").read_text())["requirements"]]
    return out


def test_every_published_requirement_has_a_rationale_and_no_other_does():
    pub = _published()
    for ex, ids in pub.items():
        assert sorted(rationale.load(ex)) == sorted(ids), ex
    files = {p.stem for p in (DATA / "rationale").glob("*.yaml")}
    assert files == set(pub), sorted(files ^ set(pub))


def test_published_data_carries_the_rationale():
    for p in (DATA / "tasks").glob("*.json"):
        for r in json.loads(p.read_text())["requirements"]:
            assert "rationale" in r, (p.name, r["id"])


def test_missing_and_stray_entries_fail():
    with pytest.raises(rationale.RationaleError):
        rationale.attach("worked_kr260", [{"id": "R1"}])          # R2..R7 have entries with no requirement
    with pytest.raises(rationale.RationaleError):
        rationale.attach("worked_kr260", [{"id": f"R{i}"} for i in range(1, 9)])   # R8 has no entry


def test_post_hoc_is_labelled_with_its_date():
    R = rationale.load("worked_kr260")["R1"]
    h = rationale.drawer("R1", R)
    assert "written after the fact, 2026-12-01" in h and "<details" in h and "Why requirement R1" in h
