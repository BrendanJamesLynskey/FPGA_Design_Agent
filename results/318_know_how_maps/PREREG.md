# Brief 318: know-how maps, tested on saved failures: pre-registration

Written 2026-12-14 (stamped from `date` at commit), before any map is built and before any retrieval is scored. Code, data and replay only: no Vivado, no board, no live agent run.

## Question

Does a deterministic map, read by code from facts the flow already has, pick the right know-how better than the current skill index (`agent/core/skill_index.py`, BM25 plus vectors)?

- **M1, feature map:** a design feature found in the spec (async FIFO, clock mux, generated clock, GTH lane, AXI-Lite, DMA, ...) to skills.
- **M2, failure map:** a gate failure code (`EXC-IGNORED`, `TIMING-24`, `STD-CLK-01`, `RPT-*`, check names) to skills.

Not tested: a graph database, GraphRAG over prose, a map of fact to skill to tool version to record (a maintenance tool; noted as a follow-up only).

## Test set

Two kinds of item. An item is one text and its labels; nothing else about it is used by any arm.

**Failure items** (scored for M2 and for arms A, C, D), extracted by `results/318_know_how_maps/extract_items.py` from the saved records, in this order:

1. 307 and 310 (`results/307_failed_pilots_cc`, `results/310_failed_pilots_rerun`, 18 runs): per run, from `summary.json` and `run_record.json`:
   - the stop text (`stop`) of every run that stopped (not the stage 9 pause), kind `stop`;
   - every line of `stop_detail.last_fails` and of `stop_detail.last_failed_gate.fails`, kind `line`;
   - every line of `routing_events[*].text` where `event` is `report_gates_checked` and `blocked` is true, kind `line`;
   - every name in `run_record.final_gates_json.failed_gates`, kind `gate` (text: the gate name with its words spaced).
2. 309-repro (`results/309_pilot_stop_causes/recheck.json`): the `text` lines of each row (the checker's recorded message). The rows' `mixed_finding_constructed` text is a constructed finding, not a record, and is left out.
3. OOC records of 312 and 313 (`results/312_lutram_fifo_segmentation/records_followup/gate_verdicts.json`, `results/313_cg_overridden_cdc_rows/records/gate_verdicts.json`): every distinct failure code in a verdict with `pass: false`, as the item `gate code <CODE> in an out-of-context synthesis of a distributed-RAM async FIFO`, and one item per distinct `ignored_rows_failed` row text found in that record's `exceptions_ignored_rows.txt` (cut to 300 characters).

**Deduplication.** Key = the text lower-cased, every token containing `/` replaced by `<path>`, every run of digits replaced by `0`, whitespace collapsed, cut to 140 characters. Items with one key are one item; its `sources` lists every record it came from. Order and ids follow first appearance in the order above. If the deduplicated failure set exceeds 150 items, a random sample of 150 is drawn with `random.Random(318)` over the id-sorted list; otherwise all are used (the count is logged before labelling).

**Spec items** (scored for M1 and the same arms): `pilots/209/p1_clkmeter` to `p6_glitchfree_mux`, file `spec.md`, text cut to 6000 characters. The brief names `spec.yaml`; the pilot designs have only `spec.md` (the clarify stage writes `spec.yaml` and the saved records do not keep it), so the six `spec.md` files are the spec items. Six is too few for a conclusion; the M1 result is descriptive.

## Labels

A label is the skill names a reviewer would load for the item, 1 to 6 names from one catalogue: the 194 skills of the bank for `--board kr260 --part xck26-sfvc784-2LV-c` (`open_index` catalogue), the board of the pilots. No skill content goes into the public repo, only names.

- **Labeller 1 (this executor, Sonnet 5.5)** decides from the item text, the merged brief's report and the fix that followed (reports 307, 309, 310, 312, 313; the diff of the fix). `labels_a.json`, committed before any map exists.
- **Labeller 2 (a different model, Opus 5.5)**: one `claude -p` call per item, isolated as in `_handoff/subscription_pseudo_api_directions.md` (empty temporary `HOME` and config dir, no tools, no MCP, no settings, pinned CLI copy, `--max-turns 1`), subscription login only, `apiKeySource` recorded per call and required to be `none`. It sees the item text and the catalogue (name, section, description), not labeller 1's labels, not the fix. The calls run one at a time; the count is logged before the first. `labels_b.json`.
- Agreement: mean Jaccard per item and the share of items with at least one common skill. **Labels used for scoring = the union of both**, capped for recall at 6 (below). Skill names outside the catalogue in a reply are dropped and counted.

## Arms (each returns an ordered list; scored on its first 6)

- **A**: `skill_index` hybrid search (BM25 plus `BAAI/bge-small-en-v1.5` vectors from the bank's `indexes/`, via `open_index`), the item text as the query, top 6. If the vectors cannot be used, BM25 alone is the arm and the README says so.
- **B**: the map lookup. M2 for a failure item: the gate codes and gate names found in the text by a fixed regular expression, looked up in `maps/m2_failure_codes.yaml`; M1 for a spec item: feature detectors on the spec text, looked up in `maps/m1_features.yaml`. Skills ordered by the number of independent entries that name them, then by name. No other signal. An item with no code or feature gets an empty list.
- **C**: B, then A's list (skipping names already present) to fill to 6.
- **D**: case-based, leave one out. The most similar other item by the same text index as A (BM25 plus vectors over the other items' texts), its labels (the union) are returned, up to 6. It uses other items' labels only, never its own. **D'** (sensitivity): the same, but the neighbour must come from another source group (a different design, or a different brief for OOC records). A claim for D needs both D and D' to clear the rule.

## Measures

- **recall@6** = hits / min(6, number of labels); **precision@6** = hits / number returned (0 when none returned). Per arm, mean over items, with a 95 % percentile bootstrap interval over items (10,000 resamples, `random.Random(318)`), and the paired difference from A with its interval from the same resamples.
- **Minimum detectable difference**: for paired recall differences at 80 % power and two-sided 5 %, MDD = 2.8 x SD / sqrt(n), with SD = 0.35 assumed per item (set before scoring; the observed SD is reported afterwards as a check). The value for the actual n is written into `PREREG_ADDENDUM.md` when the items are fixed, before the maps exist.
- Failure items and spec items are reported separately; the decision rule reads the failure items.

## Leakage rule

Maps are built from skill front matter, skill text, `SECTIONS.yaml`, the family matrix and the gate-code documentation (`flow/checks`, `docs/`), **not** from the labelled failures. Every map entry carries a source (skill path, matrix row or doc line). Mechanical derivation is preferred: a code maps to the skills whose text names it. An entry that can only be justified by a labelled failure is left out, and counted in `README.md`. The map author and labeller 1 are the same agent; that is a stated limit, and the second labeller and the source rule are the guard.

## Decision rule

Wiring the maps into the flow (forced loading at a stage, repair-time skill loading) is recommended only if B, C or D (and D') beats A on failure-item recall@6 by more than the minimum detectable difference, the paired interval excluding zero. Otherwise the report says plainly that there is no detectable gain. The maps are not wired into the live flow in this brief.

## Usage

`_handoff/usage_check.sh` at the start and about every 30 minutes; stop at 25 % weekly with `BLOCKED: usage` after committing and updating `_handoff/fpga_agent/progress/318.log`. Reading at the start: 5 %.
