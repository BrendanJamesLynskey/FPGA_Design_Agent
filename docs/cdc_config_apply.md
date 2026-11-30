# A configuration value takes effect at a defined point (brief 252)

Standards rule `STD-CDC-03` (FDA-HDL `HDL-CDC-04`), advisory. Code: `flow/config_apply.py`. Source of the idea: Edwards 2026, chapter 5.5 and interview question 5.2, and the staged limits with a COMMIT of brief 188.

## The problem

A multi-bit configuration value (a limit, a threshold, a mode word) is written in a control domain and read on the latency path in another clock domain. A handshake (`xpm_cdc_handshake`, or our own) delivers it
whole: the destination never sees half of it. It does not say WHEN the value takes effect. The handshake finishes at whatever clock the two domains' phases give, which can be in the middle of a frame, so one
frame is judged against two limits (a risk check against the old limit at the start of an order and the new one at the end). Two limits written one after the other can also arrive one at a time.

## The convention

The value takes effect at one of these points, and the crossing says which, in architecture.yaml, next to `signal` and `primitive`:

| `applied.mode` | Meaning | Also needed |
|---|---|---|
| `commit` | The control side writes a staged copy of every limit and one explicit commit copies them all to the working register in one clock (brief 188: IT_CMD COMMIT) | `register` (working), `staged`, `qualifier` (the commit signal) |
| `frame_boundary` | The working register loads from the arriving value only at a frame boundary (start of frame, or the idle state between frames) | `register`, `staged` (the arriving value), `qualifier` (the frame-start signal) |
| `static` | The value changes only while the datapath is idle or in reset | `reason`: how that is guaranteed |
| `immediate` | The value is meant to act on the next clock, as an arm or kill bit is | `reason`: why |

```yaml
crossings:
  - {from: sys, to: txusr2, signal: "ITCH configuration vector CFG2 (1024 bits: thresholds, risk limits, ...)", primitive: xpm_cdc_handshake,
     applied: {mode: commit, register: c2, staged: c2s, qualifier: M_COMMIT}}
```

## What the check does

For each crossing that carries a configuration value (a handshake or array synchroniser whose `signal` names a configuration, limit, threshold, setting, parameter, control or vector, and no status, counter or
timestamp; a signal the author calls `static` is not asked) it says, as a warning only:

- `undeclared`: no `applied` block;
- `notfound`: a commit or frame boundary is declared and no assignment `register <= ... staged ...` is in the RTL;
- `unguarded`: that assignment is not under `qualifier`: the value moves on any clock.

**What it does not see:** that the qualifier really is a frame boundary or a commit, that the register is the only way the value reaches the datapath, or a value that reaches it by another route. A pass says the declared structure is in the
RTL, not that the design is safe. A `static` or `immediate` claim is taken on its word and shown with its reason.

The check never fails a design (every committed design was scanned: `results/252_cdc_uptake/false_positive_scan.json`). Whether to make it a gate is a decision for later, after the warnings on the committed designs are read.
The fixture whose limit changes in the middle of a frame is `flow/tests/fixtures/cfg_apply_252`; its bench fails for the live register and passes for the staged one.
