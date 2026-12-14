# Brief 318: two small know-how maps, tested on saved failures

Plain headline: **a lookup from a gate code or a design feature to the right skills did not pick better than the current skill index on 43 saved pilot failures (map alone 0.085 recall at six against 0.381 for the index; map then index 0.396; minimum detectable difference 0.149), so nothing is wired into the flow.** A case-based lookup (return the labels of the most similar other failure) scored 0.679 when any other failure could be the neighbour, but 0.485 when the neighbour had to come from a different design, and that second figure is below the pre-registered threshold.

Code: `agent/core/know_how_maps.py` (build, load, validate, lookup), tests `agent/tests/test_318_know_how_maps.py`. Maps (private knowledge repo, PR 128, commit `30c1ad5576508fa2ba70760255b838027eed829a`): `maps/m1_features.yaml`, `maps/m2_failure_codes.yaml`. Pre-registration: [PREREG.md](PREREG.md) and [PREREG_ADDENDUM.md](PREREG_ADDENDUM.md). Report: [reports/318_know_how_maps_report.md](../../reports/318_know_how_maps_report.md). Related structures compared first: [related_structures.md](related_structures.md).

## What was done

- **Order of events (UTC, from commit times):** PREREG `eaa504a0f` 10:58; items, catalogue and labeller 1's labels `f72d008cb` 11:00; labeller 2's labels `d3c17d0d8` 11:02; related structures `616b890fd`; the maps and loader after that (knowledge commit `30c1ad5` 11:09); scoring `d32b0a4f4` 11:10. The labels were fixed before any map existed.
- **Items:** 43 failure items (stop texts, failing gate lines and gate names from the saved records of briefs 307 and 310, the recorded finding texts of 309, and the failure codes and ignored-exception rows of the out-of-context records of 312 and 313; deduplicated by a key described in the PREREG) and 6 spec items (the `spec.md` of pilots p1 to p6; the pilots have no `spec.yaml` in any record). Source group per item in `items.json`.
- **Labels:** the skills a reviewer would load, 1 to 6 per item, from the 194 skills of the bank for the KR260 part. Labeller 1: this executor (Sonnet 5.5), from the item text and the merged briefs' reports and fixes. Labeller 2: Opus 5.5, blind, 49 calls one at a time through the subscription login, isolated as in the pseudo-API directions: `apiKeySource` was `none` in all 49, pinned CLI 2.1.321, the served model `claude-opus-5-5` in all 49, 0 names outside the catalogue; Claude Code's cost estimate 0.71 USD in total (an estimate, not a bill). Agreement: mean Jaccard 0.421, 48 of 49 items share at least one skill. Scoring uses the union.
- **Arms:** A the current index (hybrid: BM25 plus `bge-small-en-v1.5` vectors; the bank's vectors were stale for 77 of the 194 skills, which the index searches by BM25 alone as designed; fastembed 0.9.1); B the map lookup (M2 for failure items, M1 for specs; skills ordered by the number of keys that name them, then by name); C B then A to fill to six; D case-based leave-one-out, and D' with the neighbour from another source group; Bev and Cev are B and C with a finer tie-break (summed evidence), a sensitivity added after a first scoring run (PREREG_ADDENDUM, amendment 2).
- **Maps:** M2 has 90 codes and 16 gates, each skill edge a skill whose text names the code (ranges such as `TIMING-6/7/8` counted), each code a code that this repository's documentation or flow code mentions, the owning stage from the "Loops back to" column of `docs/methodology.md`; gates come from the gate table of `docs/debug_playbook.md`. M1 has 19 features (a detector over the spec text, `SECTIONS.yaml` ids and terms), 307 skills in the bank in all. Validator: an unknown skill, code, gate or section, a missing source, or a code the repository never mentions, fails.

## Results (43 failure items; `scores.md`, `scores.json`, `per_item.json`)

| Arm | recall@6 (95 % interval) | precision@6 (95 % interval) | empty lists | difference from A in recall (95 % interval) |
|---|---|---|---|---|
| A, current index | 0.381 (0.327 to 0.434) | 0.380 (0.326 to 0.434) | 0 | |
| B, map alone | 0.085 (0.039 to 0.140) | 0.134 (0.058 to 0.221) | 22 | -0.295 (-0.369 to -0.217) |
| C, map then index | 0.396 (0.342 to 0.450) | 0.395 (0.341 to 0.450) | 0 | +0.015 (-0.019 to +0.058) |
| D, case-based, leave one out | 0.679 (0.593 to 0.764) | 0.678 (0.593 to 0.764) | 0 | +0.298 (+0.209 to +0.388) |
| D', neighbour from another source group | 0.485 (0.392 to 0.578) | 0.484 (0.392 to 0.578) | 0 | +0.105 (+0.019 to +0.186) |
| Bev (finer tie-break) | 0.097 | 0.145 | 22 | -0.284 (-0.362 to -0.202) |
| Cev | 0.408 | 0.407 | 0 | +0.027 (-0.008 to +0.070) |

- **Minimum detectable difference** (stated before scoring, assumed SD 0.35): 0.149. With the observed SD of each paired difference (0.129 for C, 0.283 for D') it would be 0.055 and 0.121; the conclusions do not change (D' is +0.105).
- **Decision rule** (B, C or D, and D', must beat A by more than the minimum detectable difference): **not met.** B is worse than A, C is no better (+0.015), D clears the threshold but D' does not. No wiring is recommended.
- **Why B is weak.** The map had an answer for 21 of 43 items (13 carry `EXC-IGNORED`, the rest a gate name or `TIMING-24` or `STD-CLK-01`); on those 21 its recall was 0.175 against 0.446 for the index. 22 items hold no code or gate the documentation names (the stop texts, `RPT-LL-02`, `FDA-CON-7` and `-8`, the resource-range lines): no skill's text names `RPT-LL-02` or `FDA-CON-7`, so the map correctly has no entry, and the reviewers' labels favour process skills (constraints, timing-report reading, exception rules) that name no code.
- **Spec items (6, descriptive only; minimum detectable difference 0.400):** recall A 0.417, B 0.139, C 0.139, D 0.361 (D equals D' here), difference from A for B -0.278 (-0.389 to -0.194). Every pilot spec matched the `gt_transceiver` feature and the CDC feature, so M1 returned the same GTH and crossing skills for all six.
- **Each labeller alone** (`scores.json`, `labeller_1_only`, `labeller_2_only`): the same order of arms in both (failure items, A, B, C, D, D'): labeller 1 0.331, 0.073, 0.338, 0.628, 0.412; labeller 2 0.298, 0.074, 0.317, 0.510, 0.374.
- **Leakage count: 9** entries removed from M1 because they could only have come from the wording of a labelled spec (one feature and eight detector fragments); no M2 entry was written by hand, so none was removed there.

## Records

- `PREREG.md`, `PREREG_ADDENDUM.md` (items fixed, minimum detectable difference, amendment 2), `related_structures.md`.
- `extract_items.py` to `items.json` (49 items, sources and groups); `catalogue.json` (194 skills: name, axis, section, description, no skill body); `make_labels_a.py` to `labels_a.json`; `label_blind.py` to `labels_b.json` and `label_calls.jsonl` (49 calls: requested and served model, CLI version, `apiKeySource`, tokens, cost estimate, wall time, exit code; no token).
- `replay.py` to `per_item.json` (labels and each arm's six names per item, skill names only), `scores.json`, `scores.md`, `summary.json`.
- Maps and their hashes (names and hashes only, the files are in the private repo): `maps/m1_features.yaml` sha256 `cecb22d4238229dadbd90b7f5a9a83d757272ae37803fe8351764baef7a17513`, `maps/m2_failure_codes.yaml` sha256 `fc3c8496f3fc09c607a2bfb09db230e59cc0b8e77f1f27f540ac593c8c2ced8e`, knowledge commit `30c1ad5576508fa2ba70760255b838027eed829a` (also in `knowledge/PACKS.md`).

## Known gaps and limits

- **The map author and labeller 1 are the same agent**, and had read the failures; the guards are the source rule (every edge carries a source, most are derived by text mention), the second labeller, and the leakage count. Opus 5.5 saw the catalogue descriptions, which arm A also indexes, so labels may favour what a description-based search finds; this helps A and B alike.
- **43 items from three pilot designs and one out-of-context study are not 43 independent cases.** The intervals resample items, so they are narrower than a resample over source groups would give. D's leave-one-out neighbours are often sibling lines of one failure; D' is the fairer figure.
- The saved records cut each failing line at 200 characters and hold the last failing gate of a stop, not every visit's gate output. Spec items come from the pilots' `spec.md`, not a clarified `spec.yaml`.
- One catalogue (KR260, `xck26`) for every item, including the two 312/313 families measured on both parts; one board and one family tested.
- A is given the whole item text as its query; a role would call the index with a shorter query it wrote. B's owner field (the stage that owns a code) was not scored.
- `label_blind.py` was edited after the 49 labelling calls, only to call the repository's shared `claude` argv builder (a gate test forbids a second one); the calls themselves, and `label_calls.jsonl`, are from the earlier version, which built the same flags. One further test call of the new version (reply `ok`, `apiKeySource` none, served `claude-opus-5-5`) was made and is not in the log.
- The first scoring run used a tie-break the PREREG did not state; both orders are reported (Bev, Cev).
- Not tested: the third map (fact, skill, tool version, record; a maintenance tool), any wiring, any live run.

## Reproduce

From the repository root, with the knowledge repository checked out at the commit above (maps included), and `fastembed` with the `BAAI/bge-small-en-v1.5` cache in `FASTEMBED_CACHE_PATH` (without it, arm A is BM25 alone and the numbers differ):

```
export FDA_PROMPTS_DIR=<knowledge>/prompts FDA_PROMPTS_UNPINNED=1 FASTEMBED_CACHE_PATH=<model cache>
PYTHONPATH=. python3 results/318_know_how_maps/extract_items.py
PYTHONPATH=. python3 results/318_know_how_maps/replay.py --bank <knowledge>
python -m pytest agent/tests/test_318_know_how_maps.py
```

`label_blind.py` needs the owner's subscription login and re-calls Opus 5.5; the committed `labels_b.json` is the record. To rebuild the maps: `agent.core.know_how_maps.build(<knowledge>, <this repository>)`, then `python -m agent.core.know_how_maps validate --bank <knowledge>` (the command line needs the agent's access key).
