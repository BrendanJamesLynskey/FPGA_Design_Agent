// Simulation-only stand-ins for Xilinx primitives and XPM macros (Vivado supplies the real ones in synthesis).
// Only the ports this design connects are declared.  Every always block is in a one-clock leaf module.
`ifndef SYNTHESIS

// One register stage (one clock).
module p6_sim_reg #(
    parameter int WIDTH = 1
) (
    input  logic             clk,
    input  logic [WIDTH-1:0] d,
    output logic [WIDTH-1:0] q
);
    logic [WIDTH-1:0] r = '0;
    always_ff @(posedge clk) r <= d;
    assign q = r;
endmodule

// Shift chain of STAGES register stages (one clock).
module p6_sim_chain #(
    parameter int WIDTH  = 1,
    parameter int STAGES = 2
) (
    input  logic             clk,
    input  logic [WIDTH-1:0] d,
    output logic [WIDTH-1:0] q
);
    logic [WIDTH-1:0] sh [STAGES];
    initial for (int k = 0; k < STAGES; k++) sh[k] = '0;
    always_ff @(posedge clk) begin
        sh[0] <= d;
        for (int k = 1; k < STAGES; k++) sh[k] <= sh[k-1];
    end
    assign q = sh[STAGES-1];
endmodule

// Falling-edge enable of one clock path of the clock mux (one clock).
module p6_sim_gate_en #(
    parameter bit INIT_EN = 1'b0
) (
    input  logic clk,
    input  logic want,
    input  logic other_en,
    output logic en
);
    logic r = INIT_EN;
    always_ff @(negedge clk) r <= want & ~other_en;
    assign en = r;
endmodule

// Level synchroniser: optional source register, then DEST_SYNC_FF flops in the destination clock.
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
    logic src_v;
    if (SRC_INPUT_REG != 0) begin : g_src_reg
        p6_sim_reg #(.WIDTH(1)) u_src (.clk(src_clk), .d(src_in), .q(src_v));
    end else begin : g_src_wire
        assign src_v = src_in;
    end
    p6_sim_chain #(.WIDTH(1), .STAGES(DEST_SYNC_FF)) u_dest (.clk(dest_clk), .d(src_v), .q(dest_out));
endmodule

// Independent bits, each synchronised like xpm_cdc_single.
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
    logic [WIDTH-1:0] src_v;
    if (SRC_INPUT_REG != 0) begin : g_src_reg
        p6_sim_reg #(.WIDTH(WIDTH)) u_src (.clk(src_clk), .d(src_in), .q(src_v));
    end else begin : g_src_wire
        assign src_v = src_in;
    end
    p6_sim_chain #(.WIDTH(WIDTH), .STAGES(DEST_SYNC_FF)) u_dest (.clk(dest_clk), .d(src_v), .q(dest_out));
endmodule

// Gray-coded bus synchroniser (model: source register, then DEST_SYNC_FF flops; the binary value passes unchanged).
module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF           = 4,
    parameter int INIT_SYNC_FF           = 0,
    parameter int REG_OUTPUT             = 0,
    parameter int SIM_ASSERT_CHK         = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK  = 0,
    parameter int WIDTH                  = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] src_v;
    p6_sim_reg #(.WIDTH(WIDTH)) u_src (.clk(src_clk), .d(src_in_bin), .q(src_v));
    p6_sim_chain #(.WIDTH(WIDTH), .STAGES(DEST_SYNC_FF)) u_dest (.clk(dest_clk), .d(src_v), .q(dest_out_bin));
endmodule

// GT reference clock buffer: the model passes the input to ODIV2.
module IBUFDS_GTE4 #(
    parameter bit [0:0] REFCLK_EN_TX_PATH  = 1'b0,
    parameter bit [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter bit [1:0] REFCLK_ICNTL_RX    = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic ODIV2
);
    assign ODIV2 = I;
endmodule

// Clock buffer for the GT clock (divide 1 in this model).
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

// Glitch-free two-input clock mux: an input is enabled only on its own falling edge, and only when the
// other input is not enabled; when the new clock does not run the output stays low (as the real primitive).
module BUFGCTRL #(
    parameter int    INIT_OUT      = 0,
    parameter string PRESELECT_I0  = "FALSE",
    parameter string PRESELECT_I1  = "FALSE"
) (
    output logic O,
    input  logic CE0,
    input  logic CE1,
    input  logic I0,
    input  logic I1,
    input  logic IGNORE0,
    input  logic IGNORE1,
    input  logic S0,
    input  logic S1
);
    logic en0, en1;
    p6_sim_gate_en #(.INIT_EN(PRESELECT_I0 == "TRUE")) u_en0 (.clk(I0), .want(S0 & CE0), .other_en(en1), .en(en0));
    p6_sim_gate_en #(.INIT_EN(PRESELECT_I1 == "TRUE")) u_en1 (.clk(I1), .want(S1 & CE1), .other_en(en0), .en(en1));
    assign O = (I0 & en0) | (I1 & en1);
endmodule

// Configuration user-access word (the build stamp): a fixed value in simulation.
module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'h0;
endmodule

`endif
