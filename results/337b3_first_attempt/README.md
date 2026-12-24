# 337B3: a first attempt at the soft-processor console

**A first attempt, development only.** This folder holds the pre-registration and, so far, the preparation: a scripted run through the stage machine with `--soc on` and no model, and the fixes it needed. No live run has been made yet. Nothing is run on a board.

- [PREREG.md](PREREG.md): what will be run and reported, written before the first live run.
- [scripted/](scripted/): the scripted run (`test_scripted_run.py` and the files its stand-in roles write). It is skipped unless `FDA_337B3_SCRIPTED=1`; `FDA_337B3_FAKE_BUILD=1` answers the Vivado steps from a recording; `FDA_337B3_STOP=<stage>` stops after that stage. It runs under pytest, so the access key is not needed. `FDA_337B3_SLOT_CMD` names a command that takes the shared machine's heavy-job slot; it is called just before the first Vivado step.
- Tests of the fixes: [flow/tests/test_337b3_soc_run.py](../../flow/tests/test_337b3_soc_run.py).

## What the preparation changed

Each change applies only to a `--soc on` run or to a design with `soc:` in `build.yaml`.

| What was wrong | Change | File |
|---|---|---|
| A relative `include` in a design file made lint, which runs on the host from the repository root, print the lines of any file under it, the grader's hidden specification among them | in a `--soc on` run an `include` or `$readmem` must name a plain file as a literal: refused at the write and again before any tool runs; `formal` is refused | `flow/softcpu/agent.py`, `agent/core/tools.py`, `agent/graph/roles.py` |
| The Claude Code arm's tool server builds its own session, which runs a role's `simulate` on the host | in a `--soc on` run it uses the sandbox | `agent/mcp_server/server.py` |
| Lint also elaborates the design under Icarus, which was given no black box for the processor: **every** correct design failed stage 2 with an unknown module | the black box is given to that step too | `agent/core/tools.py` |
| The request's conventions said the top must instantiate the test shell, whose pins are the processor's serial port | `--soc on` builds without the shell | `agent/graph/run.py` |
| STD-CDC-01 refused a crossing declared inside the supplied processor | an asynchronous pin may be crossed `inline_in fda_mbv_soc` | `flow/standards_check.py` |
| STD-RST-02 refused the reset button wired to the processor's `ext_resetn`, which is synchronised inside it | that one connection counts as synchronised | `flow/standards_check.py` |
| A test of the soft-processor support failed when run alone | it imports the tool registry | `flow/tests/test_337b2_softcpu_agent.py` |
| The two soft-processor prompts were not in the pinned prompt list | the pin moved to take them | `agent/core/prompts_pin.json` |

The two rows on files and the tool server are not special to this design: in a run without `--soc on` they are as before, and are listed for a separate decision.

## Records

| What | Where |
|---|---|
| Pre-registration | [PREREG.md](PREREG.md) |
| Scripted run (harness and the files its stand-in roles write) | [scripted/](scripted/) |
| Its result | stages 0 to 6 passed at the first visit of each, with real Vivado 2026.1, stopped after stage 6. Post-placement WNS 1.571 ns, WHS 0.064 ns. The run folder is not kept in the repository. |

## Reproduce

Needs the private prompts (`FDA_PROMPTS_DIR`, `FDA_KNOWLEDGE`), docker with the sandbox image, and Vivado 2026.1 unless the build is faked. No access key and no model.

```
FDA_337B3_SCRIPTED=1 FDA_337B3_STOP=6 python -m pytest -q -s results/337b3_first_attempt/scripted/test_scripted_run.py
```

Add `FDA_337B3_FAKE_BUILD=1` for a run without Vivado. The tests of the fixes run with `python -m pytest flow/tests/test_337b3_soc_run.py`.

## Known gaps and limits

* A harness check, not an agent result: the roles are scripted, and the RTL and program are the pilot's reference.
* The live arm, its tool server and the model customer were not exercised.
* Stages 7 to 9 were not run, so the bitstream and the gate on the program inside it were not reached through the stage machine.
* The grader was not run on the scripted design.
* The guard on `include` and `$readmem` is a scan of the source text. What Vivado does with Tcl written into a constraints file was not probed.
