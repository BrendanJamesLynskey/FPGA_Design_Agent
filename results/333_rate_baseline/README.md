# 333: success-rate baseline (paused after 3 runs)

**Status: paused by the planner after 3 of 34 runs. Not a baseline.** The set stopped because of the timing of the customer-requirements gate's input, and it will restart with a new pre-registration after a fix brief. The three records here are a partial set and are not a rate.

## What the three runs showed

All three pilot runs (p1_clkmeter r1, p2_bram_rom r1, p4_fir_dsp r1) stopped at stage 2 on 332's customer-requirements gate, before any build: the interview's answers join the customer ledger only at the stage-2 gate, by which time the Clarifier has already written `spec.yaml` and the clarify stage has no visits left (4 of 4 used) to link them. Each run's `customer_gate.json` lists the unlinked statements (for example module and file names, and fault-injection behaviour). The planner judged the gate right that these are requirements, and the fault one of timing (the "late answers" case 332 flagged). Measuring a rate on top of that would not measure the agent.

| Run | Stop | Unlinked or failing customer statements | Wall min | Plan USD |
|---|---|---|---|---|
| p1_clkmeter r1 | stage 2 rtl-design-creation failed; cause belongs to stage 0, no visits left | 26 problems | 23.3 | 4.52 |
| p2_bram_rom r1 | the same | 32 problems | 16.4 | 3.85 |
| p4_fir_dsp r1 | the same | 49 problems | 23.3 | 5.09 |

Details per run: `records/<id>_r<k>/run_record.json`. p3_crc_engine r1 was claimed but never ran (hold for another session's slot, then the pause). Pre-registration: [PREREG.md](PREREG.md), pushed before the first run; set: [SET.md](SET.md). Same code (main `d4c0326ba`), prompts pin and CLI as registered; the SW0 note in SET.md stands.

## Not claimed

No rate, no interval and no tracker row: three runs on one failure cause say nothing about how often a request becomes a verified bitstream. `results/rate_tracker.json` and `docs/success_rate.md` are not written.
