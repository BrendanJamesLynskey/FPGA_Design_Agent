# Synchronous FIFO with almost-full flag (sync_fifo)

A first-in first-out buffer on one clock, with a registered almost-full flag. The design is a block with no board pins; it is simulated on its own, with no test shell.

Top module: `sync_fifo`, one clock domain (`clk`, rising edge).

## Parameters

- `WIDTH` (default 8): data width in bits.
- `DEPTH` (default 8): number of entries; a power of two, at least 4.
- `AF_LEVEL` (default 6): the occupancy at which `almost_full` is raised; between 1 and `DEPTH`.

## Ports

| Port | Direction | Width | Meaning |
|---|---|---|---|
| `clk` | in | 1 | clock |
| `rst` | in | 1 | synchronous reset, active high |
| `wr_en` | in | 1 | write request |
| `wr_data` | in | `WIDTH` | data to write |
| `rd_en` | in | 1 | read request (pop) |
| `rd_data` | out | `WIDTH` | the oldest entry (the head) |
| `full` | out | 1 | `count == DEPTH` |
| `empty` | out | 1 | `count == 0` |
| `almost_full` | out | 1 | `count >= AF_LEVEL` |
| `count` | out | `$clog2(DEPTH)+1` | number of entries held |

## Behaviour

1. All inputs are sampled at the rising edge of `clk`. `full`, `empty` and `count` change at the edge that changes the occupancy; `almost_full` is a register that is updated at the same edge and always agrees with `count` (`almost_full` is high exactly when `count >= AF_LEVEL`).
2. A write is accepted at a clock edge when `wr_en` is high and `full` is low before the edge. A write when `full` is high is ignored: nothing is stored and `count` does not change, even if `rd_en` is high in the same clock.
3. A read (pop) is accepted at a clock edge when `rd_en` is high and `empty` is low before the edge. A read when `empty` is high is ignored, even if `wr_en` is high in the same clock.
4. Reads return entries in the order they were written. `rd_data` always shows the head entry (first-word-fall-through): while `empty` is low, `rd_data` is the oldest entry not yet read, with no clock of latency; a read pops it at the clock edge. While `empty` is high, `rd_data` has no defined value.
5. When `empty` is high and `wr_en` and `rd_en` are both high, the write is accepted and the read is ignored: `count` becomes 1 and the written word is the head.
6. When the FIFO is neither empty nor full and `wr_en` and `rd_en` are both high, both are accepted and `count` does not change.
7. When `full` is high and `wr_en` and `rd_en` are both high, the read is accepted and the write is ignored: `count` becomes `DEPTH - 1`.
8. After reset (`rst` high for at least one clock): `count` is 0, `empty` is high, `full` is low and `almost_full` is low, at every clock edge at which `rst` was high, and the FIFO holds no entries.
