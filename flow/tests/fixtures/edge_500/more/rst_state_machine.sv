// request and acknowledge through state machines; JB4 clears only the acknowledge side
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic stop, stop_b;
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  sync2 u_stopb (.clk(CLK_B), .rst(rst_b), .d(stop), .q(stop_b));
  typedef enum logic [1:0] {SIDLE, SREQ, SDROP} s_t; s_t st;
  typedef enum logic [1:0] {RIDLE, RWORK, RACK} r_t; r_t rt;
  logic req, ack, req_s, ack_s; logic [7:0] data, seen;
  sync2 u_req (.clk(CLK_B), .rst(rst_b), .d(req), .q(req_s));
  sync2 u_ack (.clk(CLK100MHZ), .rst(rst_a), .d(ack), .q(ack_s));
  always_ff @(posedge CLK100MHZ)
    if (rst_a) begin st <= SIDLE; data <= '0; req <= 1'b0; end
    else case (st)
      SIDLE: if (!ack_s) begin data <= data + 8'd3; req <= 1'b1; st <= SREQ; end
      SREQ:  if (ack_s) begin req <= 1'b0; st <= SDROP; end
      SDROP: if (!ack_s) st <= SIDLE;
      default: st <= SIDLE;
    endcase
  always_ff @(posedge CLK_B)
    if (rst_b || stop_b) begin rt <= RIDLE; seen <= '0; ack <= 1'b0; end
    else case (rt)
      RIDLE: if (req_s) rt <= RWORK;
      RWORK: begin seen <= seen + data; ack <= 1'b1; rt <= RACK; end
      RACK:  if (!req_s) begin ack <= 1'b0; rt <= RIDLE; end
      default: rt <= RIDLE;
    endcase
  assign LED = seen[7:4] ^ seen[3:0];
endmodule
