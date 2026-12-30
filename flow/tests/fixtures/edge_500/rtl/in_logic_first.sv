// in_logic_first: two limit switches; either stops the motor. FAULT: they are combined before the synchroniser, so a glitch of the gate can be caught.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic JB1, input logic JB2, output logic [3:0] LED);
  logic rst, stop;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
`ifdef FAULT
  sync2 u_s (.clk(CLK100MHZ), .rst(rst), .d(JB1 ^ JB2), .q(stop));
`else
  logic [1:0] q;
  sync2 #(.WIDTH(2)) u_s (.clk(CLK100MHZ), .rst(rst), .d({JB2, JB1}), .q(q));
  assign stop = q[0] ^ q[1];
`endif
  logic [3:0] pos;
  always_ff @(posedge CLK100MHZ) if (rst) pos <= '0; else if (!stop) pos <= pos + 4'd1;
  assign LED = pos;
endmodule
