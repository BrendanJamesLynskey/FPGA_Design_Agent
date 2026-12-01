# Brief 267: generated Requirements, Verification Plan and Design Specification documents, with owner sign-off points

FPGA Force now writes three documents per design, one for each role lane: `docs/REQUIREMENTS.md` (the requirements agent, with the user), `docs/VERIFICATION_PLAN.md` (the Verifier) and `docs/DESIGN_SPEC.md` (the Designer). Code fills every number, ID, hash and status from the design's records; the model writes the prose blocks only; a gate refuses a document whose filled blocks disagree with the records. Each document says in its header `generated, not approved` or `approved by <user> on <date> (version <hash>)`; approval is a button in the Navigator that no role or script can press. Code: `agent/graph/gendocs.py` (facts, templates, gate, approval, parsers), `agent/graph/roles.py` (the walls), `navigator/docsview.py` and `navigator/static/app.js` (the view and the Approve button), `agent/graph/run.py` (`generate_documents`). Tests: `agent/tests/test_267_documents.py` (30) and `navigator/tests/test_267_documents.py` (6), no model. Method and the formats are in [docs/agent.md](../../docs/agent.md).

## Headline

- **All three documents pass their gate on the two example designs** (`designs/b110_itch_ouch`, `arith/div_nr`) and on one fresh live run, which wrote all three from its own records. CI runs the gate on every committed design folder that has the documents.
- **A model reply cannot change a filled number.** A reply carrying a changed count, a changed status row and a paragraph with an unvouched number was merged in a test: only the paragraph that used numbers the records give was kept, the others were refused, and the document still showed the records' values.
- **No role can approve or edit.** All four roles (Clarifier, Modeller, Verifier, Designer) were refused a write to each document and to `docs/approvals.json`. The Modeller and the Verifier are refused `DESIGN_SPEC.md` by name; the Designer reads it. `REQUIREMENTS.md` is readable by every role. The role-separation matrix of brief 263 has the three documents as columns, found by the same jail probes, and its walls (three new ones) all hold.
- **Given documents** are read by a parser that refuses a malformed document with its line and reason (11 malformed cases tested, each naming the line). A given `REQUIREMENTS.md`, `VERIFICATION_PLAN.md` or `DESIGN_SPEC.md` is kept locked under `docs/given/`; the design specification is context and is never taken as requirements.
- **One fresh live run** (sync FIFO, all three services on, stages 0 to 2, Claude Code 2.1.321, Sonnet 5.5, medium effort, plan-billed): the three documents were written at the right stages, each with two model-written prose blocks, none refused. 656 s; plan-cost estimate 1.5261 USD; weekly usage 26 % before and 27 % after. n = 1: this shows the path works, not how good the prose is.

## What the documents hold

| Document | Written | Filled by code from |
|---|---|---|
| Requirements | after stage 0 | the requirements with SHALL, SHOULD or WILL, method (T, A, I, D), named evidence, status, origin (confirmed by the user, a derived default, or where it is written); the rationale where recorded; defaults and confirmations; the interface contract; the change record after spec returns |
| Verification plan | after stage 2 | the requirement-to-test map with who wrote each test and its state; checkers, formal jobs, coverage plan and seeded faults with hashes; the roll-up label and the V3 floors; exit criteria and limits |
| Design specification | after stage 2, refreshed after the handover | identity and target, interface, parameters, clocks and resets, register map, architecture blocks, budgets and measured results, open items, RTL files with hashes |

The after-the-fact rule of the owner (2026-12-01) is followed: a rationale written after the fact appears as its words only, and the date it was written stays in the data file.

## Records

