# Call hints and actuals (brief 328)

Before each heavy tool call the flow writes down what it expects the call to need (a **hint**), and after the call what it actually used (the
**actuals**). Both go, one JSON line each, to `call_hints.jsonl`, joined by a call id. The records feed the planner's and the partner project's resource
studies, and the hint for the next call of the same kind is computed from the actuals of the earlier ones. Code: `flow/call_hints.py` (standard
library only). Tests: `flow/tests/test_328_call_hints.py`. Report: `reports/328_call_hints_report.md`.

## Where the calls are recorded

| call | where | key (`tool:design:step`) | how the actuals are read |
|---|---|---|---|
| Vivado build | `flow/run_vivado.sh`, around the systemd scope | `vivado:designs/<name>:<variant>:<stop>` (`<stop>` is `$FDA_STOP_AFTER`, default `bitstream`) | scope's peak anonymous memory (the 2 s poll the script already ran), CPU and faults from `/usr/bin/time -v` |
| Verilator or Icarus simulation | the agent's `LocalRunner` (`agent/core/runner.py`), kinds `simulate` and `axi_simulate` | `<sim>:designs/<name>:simulate` (`-cov` with coverage) | a sampler polling the process group once a second |
| xsim regression | `designs/b96_kr260_10g/verif/uvm/scripts/run_regress.sh`, through `python -m flow.call_hints run` | `xsim:designs/b96_kr260_10g:pcs_uvm` | the wrapper's own child resource use plus the sampler |
| xsim, other scripts (brief 330) | `designs/b96_kr260_10g/rm_gp_itch/sim/xsim_core.sh`, `.../rm_gp_itch/verif/uvm/scripts/run_regress.sh` and `mutant_bench.sh`, `designs/b56a_gth_serdes/sim/run_xsim.sh` (the Vivado that runs xsim), through `python -m flow.call_hints run` | `xsim:designs/b96_kr260_10g:rm_gp_itch_core`, `...:rm_gp_itch_uvm`, `...:rm_gp_itch_mutant`; `vivado:designs/b56a_gth_serdes:xsim` | as above |
| xsim and Vivado from Python (brief 330) | `hil/rp_bus_sim/run_xsim.py` (`xsim:hil/rp_bus_sim:<command>`), `flow/assurance.py` (`vivado:designs/b194_assurance:ooc`, `xsim:designs/b194_assurance:latency`, `icarus:designs/b194_assurance:latency`), through `call_hints.hinted_run` | the keys shown | the process group sampled once a second |
| recipe of `flow/power_saif.py` (brief 330) | the steps it writes into `manifest.json` start the Vivado and xsim steps with `python -m flow.call_hints run` | `vivado:<top>:power_saif_netlist`, `...:power_saif_power`, `xsim:<top>:power_saif_<scenario>` | as above |
| cocotb from pytest (brief 330) | the root `conftest.py` wraps `flow.cocotb_run.run`, the one funnel every RTL test uses, **only when `$FDA_CALL_HINTS` is set to a real file** (the suite sets it to `/dev/null` otherwise) | `<SIM>:cocotb/<name>:pytest` | the children's CPU and faults from `getrusage` before and after; memory from the direct children of the pytest process, once a second (a lower bound) |

Not recorded: a Vivado run served from the build cache (no Vivado runs), a build refused for the Vivado limit or low memory (nothing ran), the other
Vivado callers that start Vivado directly (`flow/ipchar.py` and its users, `flow/tournament.py`, `agent/graph/ip_closure_task.py`), a cocotb run in CI or
on a command line with no `$FDA_CALL_HINTS`, and a cocotb or simulator run started outside `flow.cocotb_run.run`. `python -m flow.call_hints run --tool T
--key K -- <command>` (or `call_hints.hinted_run(tool, key, argv, ...)` from Python) wraps any other command the same way.

## The hint

`CallHint` has the fields of the partner project's model of the same name (commit 6d52cac of its resource-hints module), same names, units and defaults.

