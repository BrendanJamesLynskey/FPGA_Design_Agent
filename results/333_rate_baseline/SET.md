# 333: the fixed set (frozen before the first run)

Frozen by the pre-registration commit. No task is added, dropped or replaced after the first run. Held-out tasks are not in this file, were not opened, and are not run.

## Pilots: 6 designs, 3 runs each, 18 runs

Requests `pilots/209/<id>/spec.md`; the customer is the model oracle answering from `results/227_requirements_readiness/pilot_hidden_specs/<id>.md`. Board: KR260.

| Id | Design |
|---|---|
| p1_clkmeter | clock frequency meter |
| p2_bram_rom | block-RAM ROM behind a register map |
| p3_crc_engine | CRC engine |
| p4_fir_dsp | FIR filter on DSP slices |
| p5_async_fifo | asynchronous FIFO |
| p6_glitchfree_mux | glitch-free clock multiplexer, selected by the SEL register (no switch input) |

## Benchmark v1 development tasks: 16, one run each

Source: `benchmark/split.yaml` (seed 20261103, frozen 2026-11-03), `dev` lists, T1 then T2, in the file's order. Board: Nexys A7-100T. The customer is the model oracle answering from `hidden/spec.yaml`; each run is scored by the benchmark's own grader (`benchmark/tools/run_task.py <task> --rtl <the run's rtl/>`, Icarus, hidden tests).

| Order | Task | Runs under this brief |
|---|---|---|
| 1 | t1_bcd_updown | NOT RUN (SW0 rule, see below) |
| 2 | t1_debounce_bank | NOT RUN (SW0 rule) |
| 3 | t1_elevator_fsm | NOT RUN (SW0 rule) |
| 4 | t1_gray_stepper | run (reads SW[15] only) |
| 5 | t1_lfsr_dice | run |
| 6 | t1_pattern_sequencer | run |
| 7 | t1_press_classifier | run |
| 8 | t1_sync_fifo_regs | run |
| 9 | t2_adt7420_alarm | run |
| 10 | t2_i2c_cmd_master | run |
| 11 | t2_i2c_scanner | run |
| 12 | t2_pdm_vu | run |
| 13 | t2_qspi_sfdp | run |
| 14 | t2_sevenseg_marquee | run |
| 15 | t2_spi_master_modes | run |
| 16 | t2_vga_sprite | run |

**The SW0 rule and three tasks.** The brief says never to run a design that reads SW0 (the Nexys load interlock of another lane). Three development tasks read SW0 by their own specification: `t1_bcd_updown` (SW[1:0]), `t1_debounce_bank` (all sixteen switches) and `t1_elevator_fsm` (SW[3:0]). The brief also asks for all 16 development tasks and no board is touched by any run here (stage 9 is left unapproved), so the two instructions meet at these three. They are held back, not dropped: they are listed in the queue file, are not run under this pre-registration, and are reported "NOT RUN (SW0)". The benchmark rate is therefore given as k/13 with 3 not run, and as k/16 counting those three as not run, until the planner says whether a simulation-and-build-only run of them is allowed. `t1_gray_stepper` reads only SW[15] and is run.

## Order (the queue, `queue.txt`)

Pilots in rounds (r1 of p1 to p6, then r2, then r3), so that a set stopped by usage still has the same number of runs for every design; then the 13 benchmark tasks in the order above. A resume after a stop continues this order from the first run without a record.
