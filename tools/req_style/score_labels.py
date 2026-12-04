"""Briefs 269 and 277: precision and recall of flow/req_style.py per rule against hand labels (the labels are private: pass the file's path; only counts are written).

    python tools/req_style/score_labels.py <labels.json> <sample.json> [--out results/269_requirements_style/scores.json]

``sample.json`` is the 40-row sample the PREREG describes (random.Random(269).sample over the corpus rows sorted by (design, id)); ``--draw`` writes it.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import req_style as S  # noqa: E402


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def draw(path: Path, seed: int = 269, n: int = 40, exclude: Path | None = None) -> None:
    """``random.Random(seed).sample(rows, n)`` over the corpus rows sorted by (design, id); with ``exclude`` (a sample file) those rows are removed first
    (brief 277: seed 277, 60 rows, excluding the seed-269 sample). The defaults reproduce the brief-269 sample."""
    rows = []
    for d in S.corpus_designs(ROOT):
        for r in S.design_rows(d):
            rows.append({"design": str(d.relative_to(ROOT)), **r})
    rows.sort(key=lambda r: (r["design"], r["id"]))
    if exclude is not None:
        gone = {(r["design"], r["id"]) for r in json.loads(exclude.read_text())}
        rows = [r for r in rows if (r["design"], r["id"]) not in gone]
    path.write_text(json.dumps(random.Random(seed).sample(rows, n), indent=1))


def score(labels: dict, sample: list[dict], key: str = "breaks") -> dict:
    by = {(r["design"], r["id"]): set(r.get(key, r["breaks"])) for r in labels["rows"]}
    ears_lab = {(r["design"], r["id"]): r["ears"] for r in labels["rows"]}
    res = {}
    ears_agree = 0
    for code in S.CODES[:9]:
        tp = fp = fn = tn = 0
        for r in sample:
            key = (r["design"], r["id"])
            got = any(f.rule == code for f in S.check_text(r["id"], r["text"]))
            want = code in by[key]
            tp += got and want
            fp += got and not want
            fn += (not got) and want
            tn += (not got) and not want
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        res[code] = {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "labelled_positives": tp + fn, "precision": None if prec is None else round(prec, 3),
                     "precision_ci95": wilson(tp, tp + fp), "recall": None if rec is None or tp + fn < 5 else round(rec, 3),
                     "recall_ci95": wilson(tp, tp + fn) if tp + fn >= 5 else None, "recall_claimed": tp + fn >= 5}
    for r in sample:
        ears_agree += S.classify_ears(r["text"]).pattern == ears_lab[(r["design"], r["id"])] and S.classify_ears(r["text"]).form
    return {"sample": len(sample), "rules": res, "ears_agreement": {"agree": int(ears_agree), "of": len(sample)}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("labels", nargs="?")
    ap.add_argument("sample")
    ap.add_argument("--draw", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--seed", type=int, default=269, help="with --draw: the sample seed (269 for brief 269, 277 for brief 277)")
    ap.add_argument("--n", type=int, default=40, help="with --draw: the sample size")
    ap.add_argument("--exclude", help="with --draw: a sample file whose rows are removed before drawing")
    ap.add_argument("--key", default="breaks", help="breaks (pass 1, the pre-registered score) or breaks_pass2 (after adjudication)")
    a = ap.parse_args()
    if a.draw:
        draw(Path(a.sample), a.seed, a.n, Path(a.exclude) if a.exclude else None)
        return 0
    res = score(json.loads(Path(a.labels).read_text()), json.loads(Path(a.sample).read_text()), a.key)
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    for c, r in res["rules"].items():
        print(c, {k: r[k] for k in ("tp", "fp", "fn", "tn", "precision", "recall")})
    print("EARS", res["ears_agreement"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
