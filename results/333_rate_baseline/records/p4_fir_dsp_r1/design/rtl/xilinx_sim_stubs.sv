// Simulation-only stand-ins for the Xilinx primitives and XPM macros used by the design.
// Vivado supplies the real ones in synthesis (SYNTHESIS defined), so nothing here is synthesised.
`ifndef SYNTHESIS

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
    logic [DEST_SYNC_FF-1:0] q = '0;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] q [0:DEST_SYNC_FF-1];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) q[i] = '0;
    always_ff @(posedge dest_clk) begin
        q[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) q[i] <= q[i-1];
    end
    assign dest_out = q[DEST_SYNC_FF-1];
endmodule

// Reset synchroniser model: asserts at the next dest_clk edge, releases DEST_SYNC_FF edges after src_arst falls.
// (The real macro asserts asynchronously; the model samples, which is enough for simulation.)
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] q = '1;
    logic                    arst_i;
    assign arst_i = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk) begin
        if (arst_i) q <= '1;
        else        q <= {q[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? q[DEST_SYNC_FF-1] : ~q[DEST_SYNC_FF-1];
endmodule

// Four-phase handshake; DEST_EXT_HSK = 0: dest_req is a one-clock pulse with dest_out valid and held.
module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK = 0,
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
    logic [WIDTH-1:0] data_r = '0;
    logic             req_t = 1'b0;
    logic             ack_t = 1'b0;
    logic             sbusy = 1'b0;
    logic [SRC_SYNC_FF-1:0]  ack_q = '0;
    logic [DEST_SYNC_FF-1:0] req_q = '0;
    initial begin
        src_rcv  = 1'b0;
        dest_out = '0;
        dest_req = 1'b0;
    end
    always_ff @(posedge src_clk) begin
        ack_q <= {ack_q[SRC_SYNC_FF-2:0], ack_t};
        if (!sbusy) begin
            if (src_send) begin
                data_r <= src_in;
                req_t  <= ~req_t;
                sbusy  <= 1'b1;
            end
        end else begin
            if (!src_rcv && (ack_q[SRC_SYNC_FF-1] == req_t)) src_rcv <= 1'b1;
            if (src_rcv && !src_send) begin
                src_rcv <= 1'b0;
                sbusy   <= 1'b0;
            end
        end
    end
    always_ff @(posedge dest_clk) begin
        req_q    <= {req_q[DEST_SYNC_FF-2:0], req_t};
        dest_req <= 1'b0;
        if (req_q[DEST_SYNC_FF-1] != ack_t) begin
            dest_out <= data_r;
            dest_req <= 1'b1;
            ack_t    <= req_q[DEST_SYNC_FF-1];
        end
    end
endmodule

// First-word-fall-through asynchronous FIFO model (binary pointers, 2-flop pointer synchronisers).
// A reset (synchronous to wr_clk, at least 3 slow clocks wide) clears both sides.
module xpm_fifo_async #(
    parameter int CDC_SYNC_STAGES = 2,
    parameter     ECC_MODE = "no_ecc",
    parameter     FIFO_MEMORY_TYPE = "auto",
    parameter int FIFO_READ_LATENCY = 0,
    parameter int FIFO_WRITE_DEPTH = 2048,
    parameter int READ_DATA_WIDTH = 32,
    parameter     READ_MODE = "fwft",
    parameter int RELATED_CLOCKS = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter     USE_ADV_FEATURES = "0707",
    parameter int WRITE_DATA_WIDTH = 32
) (
    input  logic                       rst,
    input  logic                       sleep,
    input  logic                       injectsbiterr,
    input  logic                       injectdbiterr,
    input  logic                       wr_clk,
    input  logic                       wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0] din,
    output logic                       full,
    output logic                       wr_rst_busy,
    input  logic                       rd_clk,
    input  logic                       rd_en,
    output logic [READ_DATA_WIDTH-1:0] dout,
    output logic                       empty,
    output logic                       rd_rst_busy
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr = '0;
    logic [AW:0] rptr = '0;
    logic [AW:0] wptr_s1 = '0, wptr_s2 = '0;
    logic [AW:0] rptr_s1 = '0, rptr_s2 = '0;
    logic [3:0]  wr_hold = 4'd8;
    logic        rst_f = 1'b0;
    logic        rst_s1 = 1'b0, rst_s2 = 1'b0, rst_s3 = 1'b0;

    always_ff @(posedge wr_clk) begin
        rptr_s1 <= rptr;
        rptr_s2 <= rptr_s1;
        rst_f   <= rst;
        if (rst) wr_hold <= 4'd8;
        else if (wr_hold != 4'd0) wr_hold <= wr_hold - 4'd1;
        if (rst) wptr <= '0;
        else if (wr_en && !full && !wr_rst_busy) begin
            mem[wptr[AW-1:0]] <= din;
            wptr <= wptr + 1'b1;
        end
    end
    always_ff @(posedge rd_clk) begin
        wptr_s1 <= wptr;
        wptr_s2 <= wptr_s1;
        rst_s1  <= rst_f;
        rst_s2  <= rst_s1;
        rst_s3  <= rst_s2;
        if (rst_s2) rptr <= '0;
        else if (rd_en && !empty && !rd_rst_busy) rptr <= rptr + 1'b1;
    end
    assign wr_rst_busy = rst | rst_f | (wr_hold != 4'd0);
    assign rd_rst_busy = rst_s1 | rst_s2 | rst_s3;
    assign full  = ((wptr - rptr_s2) == (AW + 1)'(FIFO_WRITE_DEPTH));
    assign empty = (wptr_s2 == rptr) || rd_rst_busy;
    assign dout  = mem[rptr[AW-1:0]];
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'd0;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

// Behavioural stand-in: the output follows the input clock, LOCKED rises 16 input clocks after start.
module MMCME4_BASE #(
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter int  DIVCLK_DIVIDE = 1,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    output logic CLKFBOUT,
    output logic CLKOUT0,
    output logic LOCKED,
    input  logic PWRDWN,
    input  logic RST
);
    logic [4:0] cnt = '0;
    always_ff @(posedge CLKIN1) begin
        if (RST || PWRDWN) cnt <= '0;
        else if (cnt != 5'd16) cnt <= cnt + 5'd1;
    end
    assign LOCKED   = (cnt == 5'd16);
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0  = CLKIN1;
endmodule

`endif
