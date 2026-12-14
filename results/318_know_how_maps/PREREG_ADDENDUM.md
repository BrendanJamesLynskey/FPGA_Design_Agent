# Brief 318: pre-registration addendum 1 (items fixed, before any map exists)

Stamped from `date` at commit. Written after `extract_items.py` ran and labeller 1 labelled; no map exists and nothing has been scored.

- **Items:** 43 failure items after deduplication (no sampling needed: under 150) and 6 spec items (`items.json`; sources and groups per item). The extractor had a bug on its first run (it iterated the characters of a string-valued `text` field); fixed by `as_list` before any labelling.
- **Catalogue:** 194 skills (`catalogue.json`: name, axis, section, description), knowledge bank commit `4ddac5a` (main at the start of the brief), board `kr260`, part `xck26-sfvc784-2LV-c`.
- **Labeller 1:** `labels_a.json`, written by `make_labels_a.py`, 1 to 6 names per item, all in the catalogue.
- **Labeller 2 calls:** 49 (one per item), Opus 5.5, one at a time. Under the 150 cap.
- **Minimum detectable difference** (formula in `PREREG.md`, SD 0.35 assumed): failure items n = 43: **0.149** in recall@6; spec items n = 6: **0.400** (the spec result is descriptive only).
- **Unit of dependence:** the 43 failure items are not independent (many come from one stop or one brief; groups are recorded). The bootstrap resamples items, so its intervals are narrower than a resample over source groups would give; the README says so.
