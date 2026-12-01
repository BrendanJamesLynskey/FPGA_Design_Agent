# Architecture: given RTL

The RTL in `rtl/` was given by the user and is locked for the whole run. No block was designed or changed. The interface below is read from the files' module (entity) declarations only; behaviour comes from the specification.

## `uart_rx` (sv)
- `clk` in [1]
- `rst` in [1]
- `rx` in [1]
- `data` out [8]
- `valid` out [1]
- `frame_err` out [1]

Files: `rtl/uart_rx.sv`
