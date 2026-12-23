// Simulation-only stand-ins for Xilinx primitives and XPM macros (Vivado supplies the real ones in synthesis).
`ifndef SYNTHESIS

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
    logic                    src_q = 1'b0;
    logic [DEST_SYNC_FF-1:0] sync  = '0;
    always_ff @(posedge src_clk) src_q <= src_in;
    always_ff @(posedge dest_clk) sync <= {sync[DEST_SYNC_FF-2:0], (SRC_INPUT_REG != 0) ? src_q : src_in};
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
        xpm_cdc_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(SIM_ASSERT_CHK),
                         .SRC_INPUT_REG(SRC_INPUT_REG))
            u_bit (.src_clk(src_clk), .src_in(src_in[i]), .dest_clk(dest_clk), .dest_out(dest_out[i]));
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
    logic [WIDTH-1:0]              src_gray = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0] sync     = '0;
    logic [WIDTH-1:0]              last_g;
    logic [WIDTH-1:0]              dec;
    logic [WIDTH-1:0]              outq     = '0;
    always_ff @(posedge src_clk) src_gray <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) sync <= {sync[(DEST_SYNC_FF-1)*WIDTH-1:0], src_gray};
    assign last_g = sync[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
    always_comb begin
        dec[WIDTH-1] = last_g[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) dec[i] = dec[i+1] ^ last_g[i];
    end
    always_ff @(posedge dest_clk) outq <= dec;
    assign dest_out_bin = (REG_OUTPUT != 0) ? outq : dec;
endmodule

// write half of the RAM stand-in: one clock
module sim_sdpram_wr #(
    parameter int AW = 11,
    parameter int DW = 16
) (
    input  logic                  clk,
    input  logic                  we,
    input  logic [AW-1:0]         addr,
    input  logic [DW-1:0]         din,
    output logic [(1<<AW)*DW-1:0] mem_o
);
    logic [(1<<AW)-1:0][DW-1:0] mem;
    initial begin
        for (int i = 0; i < (1 << AW); i++) mem[i] = '0;
    end
    always_ff @(posedge clk) if (we) mem[addr] <= din;
    assign mem_o = mem;
endmodule

// read half of the RAM stand-in: one clock, read latency 1 or 2
module sim_sdpram_rd #(
    parameter int AW  = 11,
    parameter int DW  = 16,
    parameter int LAT = 2
) (
    input  logic                  clk,
    input  logic [(1<<AW)*DW-1:0] mem_i,
    input  logic [AW-1:0]         addr,
    output logic [DW-1:0]         dout
);
    logic [(1<<AW)-1:0][DW-1:0] mem;
    logic [DW-1:0] r1 = '0;
    logic [DW-1:0] r2 = '0;
    assign mem = mem_i;
    always_ff @(posedge clk) begin
        r1 <= mem[addr];
        r2 <= r1;
    end
    assign dout = (LAT == 1) ? r1 : r2;
endmodule

module xpm_memory_sdpram #(
    parameter int    ADDR_WIDTH_A       = 6,
    parameter int    ADDR_WIDTH_B       = 6,
    parameter int    BYTE_WRITE_WIDTH_A = 32,
    parameter string CLOCKING_MODE      = "common_clock",
    parameter string MEMORY_PRIMITIVE   = "auto",
    parameter int    MEMORY_SIZE        = 2048,
    parameter int    READ_DATA_WIDTH_B  = 32,
    parameter int    READ_LATENCY_B     = 2,
    parameter int    WRITE_DATA_WIDTH_A = 32
) (
    input  logic                                              sleep,
    input  logic                                              clka,
    input  logic                                              ena,
    input  logic [WRITE_DATA_WIDTH_A/BYTE_WRITE_WIDTH_A-1:0]  wea,
    input  logic [ADDR_WIDTH_A-1:0]                           addra,
    input  logic [WRITE_DATA_WIDTH_A-1:0]                     dina,
    input  logic                                              injectsbiterra,
    input  logic                                              injectdbiterra,
    input  logic                                              clkb,
    input  logic                                              rstb,
    input  logic                                              enb,
    input  logic                                              regceb,
    input  logic [ADDR_WIDTH_B-1:0]                           addrb,
    output logic [READ_DATA_WIDTH_B-1:0]                      doutb,
    output logic                                              sbiterrb,
    output logic                                              dbiterrb
);
    logic [(1<<ADDR_WIDTH_A)*WRITE_DATA_WIDTH_A-1:0] mem_w;
    sim_sdpram_wr #(.AW(ADDR_WIDTH_A), .DW(WRITE_DATA_WIDTH_A)) u_wr (
        .clk(clka), .we(ena & wea[0]), .addr(addra), .din(dina), .mem_o(mem_w));
    sim_sdpram_rd #(.AW(ADDR_WIDTH_B), .DW(READ_DATA_WIDTH_B), .LAT(READ_LATENCY_B)) u_rd (
        .clk(clkb), .mem_i(mem_w), .addr(addrb), .dout(doutb));
    assign sbiterrb = 1'b0;
    assign dbiterrb = 1'b0;
endmodule

module MMCME4_BASE #(
    parameter string BANDWIDTH        = "OPTIMIZED",
    parameter real   CLKFBOUT_MULT_F  = 5.0,
    parameter real   CLKIN1_PERIOD    = 0.0,
    parameter real   CLKOUT0_DIVIDE_F = 1.0,
    parameter int    DIVCLK_DIVIDE    = 1
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    output logic CLKFBOUT,
    output logic CLKOUT0
);
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0  = CLKIN1;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK    = 1'b0;
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

`endif
