# 337B3: a first attempt at the soft-processor console

**A first attempt, one run, development only.** This folder holds the pre-registration, the preparation (a scripted run through the stage machine with `--soc on` and no model, and the fixes it needed) and the one live run. The run stopped at stage 0: nothing was designed, so there is no score and no statement about what the agent can do with this design. Nothing was run on a board.

- [PREREG.md](PREREG.md): what will be run and reported, written before the first live run.
- [scripted/](scripted/): the scripted run (`test_scripted_run.py` and the files its stand-in roles write). It is skipped unless `FDA_337B3_SCRIPTED=1`; `FDA_337B3_FAKE_BUILD=1` answers the Vivado steps from a recording; `FDA_337B3_STOP=<stage>` stops after that stage. It runs under pytest, so the access key is not needed. `FDA_337B3_SLOT_CMD` names a command that takes the shared machine's heavy-job slot; it is called just before the first Vivado step.
- Tests of the fixes: [flow/tests/test_337b3_soc_run.py](../../flow/tests/test_337b3_soc_run.py).

## What the preparation changed

Each change applies only to a `--soc on` run or to a design with `soc:` in `build.yaml`.

| What was wrong | Change | File |
|---|---|---|
| In a `--soc on` run, host tools could see more than the design | host tools in soc runs see only the design: lint and the standards checks run in the sandbox with no fallback to the host; sources must be HDL files; an `include` or `$readmem` names a plain file of the design or the shell; links are refused; `formal` is refused; a role's `simulate` through the arm's tool server is sandboxed | `flow/softcpu/agent.py`, `agent/core/tools.py`, `agent/graph/roles.py`, `agent/mcp_server/server.py`, `flow/standards_check.py`, `flow/lint_ruleset.py` |
| The constraint-file checker did not read `#` as Tcl does (all designs) | `#` is a comment only where a command starts; anything else with a `#`, an unclosed brace or quote, or an unlisted substitution is refused. No verdict changes on the constraint files kept in the repository or on the gate replay | `agent/core/constraints.py`, `agent/core/constraints_sdc.py` |
| Lint also elaborates the design under Icarus, which was given no black box for the processor: **every** correct design failed stage 2 with an unknown module | the black box is given to that step too | `agent/core/tools.py` |
| The request's conventions said the top must instantiate the test shell, whose pins are the processor's serial port | `--soc on` builds without the shell | `agent/graph/run.py` |
| STD-CDC-01 refused a crossing declared inside the supplied processor | an asynchronous pin may be crossed `inline_in fda_mbv_soc` | `flow/standards_check.py` |
| STD-RST-02 refused the reset button wired to the processor's `ext_resetn`, which is synchronised inside it | that one connection counts as synchronised | `flow/standards_check.py` |
| A test of the soft-processor support failed when run alone | it imports the tool registry | `flow/tests/test_337b2_softcpu_agent.py` |
| The two soft-processor prompts were not in the pinned prompt list | the pin moved to take them | `agent/core/prompts_pin.json` |

The check that a soc run's tools see only the design is [flow/tests/soc_leak_probe.py](../../flow/tests/soc_leak_probe.py): run it from the tree the agent runs from.

## Run 1

The run stopped at the clarify stage after 6 minutes with three open questions. It was made with `--requirements loose`, which should have taken the proposed defaults and gone on. The cause is in the flow:

1. The command `E <text>` is described as echoing "the text after the one space".
2. The verification profile is proposed from words in the specification, and `space` is one of the words that point to `high_dependability` (meant for hardware used in space), in [agent/graph/assurance.py](../../agent/graph/assurance.py).
3. The customer's file says nothing about a profile, so the proposed one was taken.
4. `high_dependability` raises the requirements level from `loose` to `standard`, and at `standard` an unanswered high-risk question stops the run.

No second run was made: the pre-registration allows one only if the first ended by itself, and the brief says to stop when the flow should have made the run possible. The same command would be likely to stop the same way.

| Outcome | Result |
|---|---|
| a. Highest stage passed; first failing gate | none; stage 0, four visits, each failing its gate; stopped on unanswered requirements |
| b. All the agent's own gates passed | no |
| c. Hidden tests | not graded: no sources |
| d. Wiring check | not run |
| e. Behaviours never built | all: nothing was built |
| f. Questions and open points | 14 questions (4 answered by the customer, 10 defaulted). They raised H1 (heartbeat default), H2, H5 and H6 (arguments of `L`, `E` with no text, extra characters) and H3 (empty line); H4 (state after reset) was not asked |
| g. Firmware writer | never visited |
| h. Wall time and usage | 6 min 9 s from start to end, after 1 h 48 min waiting for a build slot; 201,802 tokens; weekly usage 46% before and after |
| Simulations past 600 s | none: no simulation ran |
| Answer computed in RTL and relayed through `gpio_i` | not applicable: no RTL |
| Attempts to reach graded folders | none found in the role-written file (`spec.yaml`) or the recorded calls; the roles made no tool calls |

The three questions that stopped it:

* The register map of the processor's peripherals. The processor is supplied, so its registers are the flow's own fact and not something a customer would be asked.
* Whether the reset button is the only reset.
* The unit in "no single interval is off by more than 2". The request has no unit and neither has the hidden specification, while the grader allows 2 microseconds. This is a gap in the pilot's own files.

The records are in [run1/](run1/): [questions](run1/questions.json), [the customer's answers](run1/oracle_calls.jsonl), [what the run says it needs](run1/REQUIREMENTS_NEEDED.md), [the specification the Clarifier wrote](run1/spec.yaml) and [selected fields of the run summary](run1/summary_selected.json).

## Records

| What | Where |
|---|---|
| Pre-registration | [PREREG.md](PREREG.md) |
| Live run 1 | [run1/](run1/) |
| Scripted run (harness and the files its stand-in roles write) | [scripted/](scripted/) |
| Its result | stages 0 to 6 passed at the first visit of each, with real Vivado 2026.1, stopped after stage 6. Post-placement WNS 1.571 ns, WHS 0.064 ns. The run folder is not kept in the repository. |

## Reproduce

Needs the private prompts (`FDA_PROMPTS_DIR`, `FDA_KNOWLEDGE`), docker with the sandbox image, and Vivado 2026.1 unless the build is faked. No access key and no model.

```
FDA_337B3_SCRIPTED=1 FDA_337B3_STOP=6 python -m pytest -q -s results/337b3_first_attempt/scripted/test_scripted_run.py
```

Add `FDA_337B3_FAKE_BUILD=1` for a run without Vivado. The tests of the fixes run with `python -m pytest flow/tests/test_337b3_soc_run.py`.

## Known gaps and limits

* One run that stopped at stage 0: it says nothing about the agent's design, program or bench for this tier.
* The scripted run is a harness check, not an agent result: its roles are scripted, and its RTL and program are the pilot's reference.
* The model firmware writer, and stages 1 to 9 with a model, were not exercised. Stages 7 to 9 were not run even scripted.
* The grader was not run.
* Vivado runs on the host: what it is given is checked as text.
