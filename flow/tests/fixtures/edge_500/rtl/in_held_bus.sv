// in_held_bus: right design. The sender holds two data lines while its strobe is high; they are taken on the synchronised strobe.
// A structural check cannot see that the sender holds them: "not judged" is the right answer, never "pass".
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic JB1, input logic JB2, input logic JB3, output logic [3:0] LED);
  logic rst, stb, stb_d;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  sync2 u_s (.clk(CLK100MHZ), .rst(rst), .d(JB1), .q(stb));
  logic [1:0] d;
  always_ff @(posedge CLK100MHZ)
    if (rst) begin stb_d <= 1'b0; d <= '0; end
    else begin stb_d <= stb; if (stb && !stb_d) d <= {JB3, JB2}; end
  assign LED = {2'b0, d};
endmodule