- `records/r1_sync_fifo/`: the live run's three documents (`docs/`), `spec.yaml`, `summary.json` (its `documents` block, frozen before the final refresh), `doc.json` (the final versions and statuses), `config.json`, `build_docs/generated.json` (what was generated at which stage, with the prose blocks written). The run's other records stay in the ignored `runs/` folder.
- `run267.sh`: the run script (usage stop at 28 %, pinned CLI, prompts from the knowledge-bank pull request for this brief).
- The committed documents of the two example designs: `designs/b110_itch_ouch/docs/{REQUIREMENTS,VERIFICATION_PLAN,DESIGN_SPEC}.md` and `arith/div_nr/docs/` (same names). Their prose blocks read "Not written" because no model call was made for them; every filled block is from the committed records.
- Request golden of the new prose request: `agent/tests/fixtures/b267_request_golden.json` (prompts in knowledge-bank pull request 121; the test skips until the planner re-pins to a commit that has them).

## Known gaps and limits

- **The freeze is recorded, not enforced.** Approving the requirements document writes `build/requirements/user_freeze.json` and the summary reports it; the existing readiness gate (brief 227) is still what freezes the requirements in code, and a run does not wait for the person to approve. The verification plan's approval is advisory by design: the summary says the plan was unapproved.
- **Approval is a file the Navigator writes.** No role can write it (the jail refuses it by name) and no generator or gate does, but a person with a shell on the machine can edit `docs/approvals.json`; the gate then checks that the status line, the version and the record agree, which a hand edit of one of them breaks, not a consistent edit of both.
- **The documents are only as good as the records.** A requirement whose evidence is not recorded shows `not evaluated`; a design with no `spec.yaml` takes its requirements from the test plan, and the SHALL/SHOULD/WILL column then follows the words of the text (a row with no modal word reads SHALL).
- **A committed document goes stale when the records change**, and the gate then fails until it is regenerated (`python -m agent.graph.gendocs <design>`). That is the intent; it means a change to `verified.json` needs the three documents refreshed in the same pull request.
- **Prose is not checked for truth**, only for numbers the records do not give, markup and headings. A paragraph can be wrong in words. Two paragraphs per document were read by eye for the live run only.
- **The live run's own final handover step failed its gate** (the DOC step reported one number, 1968, not found in a cited record, after three passes); that is the existing handover gate of brief 68, not these documents. The run used an earlier order of the final steps (documents refreshed before the handover was written); the design specification of the record was regenerated after the run by `python -m agent.graph.gendocs` (code, no model), and the code now refreshes the documents after the handover.
- **Given documents are parsed by their tables**: a requirements document needs `ID`, `Modal`, `Requirement` and `Method` columns under `## Requirements`; the design specification an `Interface` table with `Name`, `Direction` and `Width`; the verification plan a `Requirement to test map` table. Free-form documents are refused with the reason. A given verification plan is recorded and locked but not yet compared with the given tests.
- **PDF export was not built**: no tool already in the venv renders Markdown to PDF.
- **Navigator view**: shot headless against a fixture (the divider's three documents, one unapproved) at 1280 and 390 px, light and dark: zero page errors, no request to another host, no horizontal overflow at 390 px; the screenshots were read and are kept out of git. The approve flow is tested through the route, not by clicking in a browser.

## Reproduce

- Tests: `FDA_PROMPTS_DIR=<knowledge checkout of PR 121>/prompts FDA_PROMPTS_UNPINNED=1 python -m pytest agent/tests/test_267_documents.py navigator/tests/test_267_documents.py site/tests/test_separation.py` in the repository venv.
- Regenerate or check a design's documents with no model: `python -m agent.graph.gendocs designs/b110_itch_ouch` and `python -m agent.graph.gendocs designs/b110_itch_ouch --check`.
- The live run: `results/267_documents/run267.sh r1_sync_fifo sync_fifo` (stops at 28 % weekly usage).
- The Navigator view: `python -m navigator.tests.demo_267 --port 8795 --workdir <tmp>` then `NODE_PATH=<node_modules> node navigator/shoot_267.js <url with token> <out dir>`.
- Documentation check: `python -m flow.doccheck --strict results/267_documents/README.md`.
