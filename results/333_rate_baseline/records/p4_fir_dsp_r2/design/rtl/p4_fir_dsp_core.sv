// p4_fir_dsp_core: register core of the 32-tap symmetric FIR with two 1024 x 16 FIFOs.
// clk domain: the h_* register port, CTRL / STATUS, the FIFO bus-side ends, the command sender.
// clk_dp domain: fir_dp / fir_pipe (instantiated here); the only registers clocked by clk_dp live there.
// Crossings: in_fifo / out_fifo (xpm_fifo_async), the run/clear command (xpm_cdc_handshake, clk -> clk_dp)
// and the counters (xpm_cdc_gray, clk_dp -> clk). No pulse synchroniser.
//
// Readings chosen where the request leaves two:
//  * CTRL written with CLEAR and RUN both set: CLEAR first, then RUN (the run sees empty FIFOs).
//  * RUN written while BUSY is ignored (unless the same write also holds CLEAR).
//  * SAT_COUNT counts an output that is clipped or equals 0x7FFF / 0x8000 (as model.py does).
//  * RUN processes at most the free space of the output FIFO (taken when the command is sent); the rest
//    stays in the input FIFO.
//  * IN_PUSH is ignored while the input FIFO is full or is being reset by CLEAR.
//  * BUSY falls 7 clocks after the datapath reports the end of the run, so counts and FIFO flags are settled.
//  * CLEAR also zeroes SCRATCH (the request does not say whether CLEAR touches SCRATCH; the bench
//    reads every register as 0 after CLEAR, so this reading is chosen; the other reading leaves SCRATCH).
module p4_fir_dsp_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20940001
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        clk_dp,
    input  logic        rst_dp,
    input  logic        locked,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [11:0] A_ID    = 12'h000;
    localparam logic [11:0] A_BUILD = 12'h004;
    localparam logic [11:0] A_SCR   = 12'h008;
    localparam logic [11:0] A_CTRL  = 12'h010;
    localparam logic [11:0] A_PUSH  = 12'h014;
    localparam logic [11:0] A_POP   = 12'h018;
    localparam logic [11:0] A_STAT  = 12'h01C;
    localparam logic [11:0] A_SAT   = 12'h020;
    localparam logic [11:0] A_DONE  = 12'h024;

    localparam logic [1:0] HS_IDLE = 2'd0;
    localparam logic [1:0] HS_SEND = 2'd1;
    localparam logic [1:0] HS_WAIT = 2'd2;

    // ---- build stamp (USR_ACCESSE2 on hardware, 0 in simulation)
    logic [31:0] build_stamp;
`ifdef SYNTHESIS
    USR_ACCESSE2 u_usr (.CFGCLK(), .DATA(build_stamp), .DATAVALID());
`else
    assign build_stamp = 32'd0;
