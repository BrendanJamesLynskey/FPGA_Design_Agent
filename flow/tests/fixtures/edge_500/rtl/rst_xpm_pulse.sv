// rst_xpm_pulse: AMD's pulse macro with its resets on. FAULT: a clear on JB4 resets the receiving side of the macro alone.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic ev, ev_d, p, q, clr;
  sync2 u_clr (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(clr));
  always_ff @(posedge CLK_B)
    if (rst_b) begin ev <= 1'b0; ev_d <= 1'b0; p <= 1'b0; end
    else begin ev <= JB1; ev_d <= ev; p <= ev && !ev_d; end
  xpm_cdc_pulse #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .RST_USED(1), .SIM_ASSERT_CHK(1)) u_p (
    .src_clk(CLK_B), .src_rst(rst_b), .src_pulse(p), .dest_clk(CLK100MHZ),
`ifdef FAULT
    .dest_rst(rst_a | clr),
`else
    .dest_rst(rst_a),
`endif
    .dest_pulse(q));
  logic [3:0] n;
  always_ff @(posedge CLK100MHZ) if (rst_a) n <= '0; else if (q && !clr) n <= n + 4'd1;
  assign LED = n;
endmodule
