# Interrupt register block (irq_regs), VHDL

A small register block on a simple synchronous bus that latches four interrupt events and raises one interrupt output. The design language is VHDL (VHDL-2008). It is a block with no board pins; it is simulated on its own, with no test shell.

Top entity: `irq_regs`, one clock domain (`clk`, rising edge).

## Ports

| Port | Direction | Width | Meaning |
|---|---|---|---|
| `clk` | in | 1 | clock |
| `rst` | in | 1 | synchronous reset, active high |
| `bus_we` | in | 1 | write strobe |
| `bus_re` | in | 1 | read strobe |
| `bus_addr` | in | 3 | word index of the register (0 to 7) |
| `bus_wdata` | in | 32 | write data |
| `bus_rdata` | out | 32 | read data (combinational, see 2) |
| `irq_in` | in | 4 | event inputs, level-sensitive, same clock domain |
| `irq_out` | out | 1 | interrupt output |

## Registers (word index in `bus_addr`)

| Index | Name | Access | Bits | Reset |
|---|---|---|---|---|
| 0 | `CTRL` | read/write | bit 0 `enable`; bits 31:1 read as 0 and ignore writes | 0 |
| 1 | `STATUS` | read, write-1-to-clear | bits 3:0 `pending`; bits 31:4 read as 0 | 0 |
| 2 | `MASK` | read/write | bits 3:0; bits 31:4 read as 0 and ignore writes | 0 |
| 3 | `ID` | read only | 32 bits, constant `32'hA5000001` | constant |
| 4 to 7 | unmapped | none | | |

## Behaviour

1. A write happens at the rising clock edge at which `bus_we` is high. Writing to `ID` or to an unmapped index changes nothing.
2. `bus_rdata` is combinational: while `bus_re` is high it shows the register at `bus_addr`; while `bus_re` is low it is zero. A read of an unmapped index returns zero. Reading has no side effects on any register.
3. `STATUS` bit `i` is set at a clock edge at which `irq_in(i)` is high. It stays set until cleared. A write to `STATUS` clears every bit whose bit in `bus_wdata` is 1 and leaves every bit whose bit in `bus_wdata` is 0 unchanged (write-1-to-clear).
4. If `irq_in(i)` is high at the same clock edge at which a write to `STATUS` clears bit `i`, the bit stays set (the new event wins).
5. `irq_out` is high exactly when `enable` is 1 and at least one bit of `STATUS and MASK` is 1. It is combinational from the registers (it changes at the clock edge that changes a register, with no extra clock).
6. After reset (`rst` high for at least one clock) every register is at its reset value and `irq_out` is low.
