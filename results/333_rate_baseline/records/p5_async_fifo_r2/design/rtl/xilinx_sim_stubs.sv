// Simulation-only stand-ins for Xilinx primitives and XPM macros. Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS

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
    logic [WIDTH-1:0] src_q = '0;
    logic [WIDTH-1:0] s0 = '0;
    logic [WIDTH-1:0] s1 = '0;
    logic [WIDTH-1:0] s2 = '0;
    logic [WIDTH-1:0] d_in;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d_in = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) begin
        s0 <= d_in;
        s1 <= s0;
        s2 <= s1;
    end
    // DEST_SYNC_FF of 2 takes the second stage, 3 or more the third (a stand-in: later stages only add latency)
    assign dest_out = (DEST_SYNC_FF <= 2) ? s1 : s2;
endmodule

// one-bit form built on the array form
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
    logic [0:0] d_o;
    xpm_cdc_array_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(SIM_ASSERT_CHK),
                           .SRC_INPUT_REG(SRC_INPUT_REG), .WIDTH(1)) u_arr (
        .src_clk(src_clk), .src_in(src_in), .dest_clk(dest_clk), .dest_out(d_o));
    assign dest_out = d_o[0];
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic                    a;
    logic [DEST_SYNC_FF-1:0] ff = '1;
    assign a = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge a) begin
        if (a) ff <= '1;
        else   ff <= {ff[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? ff[DEST_SYNC_FF-1] : ~ff[DEST_SYNC_FF-1];
endmodule

// Four-phase request/acknowledge handshake, level based; dest_req stays high while the request is seen.
module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK   = 1,
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF    = 4,
    parameter int WIDTH          = 1
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_send,
    output logic             src_rcv,
    input  logic             dest_clk,
    output logic             dest_req,
    input  logic             dest_ack,
    output logic [WIDTH-1:0] dest_out
);
    logic             req_s  = 1'b0;
    logic [WIDTH-1:0] data_q = '0;
    logic [DEST_SYNC_FF-1:0] dsync = '0;
    logic [SRC_SYNC_FF-1:0]  asyn  = '0;
    always_ff @(posedge src_clk) begin
        req_s <= src_send;
        if (src_send & ~req_s) data_q <= src_in;
    end
    always_ff @(posedge dest_clk) dsync <= {dsync[DEST_SYNC_FF-2:0], req_s};
    always_ff @(posedge src_clk)  asyn  <= {asyn[SRC_SYNC_FF-2:0], dsync[DEST_SYNC_FF-1]};
    assign dest_req = dsync[DEST_SYNC_FF-1];
    assign dest_out = data_q;
    assign src_rcv  = asyn[SRC_SYNC_FF-1];
endmodule

// Asynchronous FIFO stand-in: gray-coded pointers, first-word-fall-through read, fill counted on the write side.
module xpm_fifo_async #(
    parameter int    CDC_SYNC_STAGES     = 2,
    parameter string ECC_MODE            = "no_ecc",
    parameter string FIFO_MEMORY_TYPE    = "auto",
    parameter int    FIFO_READ_LATENCY   = 1,
    parameter int    FIFO_WRITE_DEPTH    = 2048,
    parameter int    READ_DATA_WIDTH     = 32,
    parameter string READ_MODE           = "std",
    parameter int    RELATED_CLOCKS      = 0,
    parameter int    SIM_ASSERT_CHK      = 0,
    parameter string USE_ADV_FEATURES    = "0707",
    parameter int    WAKEUP_TIME         = 0,
    parameter int    WRITE_DATA_WIDTH    = 32,
    parameter int    WR_DATA_COUNT_WIDTH = 12
) (
    input  logic                           rst,
    input  logic                           wr_clk,
    input  logic                           wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0]    din,
    output logic                           full,
    output logic                           wr_rst_busy,
    output logic                           overflow,
    output logic [WR_DATA_COUNT_WIDTH-1:0] wr_data_count,
    input  logic                           rd_clk,
    input  logic                           rd_en,
    output logic [READ_DATA_WIDTH-1:0]     dout,
    output logic                           empty,
    output logic                           rd_rst_busy,
    output logic                           underflow,
    input  logic                           sleep,
    input  logic                           injectsbiterr,
    input  logic                           injectdbiterr
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    localparam logic [AW:0] DEPTH_C = (AW+1)'(FIFO_WRITE_DEPTH);

    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr = '0;
    logic [AW:0] rptr = '0;
    logic [AW:0] wgray = '0;
    logic [AW:0] rgray = '0;
    logic [AW:0] rg1 = '0;
    logic [AW:0] rg2 = '0;
    logic [AW:0] wg1 = '0;
    logic [AW:0] wg2 = '0;
    logic [3:0]  wbusy_cnt;
    logic [3:0]  rbusy_cnt;
    logic [1:0]  rst_rd = 2'b00;
    logic [AW:0] rptr_w;
    logic [AW:0] wptr_r;
    logic [AW:0] wcount;
    logic [AW:0] wptr_n;
    logic [AW:0] rptr_n;

    function automatic logic [AW:0] g2b(input logic [AW:0] g);
        logic [AW:0] b;
        b[AW] = g[AW];
        for (int i = AW - 1; i >= 0; i--) b[i] = b[i+1] ^ g[i];
        return b;
    endfunction

    assign rptr_w  = g2b(rg2);
    assign wptr_r  = g2b(wg2);
    assign wcount  = wptr - rptr_w;
    assign full    = (wcount >= DEPTH_C);
    assign empty   = (rptr == wptr_r);
    assign wr_data_count = wcount[WR_DATA_COUNT_WIDTH-1:0];
    assign wr_rst_busy = rst | (wbusy_cnt != 4'd0);
    assign rd_rst_busy = rst_rd[1] | (rbusy_cnt != 4'd0);
    assign dout   = mem[rptr[AW-1:0]];
    assign wptr_n = wptr + 1'b1;
    assign rptr_n = rptr + 1'b1;

    always_ff @(posedge wr_clk) begin
        if (rst) begin
            wptr <= '0; wgray <= '0; rg1 <= '0; rg2 <= '0; wbusy_cnt <= 4'd4; overflow <= 1'b0;
        end else begin
            if (wbusy_cnt != 4'd0) wbusy_cnt <= wbusy_cnt - 4'd1;
            overflow <= wr_en & full & ~wr_rst_busy;
            if (wr_en & ~full & ~wr_rst_busy) begin
                mem[wptr[AW-1:0]] <= din;
                wptr  <= wptr_n;
                wgray <= wptr_n ^ (wptr_n >> 1);
            end
            rg1 <= rgray;
            rg2 <= rg1;
        end
    end

    always_ff @(posedge rd_clk) begin
        rst_rd <= {rst_rd[0], rst};
        if (rst_rd[1]) begin
            rptr <= '0; rgray <= '0; wg1 <= '0; wg2 <= '0; rbusy_cnt <= 4'd3; underflow <= 1'b0;
        end else begin
            if (rbusy_cnt != 4'd0) rbusy_cnt <= rbusy_cnt - 4'd1;
            underflow <= rd_en & empty & ~rd_rst_busy;
            if (rd_en & ~empty & ~rd_rst_busy) begin
                rptr  <= rptr_n;
                rgray <= rptr_n ^ (rptr_n >> 1);
            end
            wg1 <= wgray;
            wg2 <= wg1;
        end
    end
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'h0000_0000;
endmodule

module IBUFDS_GTE4 #(
    parameter logic       REFCLK_EN_TX_PATH  = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX    = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic ODIV2
);
    assign ODIV2 = I;
endmodule

module BUFG_GT (
    input  logic       I,
    input  logic       CE,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    input  logic [2:0] DIV,
    output logic       O
);
    assign O = I;
endmodule

`endif
