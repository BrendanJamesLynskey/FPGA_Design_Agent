# Skills chosen and admitted by code (brief 393)

A role used to be told which skills to load, and could ask for more. Now code chooses them from facts in approved files and sends the
text with the request. Choosing from the request's wording was tried first and did worse than the method it replaced
([skill_routing.md](skill_routing.md), [results/36_skill_routing](../results/36_skill_routing/retrieval.md)); no wording is read here.
No effect on success rate or cost is claimed: neither has been measured.

## What a run does

0. **When the bank is opened**, in the run and in the tool server: a bank with a registry has that registry checked against its pin, and
   each script the agent runs from it is read once, checked against the registry and only then executed, those same bytes and no cached
   bytecode. An import of any other file of the bank stops the run, and the bank's folder is not left on the import path.
1. **At the start, before any model call:** the knowledge checkout is at the pinned commit; the skill registry has the pinned digest;
   every file it pins and every admitted skill matches. A resumed run also checks that the registry and what the skills and roles are
   granted are what they were. Any difference stops the run.
2. **Before each role call:** the pinned content is verified again. Then, unless `--skill-compiler off`: facts are read; the table's lines are applied; only admitted,
   unretired skills whose needs the role has here are compiled, up to a character budget; the text goes at the end of the **user**
   message as reference data, never into the system prompt.
3. **Recorded:** `skill_compiler.jsonl` (facts, lines, each skill's version, status, digest and the digest of the text sent, what was
   refused or left out) and `skill_compiler` in `summary.json`. No skill text goes into a record.

## Facts

| Source | Facts |
|---|---|
| the board file | family |
| the run | stage |
| signed `spec.yaml` (from stage 1) | `multi-clock` (more than one declared clock); from declared port names: `i2c`, `spi`, `flash`, `temperature-sensor`, `accelerometer`, `seven-segment`, `vga`, `audio`, `ethernet` |
| approved `architecture.yaml` | `multi-clock`, `clock-mux`, `clock-gate`, `clock-relations`, `crossing-fifo`, `memory`, `dsp`, `axi` |

A fact no line answers is recorded as a gap. `load_skill` and `search_docs` stay available as an exception; each use is listed as a gap.

## Adding something

1. A skill folder with its `SKILL.md` in the knowledge bank.
2. A line in `compiler/skill_table.yaml`; needs, if any, in `compiler/skill_needs.yaml`; a case in `compiler/expected.yaml` naming the
   skills and phrases the compiled text must hold.
3. `python -m agent.core.skill_admission build --bank <checkout>`, in the same pull request. Every change to a skill, the table or the
   bank's selection scripts needs this: otherwise the run stops on the digest.
4. After the merge, move the knowledge pin and run `python -m agent.core.skill_admission pin --bank <checkout> --required`.
5. For a rule that must hold, add a check in code with a planted fault it catches. A skill advises the model and cannot enforce.
6. A skill starts as `draft` (a changed skill returns to it). The planner sets `approved` in the registry, only after a before/after run
   on a fixed set of stable cases; `retired` is never loaded. Drafts are loaded, in scored runs too, with the status in the run record.

## Admission

The scan follows each file a skill holds or references and refuses: a link or URL out of the bank; scripts, programs, archives, binary
files and pipe-into-shell commands; text that addresses or redirects the agent. Text is normalised first (NFKC, invisible characters
removed, look-alike letters folded). It runs when the registry is built and again at every load, so a registered digest does not admit
a bad skill. One exception: a path to one of the bank's own measurement scripts under `tools/`, named in prose as the source of a
number, is not followed; no role can reach those files.

The scan is a filter for known forms and is never proof that a skill is safe. The digests and the review of each change are what hold.

## Size

On 35 kept runs the text had a median of 9,000 to 19,000 characters a call and at most 27,662, with nothing left out for length (the
budget is 40,000). That is a size, not a measured effect on cost or success.

## Required facts

Before each role call the request is searched for the board facts it must state (multi-bit port widths, which end is on the left) and,
where the specification puts a test-shell link parameter in sight, what that parameter is for. A missing fact stops the run.

## Switches

| Switch | Default | Off |
|---|---|---|
| `--skill-compiler` | on | skills are not chosen by code: nothing is compiled, and roles load them with `load_skill`. **Admission stays on** |
| `--required-facts` | on | no check |

No switch removes admission. With `--skill-compiler off`, as with it on, the run and the tool server check the knowledge commit, the
registry, every admitted skill's digest (at the start and before each role call), the bank's scripts before they run, and each skill's
declared needs, and scan each skill at load. A changed byte stops the run before a model call.

A knowledge checkout with no registry has nothing to check against and leaves loading as before, scripts included (the record says so),
unless the pin says one is required ([agent/core/skills_pin.json](../agent/core/skills_pin.json)). `FDA_SKILLS_UNPINNED=1` waives the
commit and registry pins for development and is recorded; the sealed runner refuses to start with it set. A run made before brief 393
resumes with both switches off, and is now checked by admission like any other.

## Turning it on

One step, with the prompts pin: move the knowledge pin to a commit that holds the table and registry, `check` (and `build` if stale), then
`pin --required`. From then on CI compiles the fixed cases against the pinned commit and a skip of that test is a failure.

**Done on 2026-12-25 (brief 406).** The pin requires the registry, so a run with no knowledge bank, or with a checkout that holds no
registry, stops before the first model call and says why. Before, such a run went on without its knowledge. The bank is read from
`FDA_KNOWLEDGE`, else from `FPGA_Design_Agent_Knowledge` beside this checkout; it must be at the pinned commit. CI sets `FDA_KNOWLEDGE`
to the pinned commit in each job that builds a run. The tests need the same: a worktree elsewhere has no bank beside it. On a pull
request from a fork, which cannot fetch the bank, tests that need it skip.

## Not covered

- The documentation library's chunks (`search_docs`) are not pinned or scanned.
- An export of the knowledge bank with no git data is judged by digests only.
- Data files of the bank read without this check (never executed): the section list, the timing tables, and the prompts (which have their
  own pinned manifest).
- Code: [skill_admission.py](../agent/core/skill_admission.py), [skill_compiler.py](../agent/graph/skill_compiler.py),
  [required_facts.py](../agent/graph/required_facts.py); tests [test_393_skills.py](../agent/tests/test_393_skills.py).
