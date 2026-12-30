// in_two_syncs: one sensor pin used in two places. FAULT: each place has its own synchroniser, and the two can disagree for a clock.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic JB1, output logic [3:0] LED);
  logic rst, a, b;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
`ifdef FAULT
  sync2 u_a (.clk(CLK100MHZ), .rst(rst), .d(JB1), .q(a));
  sync2 u_b (.clk(CLK100MHZ), .rst(rst), .d(JB1), .q(b));
`else
  sync2 u_a (.clk(CLK100MHZ), .rst(rst), .d(JB1), .q(a));
  assign b = a;
`endif
  logic [2:0] up;
  logic valve;
  always_ff @(posedge CLK100MHZ) begin
    if (rst) begin up <= '0; valve <= 1'b0; end
    else begin
      if (a) up <= up + 3'd1;
      valve <= b ? up[2] : 1'b0;
    end
  end
  assign LED = {valve, up};
endmodule
