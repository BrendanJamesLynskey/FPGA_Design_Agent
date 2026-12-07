# Brief 291: site review fixes

Source: `_handoff/fpga_agent/site_review_2026-12-07.md`. Branch `b291-review`, one PR.

## Done

Each finding as fixed, left, or judged wrong.

| Finding | Outcome | Reason |
|---|---|---|
| F1 traceability clause printed twice | fixed | Dropped `not_run` from the label loop in `flow/trace_v1.py` `summary_line()`; the `nop` block states it once. Test `flow/tests/test_291_summary_line.py`. Matrices, 14 VERIFIED records and site data regenerated. |
| F2 crc32_step README | left | Excluded by the brief (PR #418 changes it). |
| F3 "second reader has not yet run" | fixed | #411 and #406 entries now say what the blind second reader found; figures are placeholders read from the two `second_reader/scores_*.json` files. No changes entries added for #410 and #412 (see F10). |
| F4 #414 over-claim | fixed | Entry now states the control median on the Artix parts (from the README), the largest difference, and that 28 of the 31 losses are beyond the control spread and the rest are inside it. |
| F5 we/our/ours | fixed in sources, partly left | Reworded in site sources, the generators (`agent_arch.py` "by" values now "own", `agent_page.py`, `build.py`, `verification.py` headings "(own)"), `flow/checks/__init__.py` check summaries, `axi_tx/report.py` and `results/59a_axi_tx/hero.json` (one caption). Left: "a raw link layer of our own" and "(JTAG mode for our use)", which come from skill text in the private knowledge bank (planner to fix there). Code comments and docstrings were not touched. |
| F6 plurals | fixed | `flow/verified.py` (stale items, evidence items) and `site/catalogue_pages.py` ("1 of 1 agent run passed"), in the generators. |
| F7 roles called one after another | fixed | "by default one after another". |
| F8 hidden tests "0 of 0" | fixed | New helper `hid()` in `site/build.py` and the same in `catalogue_pages.py`: "bench did not start (counts as failed)". |
| F9 seed with separators | fixed | `eval.seed_text` in `site/export.py`, used on the results page. |
| F10 missing changes entries | left | The changes page has no rule that every merged PR gets an entry (30 PRs in `merged_prs.json` have none; `site/changes.py` only requires that listed PRs be in the snapshot). #394, #410, #412 not added. |
| F11 "61 sections" | fixed | `packs()` in `site/export.py` now computes sections (61 distinct names) and units (42) from `knowledge/PACKS.md` instead of a hard-coded 61; home, why and how say "42 units and 61 section names". |
| F12 after-the-fact wording | fixed per owner decision | "A second prompt, written after seeing that result, roughly halved ..." became "A second prompt roughly halved the pointless questions; that result is exploratory." No criterion or number changed. Other disclosures (story, verification) left as honest disclosures. |
| F13 "a leave leave" | fixed | The text lives in committed `results/b63d/formal.json` and a test; the generator `site/verification.py` rewrites it to "a report followed by a leave message". |
| F14 DMA skills "not yet at the pin" | left | The reviewer found it correct today; it goes stale only at the next skills re-pin. |

Added: changes entry for this PR (#423 assumed; check the number), `merged_prs.json` line, README row, journal line.

## How it was verified

- `flow/tests/test_291_summary_line.py`, `flow/tests/test_116_traceability.py`, `flow/tests/test_125_lean_tier.py`: all pass except `test_the_driver_feeds_the_checker_back_and_stops_when_it_builds`, which needs the Lean toolchain (`lake` is not installed on this PC; unrelated to this change).
- `site/export.py` and `site/build.py` regenerated; `pytest site/tests`: 188 passed, 2 skipped. Agent and flow tests (`agent/tests/test_267_documents.py`, `test_116_traceability.py`, `test_291_summary_line.py`, verified and trace tests, with `FDA_PROMPTS_DIR` at the KB worktree at 57dc8ca, removed afterwards): 166 passed. `python flow/doccheck.py --check --strict`: exit 0. CI run queued for the head SHA on PR #423.

## Illustrative

None; wording and counting only. No measured figure changed.

## Known gaps

- Skill text with "our" in the knowledge bank is not fixed here.
- If PRs #418 to #422 merge first, `site/data/*.json`, `site/public/*` and `site/changes/*` need a merge of main and a regeneration.

## Gotchas

- `flow.verified --all` rewrites the `git_commit` stamp in every record; only the 14 records whose content changed were kept.
- A typed "-7" (Artix-7) in a changes entry is refused by the placeholder rule.

## Follow-ups for the planner

- Fix the two knowledge-bank skill phrases above.
- F10 decision: whether #394, #410 and #412 should get changes entries (no rule requires it).

## Course impact

None.
