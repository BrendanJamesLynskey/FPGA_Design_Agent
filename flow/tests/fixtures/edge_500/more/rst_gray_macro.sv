// a FIFO on xpm_cdc_gray; JB4 clears only the write side
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic stop, go; logic [3:0] wp, rp, wp_r, rp_w; logic [7:0] mem [8]; logic [7:0] q, din;
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(go));
  wire full = (wp[2:0] == rp_w[2:0]) && (wp[3] != rp_w[3]);
  always_ff @(posedge CLK100MHZ) if (rst_a || stop) begin wp <= '0; din <= '0; end else if (go && !full) begin wp <= wp + 4'd1; din <= din + 8'd1; mem[wp[2:0]] <= din; end
  always_ff @(posedge CLK_B) if (rst_b) begin rp <= '0; q <= '0; end else if (rp != wp_r) begin rp <= rp + 4'd1; q <= mem[rp[2:0]]; end
  xpm_cdc_gray #(.WIDTH(4)) u_w (.src_clk(CLK100MHZ), .src_in_bin(wp), .dest_clk(CLK_B), .dest_out_bin(wp_r));
  xpm_cdc_gray #(.WIDTH(4)) u_r (.src_clk(CLK_B), .src_in_bin(rp), .dest_clk(CLK100MHZ), .dest_out_bin(rp_w));
  assign LED = q[3:0] ^ q[7:4];
endmodule
