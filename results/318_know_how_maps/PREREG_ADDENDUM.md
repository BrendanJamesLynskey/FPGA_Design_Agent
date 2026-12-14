# Brief 318: pre-registration addendum 1 (items fixed, before any map exists)

Stamped from `date` at commit. Written after `extract_items.py` ran and labeller 1 labelled; no map exists and nothing has been scored.

- **Items:** 43 failure items after deduplication (no sampling needed: under 150) and 6 spec items (`items.json`; sources and groups per item). The extractor had a bug on its first run (it iterated the characters of a string-valued `text` field); fixed by `as_list` before any labelling.
- **Catalogue:** 194 skills (`catalogue.json`: name, axis, section, description), knowledge bank commit `4ddac5a` (main at the start of the brief), board `kr260`, part `xck26-sfvc784-2LV-c`.
- **Labeller 1:** `labels_a.json`, written by `make_labels_a.py`, 1 to 6 names per item, all in the catalogue.
- **Labeller 2 calls:** 49 (one per item), Opus 5.5, one at a time. Under the 150 cap.
- **Minimum detectable difference** (formula in `PREREG.md`, SD 0.35 assumed): failure items n = 43: **0.149** in recall@6; spec items n = 6: **0.400** (the spec result is descriptive only).
- **Unit of dependence:** the 43 failure items are not independent (many come from one stop or one brief; groups are recorded). The bootstrap resamples items, so its intervals are narrower than a resample over source groups would give; the README says so.

## Amendment 2 (stamped at commit; after the maps were built, after one scoring run, before any further change to a map or a label)

Recorded because two things happened out of the order the PREREG describes, and the report says so.

- **Tie-break.** PREREG says map hits are ordered by the number of keys that name a skill, then by name. The first scoring run used a finer tie-break (summed evidence: mentions of the code in the skill, or section and term matches) that PREREG did not state. `replay.py` now scores **both**: B and C are the PREREG order (key count, then name) and are the arms the decision rule reads; **Bev** and **Cev** are the evidence tie-break, reported beside them as a sensitivity. Nothing else changed between the two runs.
- **Detector fragments taken out.** While building M1, nine entries were removed because they could only have come from the wording of a labelled spec (one feature, a frequency-measurement detector built on "count edges" and "reference clock", and eight detector fragments such as `q1\.15`, `mhz or faster`, `registers (from`, `march c`). This is the leakage count: **9 removed**. Entries that stayed use the brief's feature list and generic engineering terms. The map author and labeller 1 are the same agent and had read the failures; that remains a limit.
