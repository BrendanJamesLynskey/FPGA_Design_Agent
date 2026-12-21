// Simulation-only stand-ins for Xilinx primitives and XPM macros. Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS

// One side of the glitch-free mux: enabled on the falling edge of its own clock only when the other
// side is off and its select is asked for. Single clock per module.
module sim_bufgmux_side #(
    parameter logic INIT = 1'b0
) (
    input  logic clk,
    input  logic want,
    input  logic other_en,
    output logic en
);
    initial en = INIT;
    always_ff @(negedge clk) en <= want & ~other_en;
endmodule

// Glitch-free 2:1 clock mux (behavioural): the output never glitches. Side 0 is on at power-up.
module BUFGMUX_CTRL (
    input  logic I0,
    input  logic I1,
    input  logic S,
    output logic O
);
    logic en0;
    logic en1;
    sim_bufgmux_side #(.INIT(1'b1)) u_s0 (.clk(I0), .want(~S), .other_en(en1), .en(en0));
    sim_bufgmux_side #(.INIT(1'b0)) u_s1 (.clk(I1), .want(S),  .other_en(en0), .en(en1));
    assign O = (I0 & en0) | (I1 & en1);
endmodule

// Reference clock buffer (no GT channel): ODIV2 = I in simulation (REFCLK_HROW_CK_SEL = 00).
// The O output (GT only) is not modelled: the design leaves it unconnected.
module IBUFDS_GTE4 #(
    parameter logic REFCLK_EN_TX_PATH   = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX    = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic ODIV2
);
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ib_ceb;
    assign unused_ib_ceb = IB ^ CEB;
    /* verilator lint_on UNUSEDSIGNAL */
    assign ODIV2 = I;
endmodule

// Global clock buffer fed from a GT reference buffer (divide 1 in this design).
module BUFG_GT (
    input  logic       CE,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    input  logic [2:0] DIV,
    input  logic       I,
    output logic       O
);
    assign O = I;
endmodule

// Configuration word of the bitstream (USR_ACCESS); 0 in simulation.
module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic             src_q = 1'b0;
    logic [DEST_SYNC_FF-1:0] sync = '0;
    logic             d;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) sync <= {sync[DEST_SYNC_FF-2:0], d};
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    for (genvar i = 0; i < WIDTH; i++) begin : g_bit
        xpm_cdc_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF),
                         .SIM_ASSERT_CHK(SIM_ASSERT_CHK), .SRC_INPUT_REG(SRC_INPUT_REG)) u_b (
            .src_clk(src_clk), .src_in(src_in[i]), .dest_clk(dest_clk), .dest_out(dest_out[i]));
    end
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF          = 4,
    parameter int INIT_SYNC_FF          = 0,
    parameter int REG_OUTPUT            = 0,
    parameter int SIM_ASSERT_CHK        = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int WIDTH                 = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] gray_src = '0;
    logic [WIDTH-1:0] s0 = '0;
    logic [WIDTH-1:0] s1 = '0;
    logic [WIDTH-1:0] s2 = '0;
    logic [WIDTH-1:0] s3 = '0;
    logic [WIDTH-1:0] g;
    logic [WIDTH-1:0] b;
    always_ff @(posedge src_clk) gray_src <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) begin
        s0 <= gray_src;
        s1 <= s0;
        s2 <= s1;
        s3 <= s2;
    end
    assign g = (DEST_SYNC_FF <= 2) ? s1 : ((DEST_SYNC_FF == 3) ? s2 : s3);
    always_comb begin
        b[WIDTH-1] = g[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) b[i] = b[i+1] ^ g[i];
    end
    assign dest_out_bin = b;
endmodule

`endif
