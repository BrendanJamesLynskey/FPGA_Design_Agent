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
| 1 | t1_bcd_updown | run (SW0 remapped to SW[2:1], amendment of 2026-12-19) |
| 2 | t1_debounce_bank | run (input 0 is BTNC, inputs 1-15 are SW[15:1]) |
| 3 | t1_elevator_fsm | run (calls on SW[4:1]) |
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

**SW0 (owner, 2026-12-19: "Remap to another switch").** Three development tasks read SW0 by their own specification. Before this set they were remapped in a dated amendment of the frozen benchmark ([../../benchmark/AMENDMENTS.md](../../benchmark/AMENDMENTS.md), `benchmark/FROZEN.md`): `t1_bcd_updown` uses SW[2:1], `t1_elevator_fsm` SW[4:1], and `t1_debounce_bank` (which needs sixteen inputs and the board has only sixteen switches) takes input 0 from the button BTNC and inputs 1 to 15 from SW[15:1]. Behaviour, registers, tests and mutants are as before. All 16 development tasks count: the benchmark rate is k/16. No development task other than these three, and no pilot, names SW0. The 8 held-out tasks were not opened.

## Order (the queue, `queue.txt`)

Pilots r1 (p1 to p6), then pilots r2, then the 16 benchmark development tasks in the order above, then pilots r3 (planner, 2026-12-20: the order that gives the most information if usage runs out). A resume after a stop continues this order from the first run without a record.
