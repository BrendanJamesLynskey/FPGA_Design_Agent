#!/usr/bin/env python3
"""Brief 318: replay the four arms over the saved failure items and the pilot specs, score against the labels (rules in PREREG.md). No model call.

    FASTEMBED_CACHE_PATH=<dir> FDA_PROMPTS_DIR=<kb>/prompts FDA_PROMPTS_UNPINNED=1 PYTHONPATH=. python3 results/318_know_how_maps/replay.py --bank <knowledge repo>

Arms: A the current skill index (hybrid when fastembed and the bank's vectors are usable), B the map lookup (M2 for failure items, M1 for spec items), C B then A to
fill to six, D case-based leave-one-out over the other items' labels (same text index as A), D' the same with the neighbour from another source group.
Writes per_item.json (skill names only), scores.json and scores.md.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
K = 6
BOOT, SEED = 10000, 318
BOARD, PART = "kr260", "xck26-sfvc784-2LV-c"


def union_labels(a: list[str], b: list[str]) -> list[str]:
    return list(dict.fromkeys(list(a) + list(b)))


def recall(ret: list[str], labels: list[str]) -> float:
    return len(set(ret[:K]) & set(labels)) / min(K, len(labels))



def prec(ret: list[str], labels: list[str]) -> float:
    r = ret[:K]
    return len(set(r) & set(labels)) / len(r) if r else 0.0


def ci(vals: list[float], rng: random.Random) -> tuple[float, float, float]:
    n = len(vals)
    means = sorted(sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOT))
    return sum(vals) / n, means[int(0.025 * BOOT)], means[int(0.975 * BOOT) - 1]


def paired(x: list[float], y: list[float], idx_samples: list[list[int]]) -> tuple[float, float, float, float]:
    d = [a - b for a, b in zip(x, y)]
    n = len(d)
    means = sorted(sum(d[i] for i in s) / n for s in idx_samples)
    sd = statistics.pstdev(d) if n > 1 else 0.0
    return sum(d) / n, means[int(0.025 * len(means))], means[int(0.975 * len(means)) - 1], sd


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", type=Path, required=True)
    a = ap.parse_args()
    from agent.core import know_how_maps as km
    from agent.core.bank import LocalBank
    from agent.core.skill_index import BM25, RRF_K, local_encoder, open_index

    items = json.loads((HERE / "items.json").read_text())["items"]
    la, lb = json.loads((HERE / "labels_a.json").read_text()), json.loads((HERE / "labels_b.json").read_text())
    labels = {i["id"]: union_labels(la[i["id"]], lb[i["id"]]["skills"]) for i in items}
    cat = {r["name"] for r in json.loads((HERE / "catalogue.json").read_text())}
    bank = LocalBank(a.bank)
    idx = open_index(bank, BOARD, None, PART, encoder=local_encoder())
    info = {"index_mode": idx.mode, "stale_vectors": len(getattr(idx, "stale", []) or []), "catalogue": len(cat)}
    m1, m2 = km.load(a.bank)

    # arm D's index: the items' own texts, same tokeniser, BM25 and (when available) the same encoder, same fusion
    enc = idx.encoder if hasattr(idx, "encoder") else None
    texts = [i["text"] for i in items]
    bm = BM25(texts)
    vec = enc.embed(texts) if enc is not None else None

    def neighbour(pos: int, allowed_ids: list[int]) -> int | None:
        if not allowed_ids:
            return None
        scores = bm.scores(texts[pos])
        bm_rank = {j: r for r, j in enumerate(sorted(allowed_ids, key=lambda j: (-scores[j], j)))}
        vr: dict[int, int] = {}
        if vec is not None:
            q = enc.embed([texts[pos]], query=True)[0]
            vr = {j: r for r, j in enumerate(sorted(allowed_ids, key=lambda j: (-float(q @ vec[j]), j)))}

        def fused(j: int) -> float:
            s = 1.0 / (RRF_K + bm_rank[j]) if scores[j] > 0 else 0.0
            if j in vr:
                s += 1.0 / (RRF_K + vr[j])
            return s
        return max(allowed_ids, key=lambda j: (fused(j), -j))

    rows = []
    for pos, it in enumerate(items):
        text, lab = it["text"], labels[it["id"]]
        spec = it["kind"] == "spec"
        A = [h["name"] for h in idx.search(text, K)]
        lk = km.lookup_features if spec else (lambda t, m, c, k, by_evidence: km.lookup_failure(t, m2, c, k, by_evidence))
        B = lk(text, m1, cat, K, False)                      # the order PREREG states: key count, then name
        Bev = lk(text, m1, cat, K, True)                     # a tie-break by summed evidence was coded before the first scoring run: reported beside it
        C = list(dict.fromkeys(B + A))[:K]
        Cev = list(dict.fromkeys(Bev + A))[:K]
        same_kind = [j for j, o in enumerate(items) if j != pos and (o["kind"] == "spec") == spec]
        nj = neighbour(pos, same_kind)
        far = [j for j in same_kind if not set(items[j]["groups"]) & set(it["groups"])]
        nj2 = neighbour(pos, far)
        D = labels[items[nj]["id"]][:K] if nj is not None else []
        D2 = labels[items[nj2]["id"]][:K] if nj2 is not None else []
        rows.append({"id": it["id"], "kind": it["kind"], "labels": lab, "A": A, "B": B, "C": C, "Bev": Bev, "Cev": Cev, "D": D, "Dp": D2,
                     "D_neighbour": items[nj]["id"] if nj is not None else None, "Dp_neighbour": items[nj2]["id"] if nj2 is not None else None,
                     "map_keys": (km.features_in(text, m1) if spec else sum(km.keys_in(text, m2), []))})
    (HERE / "per_item.json").write_text(json.dumps(rows, indent=1) + "\n")

    arms = ["A", "B", "C", "D", "Dp", "Bev", "Cev"]
    out: dict = {"info": info, "k": K, "bootstrap": BOOT, "seed": SEED, "groups": {}}
    for kind, sel in (("failure", [r for r in rows if r["kind"] != "spec"]), ("spec", [r for r in rows if r["kind"] == "spec"])):
        n = len(sel)
        rng = random.Random(SEED)
        samples = [[rng.randrange(n) for _ in range(n)] for _ in range(BOOT)]
        g: dict = {"n": n, "mdd_assumed_sd_0.35": round(2.8 * 0.35 / math.sqrt(n), 3), "arms": {}, "paired_vs_A": {}}
        R = {m: [recall(r[m], r["labels"]) for r in sel] for m in arms}
        P = {m: [prec(r[m], r["labels"]) for r in sel] for m in arms}
        for m in arms:
            def bci(v):
                means = sorted(sum(v[i] for i in s) / n for s in samples)
                return round(sum(v) / n, 4), round(means[int(0.025 * BOOT)], 4), round(means[int(0.975 * BOOT) - 1], 4)
            g["arms"][m] = {"recall@6": bci(R[m]), "precision@6": bci(P[m]), "empty_lists": sum(1 for r in sel if not r[m])}
        for m in arms[1:]:
            d, lo, hi, sd = paired(R[m], R["A"], samples)
            g["paired_vs_A"][m] = {"recall_diff": round(d, 4), "ci95": [round(lo, 4), round(hi, 4)], "observed_sd": round(sd, 4)}
        # sensitivity: each labeller alone
        for tag, L in (("labeller_1_only", la), ("labeller_2_only", {k: v["skills"] for k, v in lb.items()})):
            g[tag] = {m: round(sum(recall(r[m], L[r["id"]]) for r in sel) / n, 4) for m in arms}
        # exploratory: items where the map has a key at all
        cov = [r for r in sel if r["B"]]
        g["map_coverage"] = {"items_with_a_map_answer": len(cov),
                             "recall_A_on_those": round(sum(recall(r["A"], r["labels"]) for r in cov) / len(cov), 4) if cov else None,
                             "recall_B_on_those": round(sum(recall(r["B"], r["labels"]) for r in cov) / len(cov), 4) if cov else None}
        out["groups"][kind] = g
    agree = [len(set(la[k]) & set(lb[k]["skills"])) / len(set(la[k]) | set(lb[k]["skills"])) for k in la]
    out["labeller_agreement"] = {"mean_jaccard": round(statistics.mean(agree), 4), "items_with_any_common_skill": sum(1 for x in agree if x > 0),
                                 "items": len(agree), "dropped_names_labeller_2": sum(len(v["dropped_not_in_catalogue"]) for v in lb.values())}
    (HERE / "scores.json").write_text(json.dumps(out, indent=1) + "\n")
    f = out["groups"]["failure"]
    flat = {"failure_items": f["n"], "spec_items": out["groups"]["spec"]["n"], "mdd": f["mdd_assumed_sd_0.35"], "labels_jaccard": out["labeller_agreement"]["mean_jaccard"],
            "empty_lists_B": f["arms"]["B"]["empty_lists"], "leakage_removed": 9}
    for m in ("A", "B", "C", "D", "Dp"):
        flat[f"recall_{m}"] = round(f["arms"][m]["recall@6"][0], 3)
        flat[f"precision_{m}"] = round(f["arms"][m]["precision@6"][0], 3)
    for m in ("B", "C", "D", "Dp"):
        flat[f"diff_{m}"] = round(f["paired_vs_A"][m]["recall_diff"], 3)
    (HERE / "summary.json").write_text(json.dumps(flat, indent=1) + "\n")
    md = ["# Brief 318 scores (generated by replay.py)\n", f"Index mode: {info['index_mode']}, stale vectors {info['stale_vectors']}, catalogue {info['catalogue']}. "
          f"Labeller agreement: mean Jaccard {out['labeller_agreement']['mean_jaccard']}, {out['labeller_agreement']['items_with_any_common_skill']} of {out['labeller_agreement']['items']} items share a skill.\n"]
    for kind, g in out["groups"].items():
        md.append(f"\n## {kind} items (n = {g['n']}; minimum detectable difference {g['mdd_assumed_sd_0.35']})\n")
        md.append("| Arm | recall@6 (95 % interval) | precision@6 (95 % interval) | empty lists |\n|---|---|---|---|")
        for m, v in g["arms"].items():
            r, p = v["recall@6"], v["precision@6"]
            md.append(f"| {m} | {r[0]:.3f} ({r[1]:.3f} to {r[2]:.3f}) | {p[0]:.3f} ({p[1]:.3f} to {p[2]:.3f}) | {v['empty_lists']} |")
        md.append("\n| Arm minus A | recall difference | 95 % interval | observed SD |\n|---|---|---|---|")
        for m, v in g["paired_vs_A"].items():
            md.append(f"| {m} | {v['recall_diff']:+.3f} | {v['ci95'][0]:+.3f} to {v['ci95'][1]:+.3f} | {v['observed_sd']} |")
    (HERE / "scores.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
