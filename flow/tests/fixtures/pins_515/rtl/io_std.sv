// A blinking output on a connector whose bank has a 3.3 V supply. FAULT (in the constraints): the pin is given a 1.8 V standard. Twin: 3.3 V.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic beat);
  logic rst; logic [23:0] n;
`ifdef FAULT
`else
`endif
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  always_ff @(posedge CLK100MHZ) if (rst) n <= '0; else n <= n + 24'd1;
  assign beat = n[23];
  always_ff @(posedge CLK100MHZ) LED <= n[23:20];
endmodule
