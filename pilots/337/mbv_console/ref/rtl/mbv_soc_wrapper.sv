// Black box for the build: the netlist is ref/build/soc.dcp (build.yaml netlists), synthesised from bd/soc_bd.tcl by soc.tcl.
// Simulation and lint: simulation uses the block design's own wrapper instead of this file.
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNDRIVEN */
(* black_box *)
module mbv_soc_wrapper (
  input  wire        clk,
  input  wire        ext_resetn,
  input  wire        uart_rxd,
  output wire        uart_txd,
  output wire [15:0] led,
  output wire [0:0]  heartbeat,
  input  wire [15:0] heartbeat_ms
);
endmodule
/* verilator lint_on UNDRIVEN */
/* verilator lint_on UNUSEDSIGNAL */
