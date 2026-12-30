// rst_handshake: a two-phase handshake carries a held byte from the board clock to CLK_B. FAULT: a "stop" from the user clears the request side alone, so
// request and acknowledge disagree about whose turn it is.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b, stop;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  logic req, ack, ack_s, req_s;
  logic [7:0] data, seen, cnt;
  sync2 u_ack (.clk(CLK100MHZ), .rst(rst_a), .d(ack), .q(ack_s));
  sync2 u_req (.clk(CLK_B), .rst(rst_b), .d(req), .q(req_s));
  always_ff @(posedge CLK100MHZ)
`ifdef FAULT
    if (rst_a || stop) begin req <= 1'b0; data <= '0; cnt <= '0; end
`else
    if (rst_a) begin req <= 1'b0; data <= '0; cnt <= '0; end
`endif
    else begin
      cnt <= cnt + 8'd1;
      if (req == ack_s && cnt == 8'd0 && !stop) begin data <= data + 8'd3; req <= ~req; end
    end
  always_ff @(posedge CLK_B)
    if (rst_b) begin ack <= 1'b0; seen <= '0; end
    else if (req_s != ack) begin seen <= data; ack <= req_s; end
  assign LED = seen[7:4] ^ seen[3:0];
endmodule
