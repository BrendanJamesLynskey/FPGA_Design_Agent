// p4_fir_dsp_core: register core of the 32-tap symmetric FIR (simulated toplevel).
// clk domain: register port h_*, FIFO host sides, status, LEDs.  clk_dp domain: fir_engine.
// All crossings are XPM primitives: commands and status snapshots by xpm_cdc_handshake,
// samples by xpm_fifo_async, reset by xpm_cdc_async_rst.
//
// Readings chosen where the text allows two:
//  - A write takes effect the clock after h_we (registered at the edge that samples h_we, visible the
//    next cycle); a read samples the register file at the edge that samples h_re, so a write and read in
//    consecutive cycles see the write.
//  - OUT_POP pops at the edge that samples h_re (once per pulse).
//  - CTRL written with CLEAR and RUN together: CLEAR wins, RUN is dropped (as the model does).
//  - RUN with room for fewer samples than the input FIFO holds processes only as many as fit.
//  - A push in the second clock after a CLEAR write is accepted (the input FIFO reset is one clock wide).
module p4_fir_dsp_core #(
    parameter integer DESIGN_ID = 546570241,
    parameter integer FIFO_DEPTH = 1024,
    parameter integer SHIFT = 15,
    parameter integer ROUND_CONST = 16384
) (
    input  logic        clk,
    input  logic        clk_dp,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam integer CW = $clog2(2 * FIFO_DEPTH) + 1;

    assign sfp_tx_disable = 1'b1;

    // ---------------- build stamp ----------------
    logic [31:0] build_word;
`ifdef SYNTHESIS
    USR_ACCESSE2 u_usr_access (.CFGCLK(), .DATA(build_word), .DATAVALID());
`else
    assign build_word = 32'd0;   // BUILD reads 0 in simulation
`endif

    // ---------------- reset for the datapath domain ----------------
    logic rst_src_q;
    logic rst_dp;
    always_ff @(posedge clk) rst_src_q <= rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_dp (
        .src_arst(rst_src_q), .dest_clk(clk_dp), .dest_arst(rst_dp));

    // ---------------- register decode ----------------
    logic [9:0]  w_idx;
    logic        wr_scratch;
    logic        wr_ctrl;
    logic        wr_push;
    logic        clear_acc;
    logic        run_req;
    logic [31:0] scratch;
    assign w_idx      = h_addr[11:2];
    assign wr_scratch = h_we && (w_idx == 10'd2);
    assign wr_ctrl    = h_we && (w_idx == 10'd4);
    assign wr_push    = h_we && (w_idx == 10'd5);
    assign clear_acc  = wr_ctrl && h_wdata[0];
    assign run_req    = wr_ctrl && h_wdata[1] && !h_wdata[0];

    // ---------------- FIFOs ----------------
    logic [CW-1:0] in_wr_cnt;
    logic [CW-1:0] out_rd_cnt;
    logic [15:0]   in_dout;
    logic          in_empty;
    logic          in_wr_rst_busy;
    logic [15:0]   out_dout;
    logic          out_empty;
    logic          out_rd_rst_busy;
    logic          out_wr_rst_busy;
    logic          in_rd_en_dp;
    logic          out_wr_en_dp;
    logic [15:0]   out_din_dp;
    logic          out_rst_dp;
    logic          out_rd_en;
    logic          push_ok;
    logic          in_rst_pin;     // reset pin of the input FIFO
    logic          in_rst_blk;     // same condition, used by the push gate
    logic          clr_pend;

    // input FIFO reset: one clock after power-on reset and after every CLEAR write
    always_ff @(posedge clk) begin
        in_rst_pin <= rst | clear_acc;
        in_rst_blk <= rst | clear_acc;
    end

    assign push_ok = wr_push && (in_wr_cnt < CW'(FIFO_DEPTH)) && !in_rst_blk && !in_wr_rst_busy;

    logic unused_in_almost_empty, unused_in_almost_full, unused_in_data_valid, unused_in_dbiterr;
    logic unused_in_full, unused_in_overflow, unused_in_prog_empty, unused_in_prog_full;
    logic unused_in_rd_rst_busy, unused_in_sbiterr, unused_in_underflow, unused_in_wr_ack;
    logic [CW-1:0] unused_in_rd_cnt;

    xpm_fifo_async #(
        .CDC_SYNC_STAGES(3), .DOUT_RESET_VALUE("0"), .ECC_MODE("no_ecc"), .FIFO_MEMORY_TYPE("block"),
        .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2 * FIFO_DEPTH), .FULL_RESET_VALUE(0),
        .PROG_EMPTY_THRESH(10), .PROG_FULL_THRESH(10), .RD_DATA_COUNT_WIDTH(CW), .READ_DATA_WIDTH(16),
        .READ_MODE("fwft"), .RELATED_CLOCKS(0), .SIM_ASSERT_CHK(0), .USE_ADV_FEATURES("0404"),
        .WAKEUP_TIME(0), .WRITE_DATA_WIDTH(16), .WR_DATA_COUNT_WIDTH(CW)
    ) u_in_fifo (
        .almost_empty(unused_in_almost_empty), .almost_full(unused_in_almost_full),
        .data_valid(unused_in_data_valid), .dbiterr(unused_in_dbiterr), .dout(in_dout),
        .empty(in_empty), .full(unused_in_full), .overflow(unused_in_overflow),
        .prog_empty(unused_in_prog_empty), .prog_full(unused_in_prog_full),
        .rd_data_count(unused_in_rd_cnt), .rd_rst_busy(unused_in_rd_rst_busy),
        .sbiterr(unused_in_sbiterr), .underflow(unused_in_underflow), .wr_ack(unused_in_wr_ack),
        .wr_data_count(in_wr_cnt), .wr_rst_busy(in_wr_rst_busy),
        .din(h_wdata[15:0]), .injectdbiterr(1'b0), .injectsbiterr(1'b0),
        .rd_clk(clk_dp), .rd_en(in_rd_en_dp), .rst(in_rst_pin), .sleep(1'b0),
        .wr_clk(clk), .wr_en(push_ok));

    logic unused_out_almost_empty, unused_out_almost_full, unused_out_data_valid, unused_out_dbiterr;
    logic unused_out_full, unused_out_overflow, unused_out_prog_empty, unused_out_prog_full;
    logic unused_out_sbiterr, unused_out_underflow, unused_out_wr_ack;
    logic [CW-1:0] unused_out_wr_cnt;

    xpm_fifo_async #(
        .CDC_SYNC_STAGES(3), .DOUT_RESET_VALUE("0"), .ECC_MODE("no_ecc"), .FIFO_MEMORY_TYPE("block"),
        .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2 * FIFO_DEPTH), .FULL_RESET_VALUE(0),
        .PROG_EMPTY_THRESH(10), .PROG_FULL_THRESH(10), .RD_DATA_COUNT_WIDTH(CW), .READ_DATA_WIDTH(16),
        .READ_MODE("fwft"), .RELATED_CLOCKS(0), .SIM_ASSERT_CHK(0), .USE_ADV_FEATURES("0404"),
        .WAKEUP_TIME(0), .WRITE_DATA_WIDTH(16), .WR_DATA_COUNT_WIDTH(CW)
    ) u_out_fifo (
        .almost_empty(unused_out_almost_empty), .almost_full(unused_out_almost_full),
        .data_valid(unused_out_data_valid), .dbiterr(unused_out_dbiterr), .dout(out_dout),
        .empty(out_empty), .full(unused_out_full), .overflow(unused_out_overflow),
        .prog_empty(unused_out_prog_empty), .prog_full(unused_out_prog_full),
        .rd_data_count(out_rd_cnt), .rd_rst_busy(out_rd_rst_busy),
        .sbiterr(unused_out_sbiterr), .underflow(unused_out_underflow), .wr_ack(unused_out_wr_ack),
        .wr_data_count(unused_out_wr_cnt), .wr_rst_busy(out_wr_rst_busy),
        .din(out_din_dp), .injectdbiterr(1'b0), .injectsbiterr(1'b0),
        .rd_clk(clk), .rd_en(out_rd_en), .rst(out_rst_dp), .sleep(1'b0),
        .wr_clk(clk_dp), .wr_en(out_wr_en_dp));

    // ---------------- command crossing clk -> clk_dp ----------------
    logic        cmd_send = 1'b0;
    logic        cmd_rcv;
    logic [16:0] cmd_in;
    logic [16:0] cmd_out;
    logic        cmd_req_dp;
    logic        cmd_ack_dp;

    xpm_cdc_handshake #(.DEST_EXT_HSK(1), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(3), .WIDTH(17)) u_cmd_hs (
        .src_clk(clk), .src_in(cmd_in), .src_send(cmd_send), .src_rcv(cmd_rcv),
        .dest_clk(clk_dp), .dest_out(cmd_out), .dest_req(cmd_req_dp), .dest_ack(cmd_ack_dp));

    // ---------------- status crossing clk_dp -> clk ----------------
    logic        snap_send_dp;
    logic        snap_rcv_dp;
    logic [68:0] snap_in_dp;
    logic [68:0] snap_out;
    logic        snap_req;

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(4), .WIDTH(69)) u_snap_hs (
        .src_clk(clk_dp), .src_in(snap_in_dp), .src_send(snap_send_dp), .src_rcv(snap_rcv_dp),
        .dest_clk(clk), .dest_out(snap_out), .dest_req(snap_req), .dest_ack(1'b0));

    // ---------------- datapath engine ----------------
    fir_engine #(.SHIFT(SHIFT), .ROUND_CONST(ROUND_CONST)) u_engine (
        .clk_dp(clk_dp), .rst_dp(rst_dp),
        .cmd_req(cmd_req_dp), .cmd_word(cmd_out), .cmd_ack(cmd_ack_dp),
        .in_rd_en(in_rd_en_dp), .in_dout(in_dout), .in_empty(in_empty),
        .out_wr_en(out_wr_en_dp), .out_din(out_din_dp), .out_fifo_rst(out_rst_dp),
        .out_rst_busy(out_wr_rst_busy),
        .snap_data(snap_in_dp), .snap_send(snap_send_dp), .snap_rcv(snap_rcv_dp));

    // ---------------- clk-domain control ----------------
    logic [1:0]    clr_epoch;
    logic [1:0]    epoch_ack;
    logic [1:0]    run_id;
    logic          busy_clk;
    logic          pend_clear;
    logic          pend_run;
    logic [10:0]   run_n;
    logic [31:0]   sat_clk;
    logic [31:0]   done_clk;
    logic [CW-1:0] out_cnt_m;
    logic [CW-1:0] room;
    logic [CW-1:0] n_calc;
    logic          run_acc;

    assign clr_pend  = (epoch_ack != clr_epoch);
    assign out_cnt_m = clr_pend ? '0 : out_rd_cnt;
    assign room      = (out_cnt_m >= CW'(FIFO_DEPTH)) ? '0 : (CW'(FIFO_DEPTH) - out_cnt_m);
    assign n_calc    = (in_wr_cnt < room) ? in_wr_cnt : room;
    assign run_acc   = run_req && !busy_clk && (n_calc != '0);

    always_ff @(posedge clk) begin
        if (rst) begin
            cmd_send   <= cmd_send & ~cmd_rcv;   // an open handshake is completed, never dropped
            pend_clear <= 1'b0;
            pend_run   <= 1'b0;
            run_n      <= 11'd0;
            clr_epoch  <= 2'd0;
            epoch_ack  <= 2'd0;
            run_id     <= 2'd0;
            busy_clk   <= 1'b0;
            sat_clk    <= 32'd0;
            done_clk   <= 32'd0;
        end else begin
            // send a pending command when the crossing is idle (CLEAR first)
            if (cmd_send) begin
                if (cmd_rcv) cmd_send <= 1'b0;
            end else if (!cmd_rcv) begin
                if (pend_clear) begin
                    cmd_in     <= {clr_epoch, run_id, 11'd0, 1'b0, 1'b1};
                    cmd_send   <= 1'b1;
                    pend_clear <= 1'b0;
                end else if (pend_run) begin
                    cmd_in     <= {clr_epoch, run_id, run_n, 1'b1, 1'b0};
                    cmd_send   <= 1'b1;
                    pend_run   <= 1'b0;
                end
            end
            // status snapshot from the datapath
            if (snap_req) begin
                epoch_ack <= snap_out[68:67];
                if (snap_out[68:67] == clr_epoch) begin
                    sat_clk  <= snap_out[63:32];
                    done_clk <= snap_out[31:0];
                    if (snap_out[66:65] == run_id && !snap_out[64]) busy_clk <= 1'b0;
                end
            end
            // host commands
            if (clear_acc) begin
                clr_epoch  <= clr_epoch + 2'd1;
                pend_clear <= 1'b1;
                pend_run   <= 1'b0;
                busy_clk   <= 1'b0;
                sat_clk    <= 32'd0;
                done_clk   <= 32'd0;
            end
            if (run_acc) begin
                run_id   <= run_id + 2'd1;
                pend_run <= 1'b1;
                run_n    <= n_calc[10:0];
                busy_clk <= 1'b1;
            end
        end
    end

    // ---------------- register read ----------------
    logic [31:0] rd_val;
    logic [31:0] status_w;
    logic [23:0] hb;

    assign status_w = {out_cnt_m, 4'd0, in_wr_cnt, 3'd0, busy_clk};
    assign out_rd_en = h_re && (w_idx == 10'd6) && !out_empty && !clr_pend && !out_rd_rst_busy;

    always_comb begin
        rd_val = 32'd0;
        case (w_idx)
            10'd0:   rd_val = DESIGN_ID[31:0];
            10'd1:   rd_val = build_word;
            10'd2:   rd_val = scratch;
            10'd6:   rd_val = (!out_empty && !clr_pend) ? {16'h8000, out_dout} : 32'd0;
            10'd7:   rd_val = status_w;
            10'd8:   rd_val = sat_clk;
            10'd9:   rd_val = done_clk;
            default: rd_val = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch <= 32'd0;
            h_rdata <= 32'd0;
            hb      <= 24'd0;
        end else begin
            hb <= hb + 24'd1;
            if (wr_scratch) scratch <= h_wdata;
            if (h_re) h_rdata <= rd_val;
        end
    end

    assign led = {hb[23], busy_clk};

    logic unused_bits;
    assign unused_bits = &{1'b0, h_addr[1:0], unused_in_almost_empty, unused_in_almost_full,
                           unused_in_data_valid, unused_in_dbiterr, unused_in_full, unused_in_overflow,
                           unused_in_prog_empty, unused_in_prog_full, unused_in_rd_rst_busy,
                           unused_in_sbiterr, unused_in_underflow, unused_in_wr_ack, unused_in_rd_cnt,
                           unused_out_almost_empty, unused_out_almost_full, unused_out_data_valid,
                           unused_out_dbiterr, unused_out_full, unused_out_overflow,
                           unused_out_prog_empty, unused_out_prog_full, unused_out_sbiterr,
                           unused_out_underflow, unused_out_wr_ack, unused_out_wr_cnt};
endmodule
