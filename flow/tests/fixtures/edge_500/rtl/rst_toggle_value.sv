// rst_toggle_value: the toggle crossing with both sides reset from one button. FAULT: the sender's toggle starts at 1 and the receiver's copy at 0: one event
// that never happened, after every reset.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic ev, ev_d, tog;
  always_ff @(posedge CLK_B)
`ifdef FAULT
    if (rst_b) begin ev <= 1'b0; ev_d <= 1'b0; tog <= 1'b1; end
`else
    if (rst_b) begin ev <= 1'b0; ev_d <= 1'b0; tog <= 1'b0; end
`endif
    else begin ev <= JB1; ev_d <= ev; if (ev && !ev_d) tog <= ~tog; end
  (* ASYNC_REG = "TRUE" *) logic [1:0] s;
  logic s_d;
  logic [3:0] n;
  always_ff @(posedge CLK100MHZ)
    if (rst_a) begin s <= '0; s_d <= 1'b0; n <= '0; end
    else begin s <= {s[0], tog}; s_d <= s[1]; if (s[1] ^ s_d) n <= n + 4'd1; end
  assign LED = n;
endmodule
