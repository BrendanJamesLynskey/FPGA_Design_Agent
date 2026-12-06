# Brief 285: validation beside verification (wording only)

**Headline.** FPGA Force's pages now say that the human's work is specification, verification and validation, with the two meanings
(verification: does the work meet its specification; validation: do the specification, and the checks, serve the goals), and that the
process goes round in short loops. No tool, model, board or number was touched. The FPGA Force lead sentence and the text the landing
site quotes for its card (`ff_short`, `ff_meta`) are unchanged.

## Where the human's role is described (all reviewed)

Changed: `README.md` (Specification to evidence bullet; requirements-readiness bullet), `flow/trace_v1.py` (module docstring and `FRAMING`,
which feeds `site/data/traceability.json`, every `verif/matrix.{md,html}`, `docs/traceability_matrix.{md,html}` and the site Traceability
page), `flow/verified.py` (the "Verified never means the requirement is the right one" line, which feeds every `VERIFIED.md` /
`verified.json`, `site/data/verified.json` and the site Verified page), `docs/verified.md`, `docs/traceability_v1.md`,
`docs/requirements_readiness.md`, `docs/methodology.md`, `site/src/index.html` (home), `site/src/agent.html`, `site/separation.py`,
`site/worked.py`.
Read, no change needed: `docs/verification.md` (about tests and tools, not the human's role), `docs/role_models.md` (model routing; the only "owner"
mentions are model-access rules), `docs/traceability.md` and `docs/traceability_v1.md` rules (per-artefact tags), `site/why/why.yaml`
and `site/why_page.py` (the "You specify / You judge" strip: "judge" kept), `site/src/worked-example.html` ("You judged" list: records
of what happened on that design, not rewritten to claim validation that was not recorded).

## Before and after

1. `FRAMING` (traceability pages and every matrix). Before: "The human specifies the requirements and checks that the verification is thorough enough. The agent holds ..."
   After: "The human specifies the requirements, checks that the verification is thorough enough, and validates that the requirements and the checks serve what the design is for (verification asks whether the work meets its specification; validation asks whether the specification, and the checks, serve the goals). The work goes round in short loops of specify, build, verify and validate, and each round's evidence sharpens the requirements and the checks for the next. The agent holds ..."
2. `flow/trace_v1.py` docstring. "... checks that the verification is thorough; ..." -> "... checks that the verification is thorough and validates that the requirements and checks serve the goals; ..."
3. `flow/verified.py` limit (every VERIFIED.md, verified.json, the Verified page). "the text of a requirement is the human's check (or the planner's, where the record says delegated)" -> "the text of a requirement is the human's to validate (or the planner's, where the record says delegated)". Delegation kept.
4. `docs/verified.md`. "The text is a human's check, or the planner's where the record says delegated." -> "That is validation: the human (or the planner, where the record says delegated) checks that the requirement, and the checks that cover it, serve what the design is for. Verification only shows the work meets the requirement as written."
5. `docs/traceability_v1.md` opening: "The human specifies and checks that verification is thorough enough." -> adds "and validates that the requirements and the checks serve the goals" with the one-line definition of each word.
6. `docs/traceability_v1.md` last section: "... which is the human's check." -> "... which the human validates. Passing checks count only if they are the right checks: a person confirms that the tests, proofs and measurements cover what the design is for."
7. `docs/requirements_readiness.md` stages 1 and 2: "Iterate with the user until ... Then freeze the set." -> "Before each round of building, iterate ... The user validates the requirements, including any the agent drafted, against the goals. Then freeze the set for that round." Stage 2 gains: "The process is iterative, not a waterfall: each round's evidence (verification, then the user's validation) sharpens the requirements and the checks for the next round."
8. `docs/methodology.md` stage 0: "the human signs `spec.yaml` off (the only mandatory human step before hardware)" -> "the human validates the requirements against the goals and signs `spec.yaml` off for this round (...)".
9. `README.md` Specification to evidence: adds validation, both meanings and the loop.
10. `README.md` requirements readiness: "Then the set is frozen; a later change returns to stage 0 ..." -> "Then the set is frozen for that round of building, and the user validates it against the goals; ... each round's evidence sharpens the next round's requirements."
11. `site/src/agent.html`: "The requirements are frozen at stage 0 after an interview." -> "... after an interview, for each round of building; the person validates them against the goals, and a later round can reopen them." and "Before the build, a readiness gate" -> "Before each round of building, a readiness gate".
12. `site/separation.py` readiness line: "Before any design work, the requirements are frozen only when" -> "Before each round of building, ...".
13. `site/src/index.html` lede (not the h1, not the tagline): adds "together with validation: checking that the requirements, and the checks, serve what the design is for" and the one-line difference. "You judge" list: the thorough-enough item is labelled "verify", and a "validate ... then go round again" item is added. Premise paragraph gains "validating that the statement and the checks serve the goal" and the loop.
14. `site/worked.py` figure title: adds "and validate that the requirements and checks serve the goals".

## Waterfall wording search ("before the build", "up front", "frozen", "fixed before", "once agreed")

- Changed: items 7, 10, 11, 12 above (requirements frozen before building; "Before the build"; "Before any design work").
- Left, benchmark or test-set rules (not the design process): `site/src/agent.html` line about the harness rule "fixed before any run";
  `site/src/index.html` "The held-out method, fixed before any scored run"; `site/why/why.yaml` "method fixed before the first scored run";
  `site/build.py` "Fixed before the first scored run"; `site/src/evaluation.html` "stated up front" (limitations); `README.md` pblock "rule fixed before the runs"; `docs/verification.md` "say, up front, how it will be shown to hold" (each requirement names its proof method; not a freeze of the requirements); the managed-project `frozen` component flag; frozen knowledge packs and benchmark.
- Left, code and records: the readiness code's `freeze`, `frozen.json` and `REQUIREMENTS_NEEDED.md` names. They describe the mechanism for one round (a change returns to stage 0), which is now worded as per round. Renaming them is not wording.
- Not changed, flagged: `site/src/index.html` h1 "You specify and judge..." and the tagline are kept ("judge" covers verify and validate; neither is quoted by the landing site's FPGA Force card, but the planner may want "validate" in the h1; proposed: "You specify, verify and validate. The agent implements. The board closes the loop." Not applied).

## Generated files
Regenerated, not hand-edited: `flow.trace_v1 write` (36 designs, 2 files each, plus the roll-up), `flow.verified --all` (91 entries; the only field other than the new
wording that moves is `git_commit`), `site/export.py`, `site/build.py`.

Also regenerated: the generated `REQUIREMENTS.md` and `VERIFICATION_PLAN.md` of `designs/b110_itch_ouch` and `arith/div_nr` (they pin the hash of `verified.json`, which moved; prose blocks kept as they were, status still "generated, not approved"). CI found this on the first push (`agent/tests/test_267_documents.py`).

## How it was verified
`python -m flow.verified --check`, `flow/tests/test_116_traceability.py`, `flow/tests/test_144_verified.py`, `pytest site/tests`, `python flow/doccheck.py --check --strict` (results in the PR).

## What it does not claim
Validation is described as the human's step. No record is said to have been validated; the delegated records still say the planner, not the owner, agreed them.

## Course impact
None (no measured fact changed).

## Known gaps
The worked-example "You judged" list and the Why page strip still use "judge". The landing lane has not been told anything (nothing it quotes changed).

## Follow-ups for the planner
Decide on the h1 proposal above. After merge, the journal line and memory note need no further change.
