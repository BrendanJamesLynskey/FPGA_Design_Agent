// A chip select for a write-only SPI part. FAULT: it is decoded from the state register, and on the way from SHIFT (01) to HOLD (10) both state bits change: the select can
// go inactive for a moment in the middle of a word. Twin: a register of its own.
module wr_engine (input logic clk, rst, go, input logic [7:0] data, output logic cs_n, sclk, mosi, busy);
  localparam logic [1:0] IDLE = 2'b00, SHIFT = 2'b01, HOLD = 2'b10, GAP = 2'b11;
  logic [1:0] st; logic [3:0] div; logic [2:0] n; logic [7:0] sh;
  assign mosi = sh[7];
  assign busy = st != IDLE;
`ifdef FAULT
  assign cs_n = !(st == SHIFT || st == HOLD);
`else
  always_ff @(posedge clk) cs_n <= rst || !(st == SHIFT || st == HOLD);
`endif
  always_ff @(posedge clk)
    if (rst) begin st <= IDLE; div <= '0; n <= '0; sh <= '0; sclk <= 1'b0; end
    else begin
      div <= st == IDLE ? '0 : div + 4'd1;
      case (st)
        IDLE:  if (go) begin st <= SHIFT; sh <= data; n <= '0; end
        SHIFT: if (div == 4'd7) sclk <= 1'b1;
               else if (&div) begin sclk <= 1'b0; sh <= {sh[6:0], 1'b0}; n <= n + 3'd1; if (&n) st <= HOLD; end
        HOLD:  if (&div) st <= GAP;
        default: if (&div) st <= IDLE;
      endcase
    end
endmodule

module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic dac_cs_n, output logic dac_sclk, output logic dac_mosi);
  logic rst, busy; logic [15:0] n;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  always_ff @(posedge CLK100MHZ) if (rst) n <= '0; else n <= n + 16'd1;
  wr_engine u_wr (.clk(CLK100MHZ), .rst(rst), .go(&n[9:0]), .data({n[15:10], 2'b01}), .cs_n(dac_cs_n), .sclk(dac_sclk), .mosi(dac_mosi), .busy(busy));
  always_ff @(posedge CLK100MHZ) LED <= {3'b000, busy};
endmodule
