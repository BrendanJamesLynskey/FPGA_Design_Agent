# Brief 345: README inventory (before editing)

The root `README.md` before this brief: 768 lines, 21 headings. One line per section or long paragraph: what it says, where the same detail already lives, and the decision.
Line numbers are those of the README at `ddf9c4738`. "details" is the new `docs/project_details.md`, where a moved block is kept as written (links re-based); "status" is the new `docs/status.md`; "access" is the new `docs/access_and_private_parts.md`.

| Lines | Section or paragraph | What it says | Same detail elsewhere | Decision |
|---|---|---|---|---|
| 1-8 | Title, tagline, name note, site link | name, one-line claim, site link | site home | keep on the front page |
| 10-17 | What it does | the flow in one paragraph | site "How it works" | keep (front page) |
| 19-27 | What has been measured | 13 of 21 development runs, 6 escapes, one board run | site Results; `results/course/*/run_*.json` | keep; a sentence added that the rate after later fixes is being measured (brief 333) |
| 29-32 | What is not yet shown | no held-out score, eval-1 stopped | `docs/eval/eval1_preregistration.md` | keep |
| 34-37 | Who designed what | the owner's credit | none | keep as written |
| 39-41 | The flow was proven by hand first | F0A/F0B, T1 | "What F0A proves" section | details |
| 43-45 | How it was built (site page, lessons) | pointer | site "How it was built"; `docs/agent_lessons.md` | Read more table |
| 47 | Why page | pointer | site "Why" | Read more table |
| 48 | What's new page, logo, icons, screenshots | pointer plus tooling file list | site "What's new" | Read more table; tooling list in details |
| 50 | Verification page | pointer | site "Verification" | Read more table |
| 52-55 | More boards (brief 95) and briefs 213, 239, 217, 253-257, 259, 260 | board catalogue, many brief results | `docs/board_catalogue.md`, results folders, status table | Read more table (boards); the full paragraph in details |
| 57-60 | Design package (brief 174) | `flow.package ingest` | `docs/design_package.md` | details |
| 62-68 | Showcase template, documentation standard, handover | pointers | `docs/documentation_standard.md`, `docs/showcase_pages.md` | details |
| 69 | Verification and measurement rules (brief 189) | nine advisory checks | `docs/verification_measurement_rules.md` | details |
| 70 | Design review mode | `python -m agent review` | `docs/review.md` | details |
| 71-80 | Managed projects, stages 1-3, 102F | ownership marks, frozen blocks | `docs/managed_projects.md` | details |
| 81 | Portfolio pack | pointer | `site/portfolio/README.md` | details |
| 83-105 | Start here: which command for which job | 17-row command table | each row links its doc | drawer in the README ("Try it"); the three newcomer commands visible |
| 106-144 | The flow (ASCII diagram, nine steps) | stage list | `docs/methodology.md`, site "How it works" | README keeps a short step list; the diagram verbatim in details |
| 146-161 | What F0A proves | table of pieces and checks | `results/f0a_2026_1` | details |
| 163-185 | Bring-up on hardware | `flow/bringup.py`, 8 UART tests, photo | `results/f0b_2026_1`, `results/f0b/manual_checks.md` | details; README links "What has been measured" to it |
| 187-206 | Board onboarding | inventory, power budget, four self-checks | `boards/nexys_a7_100t/`, `results/board_v2` | details |
| 208-220 | UltraFast methodology as the backbone | UG949 mapping, CDC method | `docs/methodology.md`, `docs/cdc_margin_method.md` | details |
| 223-256 | Knowledge packs (briefs 31, 36, 42) | layers, family matrix, routing, harness arms | `knowledge/PACKS.md`, `docs/skill_routing.md`, `results/42_workflows` | details |
| 258-263 | The agent core | tools, MCP, security | `docs/agent_core.md` | details |
| 265-278 | The agent; Claude Code arm | graph, roles, `run`/`resume` | `docs/agent.md`, `docs/claude_code_arm.md` | details |
| 280-300 | Closure loop and design-time plan | results of 62a/62b | `docs/closure_loop.md`, `results/62a_closure` | details |
| 302-316 | The benchmark | 24 tasks, held-out split, course tier | `benchmark/README.md`, `benchmark/FROZEN.md` | details; Read more row |
| 318-334 | From one run to a design environment | design.yaml, project layer P0/P1 | `docs/design_environment.md`, `docs/project_layer.md` | details |
| 336-413 | Assurance and traceability (20 bullets) | matrix, requirements, lab, Red Pitaya, Lean, v1 matrix, verified | `docs/traceability.md`, `docs/traceability_v1.md`, `docs/verified.md` | details; Read more row (verification) |
| 415-448 | Reproduce | venv and pytest commands, agent prerequisites, Vivado runs, cloud | `flow/README.md`, `cloud/README.md` | the test commands stay in a README drawer ("Reproduce"); the rest in details |
| 450-546 | Layout | directory-by-directory listing | the directories' own READMEs | details (verbatim); a compact directory list in a README drawer |
| 548-744 | Status | caveat note plus 190-odd rows, one per brief | `reports/`, results folders, pull requests | status (verbatim, with its caveat); Read more row |
| 746-752 | Licence | all rights reserved | `LICENSE`, `THIRD_PARTY_NOTICES.md` | keep |
| 754-759 | Access key | key gate, `.env` | `agent/access/README.md` | access (verbatim); two sentences in the Try it section |
| 761-765 | Changing a gate (brief 342) | replay before a live run | `docs/gate_replay.md` | access |
| 767-775 | Private prompts (brief 99) | pin, prompts repo, leak test | `docs/private_parts_plan.md` | access |

Links: every relative link in the old README is either kept in the new README or appears, re-based, in `docs/project_details.md`, `docs/status.md` or `docs/access_and_private_parts.md`; the link check in `results/345_readme/check_links.py` is run on all four files.
