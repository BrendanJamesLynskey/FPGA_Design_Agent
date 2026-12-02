# Four-tap FIR filter (fir4)

A four-tap finite impulse response filter with signed 12-bit samples, fixed signed 12-bit coefficients supplied as parameters, and a full-precision signed output. One new sample may arrive on every clock. The design is a block with no board pins; it is simulated on its own, with no test shell.

Top module: `fir4`, one clock domain (`clk`, rising edge).

## Parameters

- `C0`, `C1`, `C2`, `C3` (signed integers, defaults 3, -7, 7, -3): the coefficients, each between -2048 and 2047.

## Ports

| Port | Direction | Width | Meaning |
|---|---|---|---|
| `clk` | in | 1 | clock |
| `rst` | in | 1 | synchronous reset, active high |
| `in_valid` | in | 1 | a sample is present on `in_data` |
| `in_data` | in | 12 (signed) | the sample |
| `out_valid` | out | 1 | `out_data` holds a result |
| `out_data` | out | 26 (signed) | the filter output |

## Behaviour

1. Each clock edge at which `in_valid` is high accepts the sample on `in_data` as the newest sample `x[n]`. Samples are accepted back to back (one per clock) or with gaps.
2. The result for sample `n` is `y[n] = C0*x[n] + C1*x[n-1] + C2*x[n-2] + C3*x[n-3]`, computed in full precision (no rounding, no saturation; 26 bits hold every possible result). Samples before the first one accepted after reset count as 0.
3. `out_valid` is high for exactly one clock for every accepted sample, with `out_data = y[n]`, exactly 3 clock cycles after the edge that accepted `x[n]` (fixed latency: `in_valid` at clock edge k, `out_valid` visible after clock edge k+3). A gap between samples gives a gap of the same length between results.
4. `rst` high for at least one clock clears the sample history (every earlier sample counts as 0), and `out_valid` is low during reset and for results that were in flight when it was asserted.
5. `out_data` has no defined value while `out_valid` is low.
