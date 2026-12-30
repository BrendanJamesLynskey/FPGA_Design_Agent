// in_one_stage: a fault line from another board. FAULT: one register, then logic.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic JB1, output logic [3:0] LED);
  logic rst;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
`ifdef FAULT
  logic q;
  always_ff @(posedge CLK100MHZ) if (rst) q <= 1'b0; else q <= JB1;
`else
  (* ASYNC_REG = "TRUE" *) logic [1:0] s;
  logic q;
  always_ff @(posedge CLK100MHZ) if (rst) s <= '0; else s <= {s[0], JB1};
  assign q = s[1];
`endif
  logic [3:0] trips;
  logic d;
  always_ff @(posedge CLK100MHZ)
    if (rst) begin trips <= '0; d <= 1'b0; end
    else begin d <= q; if (q && !d) trips <= trips + 4'd1; end
  assign LED = trips;
endmodule