| field | meaning |
|---|---|
| `tool`, `key` | what the call is; calls with one key are expected to behave alike |
| `peak_mem_mb` | expected peak memory, MiB |
| `wall_s` | expected run time, seconds, **at the stated quantile** (not the median; the median is in the line's `wall_summary`) |
| `quantile` | 0.9: about one call in ten is expected to need more |
| `cores` | median CPU use of the earlier calls, in cores (at least 1) |
| `overhead_factor`, `bytes_up`, `bytes_down`, `can_wait_s` | kept for the partner project's model; always 1.0, 0, 0 and 3600 here (this flow does not offload) |
| `source` | `own_history`: 3 or more earlier calls with this key, the 0.9 nearest rank. `few_runs`: 1 or 2, 1.2 times the largest. `declared`: none, memory from the existing `vivado_peak.py` estimate (largest process memory seen for that design, plus 20 %) and time from the pooled or default value. `pooled`: none, the 0.9 rank over every earlier call of the same tool. `default`: nothing recorded (4096 MiB and 600 s for Vivado; 1024 MiB and 120 s for a simulator, our own assumption, not measured) |
| `n_history` | how many earlier calls the figure rests on |

What a user could get wrong:

- **A hint is a forecast, not a promise.** The heavy-slot rule (the declared peak plus 8 GiB free) stays in force whatever a hint says. In the offline
  backfill about one run in six went over its memory hint and one in six over its time hint.
- Only calls that **ended with exit code 0** count as history; a failed call's short wall time is not the tool's.
- The first Vivado hint for a new design is the existing `vivado_peak.py` estimate or the default, and says so in `source`.

## The actuals

`CallActuals` has the fields of the partner project's model, plus one extra, `slot_wait_s`. Every figure after `peak_mem_mb` and `wall_s` is what Linux gives without
root. **A value Linux did not give is `null` in the line, never 0**: a call with no `/proc/pressure` files has null stalls, not zero stalls.

| field | what it is, and what limits it |
|---|---|
| `peak_mem_mb` | Vivado: the scope's largest anonymous total (the figure the house rules judge by). Simulation: the largest sum of resident memory over the process group at a poll, a lower bound within a second. `null` if unknown |
| `wall_s` | start to end of the call as the wrapper saw it, including start-up of the tool |
| `utime_s`, `stime_s`, `cpu_pct` | user and system CPU seconds of the whole process tree and their share of wall time (100 = one core). Vivado: from `/usr/bin/time -v` (children included once they ended). Simulation: the group leader's own plus its ended children's time, so a child still running at the last poll is missed |
| `majflt` | major page faults: memory that had to be read back from disk |
| `read_bytes`, `write_bytes` | Vivado: file-system blocks in and out from `time -v`, times 512. Simulation: `/proc/<pid>/io` summed over live processes of the group; pages served from the cache never show |
| `psi_mem_stall_us_before` / `_after` | `/proc/pressure/memory` "some" total (microseconds) at the start and the end; the difference is the time some task stalled for memory. System-wide, not this call's own |
| `psi_cpu_stall_us_before` / `_after` | the same for `/proc/pressure/cpu`: time tasks waited for a CPU, which includes other sessions' jobs |
| `busy_at_start` | load average over the core count when the call started |
| `slot_wait_s` | **extra, not in the partner project's model.** Seconds from the call's `SLOT_WAIT` row to the `SLOT_WAIT_END` row of the heavy-slot monitor (`vivado_samples.csv`, written every 5 s, so 5 s resolution). 0 if the slot was free; `null` if the caller set no `FDA_SLOT_PREFIX` or the monitor saw no slot taken under that prefix |
| `queue_wait_s`, `startup_s`, `transfer_*`, `computing_s` | not filled (`null`) |

Pressure counters and CPU time are shared by everything on the machine; the split of a call's wall time into computing, waiting for a CPU, memory
stalls and heavy-slot wait is therefore indicative. The remainder (disk, licence and single-thread phases) is not measured.

## The release stamp (brief 330)

Every `actuals` line carries a `release` object, so a later study can tell which tool and which agent code made the call. It sits on the line itself,
beside `ok` and `exit_code` (which are unchanged), not inside `actuals`:

```
"release": {"tool": "vivado 2026.1", "agent_sha": "<40 hex>", "agent_dirty": false}
```

| field | meaning |
|---|---|
| `tool` | `"<name> <version>"`. Vivado: the version in the header of the build's own log (`vivado.log`, given to `flow.call_hints finish --log`), else the folder of the pinned Vivado binary. `xsim`: `xsim -version` of the pinned Vivado (`flow/version_pin.py`), else the one on the path. `verilator`: `verilator --version`. `icarus`: the first line of `iverilog -V`, written `iverilog <version>`. Cached per process. |
| `agent_sha` | `git rev-parse HEAD` of the checkout this code ran from (the FPGA_Design_Agent repository), 40 hex digits |
| `agent_dirty` | `true` when a tracked file differs from `HEAD` (untracked files do not count); so a record with `false` is reproducible from the SHA alone |

What a user could get wrong: **any part that could not be read is `null`, never a guess** (a tool not on the path, a log without the header, a checkout
that is not a git repository). The tool string is what the tool says about itself, not the version the knowledge bank was measured on. A record
written by a wrapper run from another repository's checkout carries that checkout's SHA, not the agent's.

## The slot prefix

`slot_wait_s` is filled only when the call names the prefix of the heavy-slot lock text it holds (`FDA_SLOT_PREFIX`). The callers that take a slot
set it for the builds they start: the example runner (`python -m agent example`, `agent/repro/runner.py`, the prefix of its lock text) and the example
tool check (`agent/repro/tools.py`, prefix `195`). A caller that starts a build without a slot leaves it unset and `slot_wait_s` stays `null`.

## The file

`call_hints.jsonl` is in `_handoff/fpga_agent/resources/` (outside the repository); `$FDA_CALL_HINTS` moves it, and `FDA_CALL_HINTS=/dev/null` turns
recording off (the tests do this). Without the variable, nothing is written unless that folder exists. A write failure never fails a build or a
simulation. Lines:

```
{"event":"hint","call_id":"...","time":"...","tool":"vivado","key":"...","hint":{...CallHint...},"wall_summary":{"n":..,"median_s":..,"q_s":..,"quantile":0.9},"psi_before":{...},"busy_at_start":true}
{"event":"actuals","call_id":"...","time":"...","tool":"vivado","key":"...","ok":true,"exit_code":0,"release":{...},"actuals":{...CallActuals...}}
```

`python -m flow.call_hints backfill` prints what the hints would have been for the recorded Vivado processes in `vivado_samples.csv` (offline, from
the earlier runs only). Every simulator and xsim call before 2026-12-18 has no actuals; only the samples file knows about it.
