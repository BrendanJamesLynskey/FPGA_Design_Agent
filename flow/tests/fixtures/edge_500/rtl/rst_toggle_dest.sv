// rst_toggle_dest: the same crossing. FAULT: the sending side has no reset, so after a reset of the board side alone its toggle may stand at 1 against a
// receiver that starts from 0: one event too many.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, output logic [3:0] LED);
  logic rst_a;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  logic ev = 1'b0, ev_d = 1'b0, tog = 1'b0;
`ifdef FAULT
  always_ff @(posedge CLK_B) begin ev <= JB1; ev_d <= ev; if (ev && !ev_d) tog <= ~tog; end
`else
  logic rst_b;
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  always_ff @(posedge CLK_B)
    if (rst_b) begin ev <= 1'b0; ev_d <= 1'b0; tog <= 1'b0; end
    else begin ev <= JB1; ev_d <= ev; if (ev && !ev_d) tog <= ~tog; end
`endif
  (* ASYNC_REG = "TRUE" *) logic [2:0] s;
  logic [3:0] n;
  always_ff @(posedge CLK100MHZ)
    if (rst_a) begin s <= '0; n <= '0; end
    else begin s <= {s[1:0], tog}; if (s[2] != s[1]) n <= n + 4'd1; end
  assign LED = n;
endmodule
