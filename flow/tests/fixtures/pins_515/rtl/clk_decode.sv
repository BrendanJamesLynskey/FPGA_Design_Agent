// A shift register driven at 3.1 MHz. FAULT: its clock is decoded from a two-bit phase counter, and between phases 1 and 2 both bits change: a short low pulse is a second
// clock edge. Twin: the same clock from a register.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic sr_sclk, output logic sr_data, output logic sr_latch);
  logic rst; logic [2:0] div; logic [1:0] ph; logic [3:0] n; logic [15:0] sh, count;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  assign sr_data = sh[15];
`ifdef FAULT
  assign sr_sclk = ph == 2'd1 || ph == 2'd2;
`else
  always_ff @(posedge CLK100MHZ) sr_sclk <= !rst && (ph == 2'd1 || ph == 2'd2);
`endif
  always_ff @(posedge CLK100MHZ)
    if (rst) begin div <= '0; ph <= '0; n <= '0; sh <= '0; count <= '0; sr_latch <= 1'b0; LED <= '0; end
    else begin
      div <= div + 3'd1;
      if (&div) begin
        ph <= ph + 2'd1;
        if (&ph) begin
          n <= n + 4'd1;
          sr_latch <= &n;
          if (&n) begin sh <= count; count <= count + 16'd1; LED <= count[15:12]; end
          else sh <= {sh[14:0], 1'b0};
        end
      end
    end
endmodule
