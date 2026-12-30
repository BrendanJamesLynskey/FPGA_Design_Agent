// rst_four_phase: a request held until the acknowledge returns, and an acknowledge that follows it. FAULT: a stop on JB4 clears the acknowledging side alone: a request
// still up is taken again.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b, stop;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  logic ev, req, ack, req_a, ack_b;
  sync2 u_req (.clk(CLK100MHZ), .rst(rst_a), .d(req), .q(req_a));
  sync2 u_ack (.clk(CLK_B), .rst(rst_b), .d(ack), .q(ack_b));
  always_ff @(posedge CLK_B)
    if (rst_b) begin ev <= 1'b0; req <= 1'b0; end
    else begin ev <= JB1; if (ev && !req && !ack_b) req <= 1'b1; else if (ack_b) req <= 1'b0; end
  always_ff @(posedge CLK100MHZ)
`ifdef FAULT
    if (rst_a || stop) ack <= 1'b0;
`else
    if (rst_a) ack <= 1'b0;
`endif
    else ack <= req_a;
  logic [3:0] n;
  always_ff @(posedge CLK100MHZ)
    if (rst_a) n <= '0;
    else if (req_a && !ack) n <= n + 4'd1;
  assign LED = n;
endmodule
