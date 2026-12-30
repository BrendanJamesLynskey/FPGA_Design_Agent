// Brief 514: two related clocks (one MMCM, 100 and 150 MHz) into one clock multiplexer, with real paths between clk0's own
// registers and the registers on the multiplexed clock. PIPE=0: three 32-bit adders lie on the way from clk0 into the multiplexed domain, which
// cannot be done in the 3.333 ns left when clk1 is selected. PIPE=1: the adders are registered on clk0 first, so the crossing is one gate deep.
// PIPE=2: the same, and the crossing starts on the falling edge of clk0, which gives it half a cycle of hold margin (KR260: hold after placement was -0.500 ns).
module mux_edge #(parameter int US = 0, parameter int PIPE = 0) (
  input  logic       clk,        // US=0: 100 MHz; US=1: 25 MHz
  output logic [1:0] led);

  logic fb, clk0_raw, clk1_raw, clk0, clk1, clkm;
  if (US) begin : g_us
    MMCME4_BASE #(.CLKIN1_PERIOD(40.0), .CLKFBOUT_MULT_F(42.0), .CLKOUT0_DIVIDE_F(10.5), .CLKOUT1_DIVIDE(7))
      u_mmcm (.CLKIN1(clk), .CLKFBIN(fb), .CLKFBOUT(fb), .CLKOUT0(clk0_raw), .CLKOUT1(clk1_raw), .RST(1'b0), .PWRDWN(1'b0), .LOCKED(),
              .CLKFBOUTB(), .CLKOUT0B(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6());
  end else begin : g_7
    MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(9.0), .CLKOUT0_DIVIDE_F(9.0), .CLKOUT1_DIVIDE(6))
      u_mmcm (.CLKIN1(clk), .CLKFBIN(fb), .CLKFBOUT(fb), .CLKOUT0(clk0_raw), .CLKOUT1(clk1_raw), .RST(1'b0), .PWRDWN(1'b0), .LOCKED(),
              .CLKFBOUTB(), .CLKOUT0B(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6());
  end
  BUFG u_bufg0 (.I(clk0_raw), .O(clk0));
  BUFG u_bufg1 (.I(clk1_raw), .O(clk1));

  // the select: a registered bit that changes every 2^23 clk0 cycles
  logic [23:0] div = '0;
  logic        sel = 1'b0;
  always_ff @(posedge clk0) begin
    div <= div + 1'b1;
    sel <= div[23];
  end
  BUFGMUX_CTRL u_mux (.I0(clk0_raw), .I1(clk1_raw), .S(sel), .O(clkm));

  logic [31:0] r0 = 32'h1, sum, sum_q = '0, rm = 32'h1, back = '0;
  always_ff @(posedge clk0) r0 <= {r0[30:0], r0[31] ^ r0[21] ^ r0[1] ^ r0[0]};
  logic [31:0] a1, a2;
  assign a1  = r0 + {r0[15:0], r0[31:16]} + 32'h9E3779B9;
  assign a2  = a1 + {a1[15:0], a1[31:16]} + 32'h9E3779B9;
  assign sum = a2 + {a2[15:0], a2[31:16]} + 32'h9E3779B9;

  logic [31:0] into;
  if (PIPE) begin : g_pipe
    logic [31:0] q1 = '0, q2 = '0;
    always_ff @(posedge clk0) begin
      q1    <= r0 + {r0[15:0], r0[31:16]} + 32'h9E3779B9;
      q2    <= q1 + {q1[15:0], q1[31:16]} + 32'h9E3779B9;
      sum_q <= q2 + {q2[15:0], q2[31:16]} + 32'h9E3779B9;
    end
    if (PIPE == 2) begin : g_fall
      logic [31:0] sum_n = '0;
      always_ff @(negedge clk0) sum_n <= sum_q;
      assign into = sum_n;
    end else begin : g_rise
      assign into = sum_q;
    end
  end else begin : g_comb
    assign into = sum;
  end
  always_ff @(posedge clkm) rm <= into ^ {rm[30:0], rm[31]};   // from clk0 into the multiplexed domain
  always_ff @(posedge clk0) back <= rm;                        // and back

  // clk1 has a register of its own, so it is used outside the multiplexer too
  logic [3:0] r1 = 4'h1;
  always_ff @(posedge clk1) r1 <= {r1[2:0], r1[3] ^ r1[2]};

  logic [3:0] par = '0;
  always_ff @(posedge clk0) begin
    for (int i = 0; i < 4; i++) par[i] <= ^back[8*i +: 8];
    led[0] <= ^par;
  end
  always_ff @(posedge clk1) led[1] <= r1[3];
endmodule
