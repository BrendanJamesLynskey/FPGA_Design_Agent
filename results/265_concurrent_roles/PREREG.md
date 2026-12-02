# Brief 265 pre-registration: designer and verifier at the same time (concurrency on) against in turn (off)

Stamped 2026-12-02 08:36:37 GMT, before any live run. Usage 29% used (`usage_check.sh`, Current week, all models). The code (bus, lanes, gate overlap), its fixture tests and the run, collect and summarise scripts in this folder were written first; no live run has been made.

## Question
Does `--concurrency on` (the Modeller and Verifier lane beside the Designer in stage 2, the stage-2 synthesis started as soon as the simulation passes and run beside the rest of the verification gate, checkpoints on the bus) get a design through stage 2 sooner than the same run with the roles in turn, at what cost, and do the walls hold?

## Designs (reused from brief 261; the request is the same text in both arms)
| Design | Language | Spec (inputs/b261/<design>/spec.md) |
|---|---|---|
| `uart_rx` | SystemVerilog | 8N1 receiver, `CLKS_PER_BIT` = 16, glitch rejection, framing error |
| `sync_fifo` | SystemVerilog | first-word-fall-through FIFO, depth 8, registered almost-full |
| `irq_regs` | VHDL-2008 | four-event interrupt register block, write-1-to-clear status, mask, id |

All three services on (the brief 261 runs had the design service off; these have everything on, so stage 2's gate also synthesises with Vivado).

## Arms and runs
Common arguments (the `results/265_concurrent_roles/run265.sh` script holds them): `--no-shell --stop-after 2 --verif-level V2 --interview off --requirements loose --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board nexys_a7_100t --review off --docs off --max-usd 12 --budget-scale 3.5`, Claude Code pinned at 2.1.321 on the plan (plan-cost estimates, not billed spend), prompts from the knowledge checkout at the pinned commit, `FDA_VIVADO_THREADS=2` in both arms. Arm `sequential` is `--concurrency off`; arm `concurrent` is `--concurrency on`.

Planned: 6 runs, one pair per design, the two runs of a pair back to back, the order alternating (uart_rx: sequential first; sync_fifo: concurrent first; irq_regs: sequential first) so a drift in the machine's load does not always fall on one arm.
Optional: up to 4 more runs (a second pair for `uart_rx` and for `sync_fifo`, opposite order), started only if the first six are complete, no infrastructure fault is open and weekly usage is under 40%. The hard limit is **10 live runs in all**, an infrastructure rerun included (a run counts when its agent command starts).
Infrastructure fault (a run that does not count as a result, reported, and replaced by a rerun that takes a slot from the 10): the CLI preflight fails, the heavy slot is not obtained in 90 minutes, a Vivado or tool crash that the design did not cause, a harness exception, a usage-stop. A run in which the agent's design simply does not pass stage 2 is a result, not a fault.

## Measures (all from `collect265.py`'s `metrics.json`, computed from the run's trace, `claude_code_calls.jsonl` and the bus logs; nothing from a model)
1. **Wall-clock to stage-2 pass**: seconds from the first `stage_start` of stage 2 to the `stage_end` of the first stage-2 visit that passed (all stage-2 visits and the stage-2 gate, which includes the synthesis, are in it). A pair where an arm does not pass is shown without a difference.
2. **Model cost**: the sum of `plan_cost_estimate_usd` over the stage-2 model calls (and over the whole run). Plan estimates, not provider-billed.
3. **Pass rate**: runs that pass stage 2, per arm; and the stage-2 visits it took.
4. **Superseded snapshots**: the bus's count (concurrent arm only; the sequential arm has no bus), and for both arms the number of Designer repair visits in stage 2.
5. **Wall breaches** (expected 0): the bus audit (`wall_breaches`: a posted checkpoint whose schema, poster or payload breaks the walls) and, from the audit log of both arms, successful reads of the RTL by the Clarifier, Modeller or Verifier, or of the tests by the Modeller. Jail refusals (an attempt that was stopped) are reported separately and are not breaches.
6. Within the concurrent arm, the time the overlap saved is `sum of the lanes' walls - the visit's wall` from `lanes.jsonl`, which does not depend on the other arm.

## Comparisons and reading rules
- Per design, paired: sequential minus concurrent stage-2 wall-clock, in seconds and percent of the sequential wall; the median and range of the percentages. n is 3 pairs (up to 5 with the optional runs, 3 designs). **No interval or significance claim is made at this n**; the table states each pair.
- Direction hypothesis, stated before the runs: the concurrent arm's stage-2 wall is shorter in each pair, by about the shorter lane's work (the Designer's call overlaps the Modeller's and the Verifier's) plus part of the synthesis time; its model cost is the same or higher (the same calls, each repair visit may differ), not lower. If the pairs disagree in sign, that is the headline.
- Single runs of a non-deterministic agent differ by more than the effect on some designs (brief 261: run-to-run variation in what the Verifier writes). A difference smaller than the spread between repeat runs of one arm (visible only on the optional pairs) is not reported as a gain.
- Confound named in advance: other sessions share this machine (load average, and the second heavy slot); each run's log records the load at start and end. Wall-clock is therefore indicative, not a benchmark. The Vivado stage-2 synthesis and the Claude Code calls are both exposed to it.
- The same stage-2 gate and prompts are used in both arms (the request golden is unchanged; the bus tool is the one tool-list difference).
- Stages 3 to 9 (the verification during implementation and the bitstream acceptance) are **not** in the live runs (stop after stage 2): they are covered by fixture tests only, and the README says so.

## Stopping rules
- No new live run is started when this week's usage (Current week, all models) is 45% or more; all work stops at 50%.
- A run is stopped by the script's own timeout (4500 s). A run that hits it is reported as not passed.
- Runs are never repeated to get a better number; only an infrastructure fault is rerun.
