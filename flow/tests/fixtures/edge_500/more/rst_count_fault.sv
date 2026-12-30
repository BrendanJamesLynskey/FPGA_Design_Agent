// events counted on the sender's clock, with the input in the counter's next value; the reset clears only the receiver's last count
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, output logic [3:0] LED);
  logic rst; logic [3:0] sent = 4'd0, next, now, last, total;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  assign next = sent + {3'd0, JB1};
  always_ff @(posedge CLK_B) sent <= next;
  xpm_cdc_gray #(.WIDTH(4)) u_gray (.src_clk(CLK_B), .src_in_bin(next), .dest_clk(CLK100MHZ), .dest_out_bin(now));
  always_ff @(posedge CLK100MHZ) begin
    last <= rst ? 4'd0 : now;
    if (rst) total <= 4'd0; else total <= total + (now - last);
  end
  assign LED = total;
endmodule
