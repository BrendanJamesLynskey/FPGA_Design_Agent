# ts_cross changelog

## 0.1.0 (2026-11-30)

- First version (brief 252): a time value from the time-of-day domain into a fast domain by a free-running destination counter corrected through a request/acknowledge handshake, with a transit offset centred on the window that includes a late first stage, an epoch counter, its own constraints (`constraints/ts_cross.tcl`), a model of the formulas, a bench that measures the error against the simulation time across a clock offset and under the delay model, and nine seeded faults.
