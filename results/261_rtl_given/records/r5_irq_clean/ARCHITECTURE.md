# Architecture: given RTL

The RTL in `rtl/` was given by the user and is locked for the whole run. No block was designed or changed. The interface below is read from the files' module (entity) declarations only; behaviour comes from the specification.

## `irq_regs` (vhdl)
- `clk` in
- `rst` in
- `bus_we` in
- `bus_re` in
- `bus_addr` in
- `bus_wdata` in
- `bus_rdata` out
- `irq_in` in
- `irq_out` out

Files: `rtl/irq_regs.vhd`
