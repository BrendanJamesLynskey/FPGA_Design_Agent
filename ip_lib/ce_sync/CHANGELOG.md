# ce_sync changelog

## 0.1.0 (2026-11-30)

- First version (brief 251): a level synchroniser whose STAGES flip-flops are clock-enabled by one free-running divide-by-M enable, with its own constraints (`constraints/ce_sync.tcl`: a false path to the first stage, a multicycle path of M, hold M - 1, between stages), a cycle-accurate model, a metastability-injection bench, and seven seeded faults.
