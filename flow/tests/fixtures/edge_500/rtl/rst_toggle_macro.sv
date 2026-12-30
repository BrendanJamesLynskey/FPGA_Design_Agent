// rst_toggle_macro: the toggle crossing through AMD's one-bit synchroniser. FAULT: the sender's toggle has no reset; the receiver's copy is reset.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic ev, ev_d, tog_a, tog_d;
  logic tog = 1'b0;
  always_ff @(posedge CLK_B)
    if (rst_b) begin ev <= 1'b0; ev_d <= 1'b0; end
    else begin ev <= JB1; ev_d <= ev; end
  always_ff @(posedge CLK_B)
`ifdef FAULT
    if (ev && !ev_d) tog <= ~tog;
`else
    if (rst_b) tog <= 1'b0; else if (ev && !ev_d) tog <= ~tog;
`endif
  xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_t (.src_clk(1'b0), .src_in(tog), .dest_clk(CLK100MHZ), .dest_out(tog_a));
  logic [3:0] n;
  always_ff @(posedge CLK100MHZ)
    if (rst_a) begin tog_d <= 1'b0; n <= '0; end
    else begin tog_d <= tog_a; if (tog_a != tog_d) n <= n + 4'd1; end
  assign LED = n;
endmodule
