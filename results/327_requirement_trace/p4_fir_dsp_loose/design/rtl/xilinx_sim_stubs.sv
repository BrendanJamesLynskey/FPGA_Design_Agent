// Simulation-only stand-ins for the Xilinx primitives and XPM macros used by the design.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there), so nothing below is built.
`ifndef SYNTHESIS

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module USR_ACCESSE2 (output logic CFGCLK, output logic [31:0] DATA, output logic DATAVALID);
    assign CFGCLK = 1'b0;
    assign DATA = 32'd0;
    assign DATAVALID = 1'b0;
endmodule

module MMCME4_BASE #(
    parameter string BANDWIDTH = "OPTIMIZED",
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0,
    parameter int DIVCLK_DIVIDE = 1
) (
    input  logic CLKFBIN,
    input  logic CLKIN1,
    input  logic PWRDWN,
    input  logic RST,
    output logic CLKFBOUT,
    output logic CLKFBOUTB,
    output logic CLKOUT0,
    output logic CLKOUT0B,
    output logic CLKOUT1,
    output logic CLKOUT1B,
    output logic CLKOUT2,
    output logic CLKOUT2B,
    output logic CLKOUT3,
    output logic CLKOUT3B,
    output logic CLKOUT4,
    output logic CLKOUT5,
    output logic CLKOUT6,
    output logic LOCKED
);
    // Not simulated: the register core is the simulated toplevel and takes dp_clk as a port.
    assign CLKFBOUT = CLKIN1;
    assign CLKFBOUTB = 1'b0;
    assign CLKOUT0 = CLKIN1;
    assign CLKOUT0B = 1'b0;
    assign CLKOUT1 = 1'b0;
    assign CLKOUT1B = 1'b0;
    assign CLKOUT2 = 1'b0;
    assign CLKOUT2B = 1'b0;
    assign CLKOUT3 = 1'b0;
    assign CLKOUT3B = 1'b0;
    assign CLKOUT4 = 1'b0;
    assign CLKOUT5 = 1'b0;
    assign CLKOUT6 = 1'b0;
    assign LOCKED = ~(RST | PWRDWN | CLKFBIN);
endmodule

// Level synchroniser stand-in: a plain chain in dest_clk (the source-side register is not modelled).
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sr = '0;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] sr [DEST_SYNC_FF];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sr[i] = '0;
    always_ff @(posedge dest_clk) begin
        sr[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] sr = (RST_ACTIVE_HIGH != 0) ? '1 : '0;
    if (RST_ACTIVE_HIGH != 0) begin : g_hi
        always_ff @(posedge dest_clk or posedge src_arst) begin
            if (src_arst) sr <= '1;
            else sr <= {sr[DEST_SYNC_FF-2:0], 1'b0};
        end
    end else begin : g_lo
        always_ff @(posedge dest_clk or negedge src_arst) begin
            if (!src_arst) sr <= '0;
            else sr <= {sr[DEST_SYNC_FF-2:0], 1'b1};
        end
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule

// One request at a time. DEST_EXT_HSK=0: dest_req is a one-clock pulse with dest_out valid and held.
module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK = 1,
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF = 4,
    parameter int WIDTH = 1
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_send,
    output logic             src_rcv,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out,
    output logic             dest_req,
    input  logic             dest_ack
);
    logic req_t = 1'b0;
    logic ack_t = 1'b0;
    logic sbusy = 1'b0;
    logic rcv = 1'b0;
    logic [SRC_SYNC_FF-1:0] ack_sr = '0;
    logic [DEST_SYNC_FF-1:0] req_sr = '0;
    logic [WIDTH-1:0] dout_r = '0;
    logic req_p = 1'b0;
    always_ff @(posedge src_clk) begin
        ack_sr <= {ack_sr[SRC_SYNC_FF-2:0], ack_t};
        if (!sbusy) begin
            rcv <= 1'b0;
            if (src_send) begin
                req_t <= ~req_t;
                sbusy <= 1'b1;
            end
        end else begin
            if (ack_sr[SRC_SYNC_FF-1] == req_t) rcv <= 1'b1;
            if (rcv && !src_send) begin
                sbusy <= 1'b0;
                rcv <= 1'b0;
            end
        end
    end
    always_ff @(posedge dest_clk) begin
        req_sr <= {req_sr[DEST_SYNC_FF-2:0], req_t};
        req_p <= 1'b0;
        if (req_sr[DEST_SYNC_FF-1] != ack_t) begin
            ack_t <= req_sr[DEST_SYNC_FF-1];
            dout_r <= src_in;
            req_p <= 1'b1;
        end
    end
    assign src_rcv = rcv;
    assign dest_out = dout_r;
    assign dest_req = req_p;
endmodule

// Behavioural dual-clock FIFO, first-word-fall-through reads. Pointer copies cross by two flops.
// Registers that have a reset carry no initial value (one start state each).
module xpm_fifo_async #(
    parameter int CDC_SYNC_STAGES = 2,
    parameter string DOUT_RESET_VALUE = "0",
    parameter string ECC_MODE = "no_ecc",
    parameter string FIFO_MEMORY_TYPE = "auto",
    parameter int FIFO_READ_LATENCY = 1,
    parameter int FIFO_WRITE_DEPTH = 2048,
    parameter int FULL_RESET_VALUE = 0,
    parameter int PROG_EMPTY_THRESH = 10,
    parameter int PROG_FULL_THRESH = 10,
    parameter int RD_DATA_COUNT_WIDTH = 1,
    parameter int READ_DATA_WIDTH = 32,
    parameter string READ_MODE = "std",
    parameter int RELATED_CLOCKS = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter string USE_ADV_FEATURES = "0707",
    parameter int WAKEUP_TIME = 0,
    parameter int WRITE_DATA_WIDTH = 32,
    parameter int WR_DATA_COUNT_WIDTH = 1
) (
    output logic                           almost_empty,
    output logic                           almost_full,
    output logic                           data_valid,
    output logic                           dbiterr,
    output logic [READ_DATA_WIDTH-1:0]     dout,
    output logic                           empty,
    output logic                           full,
    output logic                           overflow,
    output logic                           prog_empty,
    output logic                           prog_full,
    output logic [RD_DATA_COUNT_WIDTH-1:0] rd_data_count,
    output logic                           rd_rst_busy,
    output logic                           sbiterr,
    output logic                           underflow,
    output logic                           wr_ack,
    output logic [WR_DATA_COUNT_WIDTH-1:0] wr_data_count,
    output logic                           wr_rst_busy,
    input  logic [WRITE_DATA_WIDTH-1:0]    din,
    input  logic                           injectdbiterr,
    input  logic                           injectsbiterr,
    input  logic                           rd_clk,
    input  logic                           rd_en,
    input  logic                           rst,
    input  logic                           sleep,
    input  logic                           wr_clk,
    input  logic                           wr_en
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr;
    logic [AW:0] rptr;
    logic [AW:0] wptr_g1;
    logic [AW:0] wptr_g2;
    logic [3:0] wcnt;
    logic [3:0] rcnt;
    logic rr1 = 1'b0;
    logic rr2 = 1'b0;
    wire wbusy = rst || (wcnt != 4'd0);
    wire rbusy = rr2 || (rcnt != 4'd0);
    always_ff @(posedge wr_clk) begin
        if (rst) begin
            wptr <= '0;
            wcnt <= 4'd8;
        end else begin
            if (wcnt != 4'd0) wcnt <= wcnt - 4'd1;
            if (wr_en && !wbusy) begin
                mem[wptr[AW-1:0]] <= din;
                wptr <= wptr + 1'b1;
            end
        end
    end
    always_ff @(posedge rd_clk) begin
        rr1 <= rst;
        rr2 <= rr1;
        if (rr2) begin
            rptr <= '0;
            rcnt <= 4'd8;
            wptr_g1 <= '0;
            wptr_g2 <= '0;
        end else begin
            wptr_g1 <= wptr;
            wptr_g2 <= wptr_g1;
            if (rcnt != 4'd0) rcnt <= rcnt - 4'd1;
            if (rd_en && !empty) rptr <= rptr + 1'b1;
        end
    end
    assign empty = rbusy || (wptr_g2 == rptr);
    assign dout = mem[rptr[AW-1:0]];
    assign wr_rst_busy = wbusy;
    assign rd_rst_busy = rbusy;
    assign almost_empty = 1'b0;
    assign almost_full = 1'b0;
    assign data_valid = ~empty;
    assign dbiterr = 1'b0;
    assign full = 1'b0;
    assign overflow = 1'b0;
    assign prog_empty = 1'b0;
    assign prog_full = 1'b0;
    assign rd_data_count = '0;
    assign sbiterr = 1'b0;
    assign underflow = 1'b0;
    assign wr_ack = 1'b0;
    assign wr_data_count = '0;
endmodule

`endif
