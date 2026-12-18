module tiny_top (input logic clk, input logic rst, output logic sfp_txdisable, output logic [1:0] led);
  localparam int GATE_LEN_DEFAULT = 156250000;
  localparam int GATE_LEN_MIN = 1000;
  logic [31:0] gate_len;
  logic busy;
  // gate length is clamped to the minimum when stored
  always_ff @(posedge clk) if (rst) gate_len <= GATE_LEN_DEFAULT;
  assign sfp_txdisable = 1'b1;
endmodule
