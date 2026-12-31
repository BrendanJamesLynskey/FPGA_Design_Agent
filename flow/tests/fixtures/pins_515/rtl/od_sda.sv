// The two lines of an I2C bus, pulled up on the board: the address byte 0x96 is sent again and again and the acknowledge is shown. FAULT: a one is driven high while the
// master has the line. Twin: a one is a released line.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, inout wire bus_scl, inout wire bus_sda);
  logic rst, sda_in, scl_low, own, bit_out; logic [7:0] div; logic [6:0] step; logic [8:0] sh;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  sync2 u_s (.clk(CLK100MHZ), .rst(rst), .d(bus_sda), .q(sda_in));
  assign bus_scl = scl_low ? 1'b0 : 1'bz;
`ifdef FAULT
  assign bus_sda = own ? bit_out : 1'bz;
`else
  assign bus_sda = (own && !bit_out) ? 1'b0 : 1'bz;
`endif
  always_ff @(posedge CLK100MHZ)
    if (rst) begin div <= '0; step <= '0; sh <= '0; scl_low <= 1'b0; own <= 1'b0; bit_out <= 1'b1; LED <= 4'hF; end
    else begin
      div <= div + 8'd1;
      if (&div) begin                                            // four steps a bit: start, 8 bits and the acknowledge, stop
        step <= step + 7'd1;
        if (step < 7'd4) begin own <= 1'b1; bit_out <= step < 7'd2; scl_low <= step == 7'd3; sh <= {8'h96, 1'b1}; end
        else if (step < 7'd40) begin
          scl_low <= step[1:0] == 2'd0 || step[1:0] == 2'd3;
          if (step[1:0] == 2'd0) begin own <= step < 7'd36; bit_out <= sh[8]; end
          if (step[1:0] == 2'd2) begin sh <= {sh[7:0], 1'b1}; if (step >= 7'd36) LED[0] <= sda_in; end
        end
        else if (step < 7'd44) begin own <= 1'b1; bit_out <= step == 7'd43; scl_low <= step < 7'd42; end
        else begin own <= 1'b0; bit_out <= 1'b1; scl_low <= 1'b0; end
      end
    end
endmodule