`endif

    // ---- clk domain state
    logic [31:0] scratch;
    logic        busy, pend_clear, pend_run;
    logic [1:0]  hs_st;
    logic [12:0] src_in;
    logic        src_send, src_rcv;
    logic [3:0]  launched;
    logic [2:0]  sc;
    logic [1:0]  in_rst_cnt;
    logic [10:0] in_wr_cnt, out_rd_cnt;

    // ---- crossing signals
    logic        dp_cmd_req;
    logic [12:0] dp_cmd_data;
    logic        dp_in_rd_en, dp_out_wr_en, dp_out_rst;
    logic [15:0] dp_out_din;
    logic [10:0] dp_in_rd_cnt, dp_out_wr_cnt;
    logic [31:0] dp_done, dp_sat;
    logic [3:0]  dp_end;
    logic [10:0] in_rd_s, out_wr_s;
    logic [31:0] done_s, sat_s;
    logic [3:0]  end_s;

    // ---- FIFO flags
    logic [15:0] in_dout, out_dout;
    logic        in_full, in_wr_busy, in_empty, in_rd_busy;
    logic        out_full, out_wr_busy, out_empty, out_rd_busy;

    // ---- decode (clk domain)
    wire we_ctrl    = h_we && (h_addr == A_CTRL);
    wire ctrl_clear = we_ctrl && h_wdata[0];
    wire ctrl_run   = we_ctrl && h_wdata[1] && (h_wdata[0] || !busy);
    wire in_fifo_rst = rst || (in_rst_cnt != 2'd0);
    wire [10:0] in_count  = in_wr_cnt - in_rd_s;
    wire [10:0] out_count = out_wr_s - out_rd_cnt;
    wire push_ok  = h_we && (h_addr == A_PUSH) && !in_count[10] && !in_full && !in_wr_busy && !in_fifo_rst;
    wire out_valid = !out_empty && !out_rd_busy && (out_count != 11'd0);
    wire pop_ok   = h_re && (h_addr == A_POP) && out_valid;
    wire launch   = (hs_st == HS_IDLE) && (pend_clear || pend_run);
    wire cond_done = (hs_st == HS_IDLE) && !pend_run && !pend_clear && (launched == end_s);
    // budget for a RUN: free space of the output FIFO (a CLEAR in the same command empties it)
    wire [10:0] bud = pend_clear ? 11'd1024 : (out_count[10] ? 11'd0 : (11'd1024 - out_count));

    assign sfp_tx_disable = 1'b1;
    assign led            = {locked, busy};

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch    <= 32'd0;
            busy       <= 1'b0;
            pend_clear <= 1'b0;
            pend_run   <= 1'b0;
            hs_st      <= HS_IDLE;
            src_send   <= 1'b0;
            src_in     <= 13'd0;
            launched   <= 4'd0;
            sc         <= 3'd0;
            in_rst_cnt <= 2'd0;
            in_wr_cnt  <= 11'd0;
            out_rd_cnt <= 11'd0;
        end else begin
            if (ctrl_clear) scratch <= 32'd0;
            else if (h_we && (h_addr == A_SCR)) scratch <= h_wdata;

            if (ctrl_clear)    in_wr_cnt <= 11'd0;
            else if (push_ok)  in_wr_cnt <= in_wr_cnt + 11'd1;
            if (ctrl_clear)    out_rd_cnt <= 11'd0;
            else if (pop_ok)   out_rd_cnt <= out_rd_cnt + 11'd1;

            if (ctrl_clear)              in_rst_cnt <= 2'd3;
            else if (in_rst_cnt != 2'd0) in_rst_cnt <= in_rst_cnt - 2'd1;

            // BUSY falls once every launched run has ended, and 7 clocks later
            if (busy && cond_done) begin
                if (sc == 3'd6) begin
                    busy <= 1'b0;
                    sc   <= 3'd0;
                end else begin
                    sc <= sc + 3'd1;
                end
            end else begin
                sc <= 3'd0;
            end

            // command sender (one handshake in flight)
            if (launch) begin
                pend_clear <= 1'b0;
                pend_run   <= 1'b0;
            end
            case (hs_st)
                HS_IDLE: begin
                    if (launch) begin
                        src_in   <= {pend_clear, pend_run, bud};
                        src_send <= 1'b1;
                        hs_st    <= HS_SEND;
                        if (pend_run) launched <= launched + 4'd1;
                    end
                end
                HS_SEND: begin
                    if (src_rcv) begin
                        src_send <= 1'b0;
                        hs_st    <= HS_WAIT;
                    end
                end
                HS_WAIT: begin
                    if (!src_rcv) hs_st <= HS_IDLE;
                end
                default: hs_st <= HS_IDLE;
            endcase

            // host writes to CTRL (bits 0 CLEAR and 1 RUN self-clear: they only set the pending flags)
            if (ctrl_clear) begin
                pend_clear <= 1'b1;
                pend_run   <= ctrl_run;
                busy       <= ctrl_run;
            end else if (ctrl_run) begin
                pend_run <= 1'b1;
                busy     <= 1'b1;
            end
        end
    end

    // ---- read data: registered on h_re, holds until the next h_re
    wire [31:0] status = {1'b0, out_count, 4'd0, 1'b0, in_count, 3'd0, busy};
    always_ff @(posedge clk) begin
        if (rst) begin
            h_rdata <= 32'd0;
        end else if (h_re) begin
            case (h_addr)
                A_ID:    h_rdata <= DESIGN_ID;
                A_BUILD: h_rdata <= build_stamp;
                A_SCR:   h_rdata <= scratch;
                A_POP:   h_rdata <= pop_ok ? {1'b1, 15'd0, out_dout} : 32'd0;
                A_STAT:  h_rdata <= status;
                A_SAT:   h_rdata <= sat_s;
                A_DONE:  h_rdata <= done_s;
                default: h_rdata <= 32'd0;   // CTRL, IN_PUSH read 0; unmapped reads 0
            endcase
        end
    end

    // ---- command crossing clk -> clk_dp
    xpm_cdc_handshake #(
        .DEST_EXT_HSK   (0),
        .DEST_SYNC_FF   (3),
        .INIT_SYNC_FF   (0),
        .SIM_ASSERT_CHK (0),
        .SRC_SYNC_FF    (3),
        .WIDTH          (13)
    ) u_cmd_hs (
        .src_clk  (clk),
        .src_in   (src_in),
        .src_send (src_send),
        .src_rcv  (src_rcv),
        .dest_clk (clk_dp),
        .dest_out (dp_cmd_data),
        .dest_req (dp_cmd_req),
        .dest_ack (1'b0)
    );

    // ---- counters clk_dp -> clk
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(11)) u_g_inrd (
        .src_clk(clk_dp), .src_in_bin(dp_in_rd_cnt), .dest_clk(clk), .dest_out_bin(in_rd_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(11)) u_g_outwr (
        .src_clk(clk_dp), .src_in_bin(dp_out_wr_cnt), .dest_clk(clk), .dest_out_bin(out_wr_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_done (
        .src_clk(clk_dp), .src_in_bin(dp_done), .dest_clk(clk), .dest_out_bin(done_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_sat (
        .src_clk(clk_dp), .src_in_bin(dp_sat), .dest_clk(clk), .dest_out_bin(sat_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_g_end (
        .src_clk(clk_dp), .src_in_bin(dp_end), .dest_clk(clk), .dest_out_bin(end_s));

    // ---- FIFOs
    in_fifo u_in_fifo (
        .wr_clk      (clk),
        .rst         (in_fifo_rst),
        .wr_en       (push_ok),
        .din         (h_wdata[15:0]),
        .full        (in_full),
        .wr_rst_busy (in_wr_busy),
        .rd_clk      (clk_dp),
        .rd_en       (dp_in_rd_en),
        .dout        (in_dout),
        .empty       (in_empty),
        .rd_rst_busy (in_rd_busy)
    );
    out_fifo u_out_fifo (
        .wr_clk      (clk_dp),
        .rst         (dp_out_rst),
        .wr_en       (dp_out_wr_en),
        .din         (dp_out_din),
        .full        (out_full),
        .wr_rst_busy (out_wr_busy),
        .rd_clk      (clk),
        .rd_en       (pop_ok),
        .dout        (out_dout),
        .empty       (out_empty),
        .rd_rst_busy (out_rd_busy)
    );

    // ---- datapath control and FIR (clk_dp)
    fir_dp u_dp (
        .clk        (clk_dp),
        .rst        (rst_dp),
        .cmd_req    (dp_cmd_req),
        .cmd_data   (dp_cmd_data),
        .in_dout    (in_dout),
        .in_empty   (in_empty),
        .in_busy    (in_rd_busy),
        .in_rd_en   (dp_in_rd_en),
        .out_wr_en  (dp_out_wr_en),
        .out_din    (dp_out_din),
        .out_busy   (out_wr_busy),
        .out_full   (out_full),
        .out_rst    (dp_out_rst),
        .in_rd_cnt  (dp_in_rd_cnt),
        .out_wr_cnt (dp_out_wr_cnt),
        .done_cnt   (dp_done),
        .sat_cnt    (dp_sat),
        .end_cnt    (dp_end)
    );
endmodule
