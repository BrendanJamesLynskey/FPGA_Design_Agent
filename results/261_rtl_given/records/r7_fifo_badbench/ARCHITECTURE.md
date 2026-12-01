# Architecture: sync_fifo

Single-clock synchronous FIFO, first-word-fall-through, with a registered almost-full flag.
Parameters: WIDTH=8, DEPTH=8 (power of two >= 4), AF_LEVEL=6.

## Block diagram

```text
 wr_en, wr_data --> +--------------------------+ --> rd_data (mem[rd_ptr], combinational)
 rd_en ------------>|        sync_fifo         | --> full  (count == DEPTH)
 rst -------------->| mem[DEPTH] (distributed) | --> empty (count == 0)
 clk -------------->| wr_ptr, rd_ptr, count    | --> almost_full (register, count >= AF_LEVEL)
                    +--------------------------+ --> count [$clog2(DEPTH):0]
```

Write accepted = wr_en & ~full; read accepted = rd_en & ~empty (flags before the edge).
Full + both enables: read only. Empty + both: write only. Otherwise both, count unchanged.
almost_full next value is computed from next count, so it matches count at every edge.

## Clock plan

One domain, `clk`, 100 MHz (10 ns), rising edge. No crossings, no derived clocks.
Reset `rst`: synchronous, active high, resets pointers, count and almost_full only (not storage).

## Pin list

None. The block is simulated on its own; ports are internal (no board pins, no shell).
Ports: clk, rst, wr_en, wr_data, rd_en, rd_data, full, empty, almost_full, count.

## Library entries considered

FIFO: the IP library has no FIFO; storage is a small inferred array (distributed RAM / FFs), 0 BRAM.

## Resources

Prediction: LUT 20-100, FF 30-120, BRAM 0, DSP 0.
