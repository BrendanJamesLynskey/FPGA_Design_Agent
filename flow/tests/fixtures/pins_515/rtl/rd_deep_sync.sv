// A register read over SPI mode 0 at 12.5 MHz: 8 command bits, then 8 bits back. The device sends each bit on the falling edge, at most 15 ns after it. The data comes
// through AMD's synchroniser macro with four stages. FAULT: the bit is taken as the clock rises, 40 ns after it was sent, and the four stages use all of that. Twin: it is
// taken as the clock falls again, 40 ns later.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic dev_cs_n, output logic dev_clk, output logic dev_di, input logic dev_do);
  logic rst, so;
  logic [2:0] st; logic [1:0] div; logic [4:0] n; logic [7:0] cmd, rx; logic [11:0] gap;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  xpm_cdc_single #(.DEST_SYNC_FF(4), .SRC_INPUT_REG(0)) u_so (.src_clk(1'b0), .src_in(dev_do), .dest_clk(CLK100MHZ), .dest_out(so));
  assign dev_di = cmd[7];
  always_ff @(posedge CLK100MHZ)
    if (rst) begin st <= 3'd0; div <= '0; n <= '0; cmd <= '0; rx <= '0; gap <= '0; dev_cs_n <= 1'b1; dev_clk <= 1'b0; LED <= '0; end
    else begin
      div <= div + 2'd1;
      if (div == 2'd3)
        case (st)
          3'd0: begin gap <= gap + 12'd1; if (&gap[4:0]) begin st <= 3'd1; dev_cs_n <= 1'b0; cmd <= 8'h9F; n <= '0; end end
          3'd1: begin
            st <= 3'd2; dev_clk <= 1'b1;
`ifdef FAULT
            rx <= {rx[6:0], so};
`endif
          end
          3'd2: begin
            dev_clk <= 1'b0; cmd <= {cmd[6:0], 1'b0}; n <= n + 5'd1;
            st <= n == 5'd15 ? 3'd3 : 3'd1;
`ifdef FAULT
`else
            rx <= {rx[6:0], so};
`endif
          end
          3'd3: begin dev_cs_n <= 1'b1; LED <= rx[3:0]; st <= 3'd0; end
          default: st <= 3'd0;
        endcase
    end
endmodule
