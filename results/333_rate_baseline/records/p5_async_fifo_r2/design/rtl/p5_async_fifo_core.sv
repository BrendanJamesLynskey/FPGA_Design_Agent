// Register core of the asynchronous FIFO soak: registers, writer (clk), FIFO, reader (gt_refclk), LEDs.
//
// Readings chosen where the spec allows two:
//  * INJECT and CLEAR read back 0 in CTRL (they are commands; the flip itself is armed in the reader).
//  * CLEAR is accepted only when RUN reads 0 at the clock of the write; RUN written together with CLEAR is
//    held off until the FIFO flush is over, so both sequences restart from the seed together.
//  * SNAPSHOT copies, on one clk edge, the writer-side counters and the latest set of reader counters that
//    crossed by handshake (a few clk_25 clocks old); the reader values can never be newer than the write.
//  * h_rdata loads the addressed register on the clock of h_re and holds it until the next h_re.
module p5_async_fifo_core #(
    parameter int DESIGN_ID               = 546635777,
    parameter int FIFO_DEPTH              = 512,
    parameter int DATA_WIDTH              = 32,
    parameter int PRBS_SEED               = 2147483647,
    parameter int SLOW_READ_PERIOD_CLOCKS = 8
) (
    input  logic        clk,        // writer clock and register-port clock (25 MHz)
    input  logic        rst,        // asynchronous, active high
    input  logic        gt_refclk,  // reader clock (156.25 MHz)
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int          CW   = $clog2(FIFO_DEPTH) + 1;
    localparam logic [31:0] ID_C = 32'(DESIGN_ID);

    assign sfp_tx_disable = 1'b1;

    // ---- resets: asynchronous assert, synchronous release, one per clock domain
    logic rst_w;
    logic rst_r;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_w (
        .dest_clk(clk), .src_arst(rst), .dest_arst(rst_w));
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_r (
        .dest_clk(gt_refclk), .src_arst(rst), .dest_arst(rst_r));

    // ---- BUILD word
    logic [31:0] usr_access;
    USR_ACCESSE2 u_usr (.DATA(usr_access));

    // ---- register state
    logic [31:0] scratch;
    logic        run_q;
    logic        slow_q;
    logic [4:0]  flush_cnt;
    logic        fifo_rst_q;
    logic        clr_w;
    logic        run_eff;
    logic [95:0] live_r;
    logic        err_q;
    logic [31:0] sn_ww;
    logic [31:0] sn_wr;
    logic [31:0] sn_er;
    logic [31:0] sn_ov;
    logic [31:0] sn_un;
    logic [31:0] sn_st;
    logic [31:0] sn_oc;

    // ---- writer-side counters and FIFO wiring
    logic [31:0]           wc_words;
    logic [31:0]           wc_stall;
    logic [31:0]           wc_ovf;
    logic [CW-1:0]         wc_occ;
    logic                  fifo_wr_en;
    logic [DATA_WIDTH-1:0] fifo_din;
    logic [DATA_WIDTH-1:0] fifo_dout;
    logic                  fifo_full;
    logic                  fifo_wbusy;
    logic                  fifo_ovf;
    logic [CW-1:0]         fifo_wcount;
    logic                  fifo_rd_en;
    logic                  fifo_empty;
    logic                  fifo_rbusy;
    logic                  fifo_unf;

    // ---- register-port decode
    logic wr_ctrl;
    logic wr_scr;
    logic wr_snap;
    logic clr_acc;
    logic inj_ev;
    assign wr_ctrl = h_we & (h_addr == 12'h010);
    assign wr_scr  = h_we & (h_addr == 12'h008);
    assign wr_snap = h_we & (h_addr == 12'h030);
    assign clr_acc = wr_ctrl & h_wdata[2] & ~run_q;   // CLEAR while RUN is 1 is ignored
    assign inj_ev  = wr_ctrl & h_wdata[3];

    // RUN reaches the datapath only when no flush is under way
    assign run_eff = run_q & (flush_cnt == 5'd0) & ~clr_w;

    // ---- command channel clk -> gt_refclk (CLEAR, INJECT as a word with request and acknowledge)
    localparam logic [1:0] C_IDLE = 2'd0;
    localparam logic [1:0] C_WAIT = 2'd1;
    localparam logic [1:0] C_DROP = 2'd2;
    logic [1:0] c_st;
    logic       c_send;
    logic [1:0] c_word;
    logic       c_rcv;
    logic       pend_c;
    logic       pend_i;
    logic       cmd_req;
    logic [1:0] cmd_out;
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(2), .WIDTH(2)) u_cmd (
        .src_clk(clk), .src_in(c_word), .src_send(c_send), .src_rcv(c_rcv),
        .dest_clk(gt_refclk), .dest_req(cmd_req), .dest_ack(1'b0), .dest_out(cmd_out));

    // ---- RUN and SLOW_READ levels clk -> gt_refclk
    logic [1:0] rs_in;
    logic [1:0] rs_out;
    assign rs_in = {slow_q, run_eff};
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1), .WIDTH(2)) u_rs (
        .src_clk(clk), .src_in(rs_in), .dest_clk(gt_refclk), .dest_out(rs_out));

    // ---- reader counters gt_refclk -> clk (two alternating handshakes, 96 bits each)
    logic [1:0]  x_send;
    logic [1:0]  x_rcv;
    logic [95:0] x_data0;
    logic [95:0] x_data1;
    logic        x0_req;
    logic        x1_req;
    logic [95:0] x0_out;
    logic [95:0] x1_out;
    logic        x0_q;
    logic        x1_q;
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(2), .WIDTH(96)) u_x0 (
        .src_clk(gt_refclk), .src_in(x_data0), .src_send(x_send[0]), .src_rcv(x_rcv[0]),
        .dest_clk(clk), .dest_req(x0_req), .dest_ack(1'b0), .dest_out(x0_out));
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(2), .WIDTH(96)) u_x1 (
        .src_clk(gt_refclk), .src_in(x_data1), .src_send(x_send[1]), .src_rcv(x_rcv[1]),
        .dest_clk(clk), .dest_req(x1_req), .dest_ack(1'b0), .dest_out(x1_out));
    always_ff @(posedge clk) begin
        x0_q <= x0_req;
        x1_q <= x1_req;
    end

    // ---- writer, FIFO, reader
    p5_writer #(.CW(CW), .DEPTH(FIFO_DEPTH), .PRBS_SEED(PRBS_SEED)) u_wr (
        .clk(clk), .rst(rst_w), .run(run_eff), .clr(clr_w),
        .full(fifo_full), .busy(fifo_wbusy), .overflow(fifo_ovf), .occ(fifo_wcount),
        .wr_en(fifo_wr_en), .din(fifo_din), .words(wc_words), .stall(wc_stall), .ovf(wc_ovf), .occ_max(wc_occ));

    xpm_fifo_async #(
        .CDC_SYNC_STAGES(2), .ECC_MODE("no_ecc"), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0),
        .FIFO_WRITE_DEPTH(FIFO_DEPTH), .READ_DATA_WIDTH(DATA_WIDTH), .READ_MODE("fwft"), .RELATED_CLOCKS(0),
        .SIM_ASSERT_CHK(0), .USE_ADV_FEATURES("0105"), .WAKEUP_TIME(0), .WRITE_DATA_WIDTH(DATA_WIDTH),
        .WR_DATA_COUNT_WIDTH(CW)) u_fifo (
        .rst(fifo_rst_q), .wr_clk(clk), .wr_en(fifo_wr_en), .din(fifo_din), .full(fifo_full),
        .wr_rst_busy(fifo_wbusy), .overflow(fifo_ovf), .wr_data_count(fifo_wcount),
        .rd_clk(gt_refclk), .rd_en(fifo_rd_en), .dout(fifo_dout), .empty(fifo_empty),
        .rd_rst_busy(fifo_rbusy), .underflow(fifo_unf),
        .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0));

    p5_reader #(.PRBS_SEED(PRBS_SEED), .SLOW_PERIOD(SLOW_READ_PERIOD_CLOCKS)) u_rd (
        .clk(gt_refclk), .rst(rst_r), .run(rs_out[0]), .slow(rs_out[1]),
        .fifo_dout(fifo_dout), .fifo_empty(fifo_empty), .fifo_busy(fifo_rbusy), .fifo_underflow(fifo_unf),
        .fifo_rd_en(fifo_rd_en), .cmd_req(cmd_req), .cmd_word(cmd_out),
        .x_rcv(x_rcv), .x_send(x_send), .x_data0(x_data0), .x_data1(x_data1));

    // ---- register read mux
    logic [31:0] rd_mux;
    always_comb begin
        rd_mux = 32'd0;
        case (h_addr)
            12'h000: rd_mux = ID_C;
            12'h004: rd_mux = usr_access;
            12'h008: rd_mux = scratch;
            12'h010: rd_mux = {30'd0, slow_q, run_q};
            12'h014: rd_mux = sn_ww;
            12'h018: rd_mux = sn_wr;
            12'h01C: rd_mux = sn_er;
            12'h020: rd_mux = sn_ov;
            12'h024: rd_mux = sn_un;
            12'h028: rd_mux = sn_st;
            12'h02C: rd_mux = sn_oc;
            default: rd_mux = 32'd0;
        endcase
    end

    // ---- register-domain state
    always_ff @(posedge clk) begin
        if (rst_w) begin
            scratch    <= 32'd0;
            run_q      <= 1'b0;
            slow_q     <= 1'b0;
            flush_cnt  <= 5'd0;
            fifo_rst_q <= 1'b1;
            clr_w      <= 1'b0;
            c_st       <= C_IDLE;
            c_send     <= 1'b0;
            c_word     <= 2'b00;
            pend_c     <= 1'b0;
            pend_i     <= 1'b0;
            live_r     <= 96'd0;
            err_q      <= 1'b0;
            sn_ww      <= 32'd0;
            sn_wr      <= 32'd0;
            sn_er      <= 32'd0;
            sn_ov      <= 32'd0;
            sn_un      <= 32'd0;
            sn_st      <= 32'd0;
            sn_oc      <= 32'd0;
            h_rdata    <= 32'd0;
        end else begin
            clr_w <= clr_acc;
            if (wr_scr) scratch <= h_wdata;
            if (wr_ctrl) begin
                run_q  <= h_wdata[0];
                slow_q <= h_wdata[1];
            end

            // FIFO flush: reset pulse held for 20 clocks after an accepted CLEAR
            fifo_rst_q <= (flush_cnt != 5'd0);
            if (clr_acc)                  flush_cnt <= 5'd20;
            else if (flush_cnt != 5'd0)   flush_cnt <= flush_cnt - 5'd1;

            // command sender
            case (c_st)
                C_IDLE: if (pend_c | pend_i | clr_acc | inj_ev) begin
                    c_word <= {pend_i | inj_ev, pend_c | clr_acc};
                    c_send <= 1'b1;
                    c_st   <= C_WAIT;
                    pend_c <= 1'b0;
                    pend_i <= 1'b0;
                end
                C_WAIT: begin
                    pend_c <= pend_c | clr_acc;
                    pend_i <= pend_i | inj_ev;
                    if (c_rcv) begin
                        c_send <= 1'b0;
                        c_st   <= C_DROP;
                    end
                end
                default: begin
                    pend_c <= pend_c | clr_acc;
                    pend_i <= pend_i | inj_ev;
                    if (~c_rcv) c_st <= C_IDLE;
                end
            endcase

            // latest reader counters (rising edge of either transfer's request)
            if (x0_req & ~x0_q)      live_r <= x0_out;
            else if (x1_req & ~x1_q) live_r <= x1_out;
            if (clr_acc) live_r <= 96'd0;
            err_q <= (|live_r[95:32]) | (|wc_ovf);

            // SNAPSHOT: all seven values copied on this one clock
            if (wr_snap) begin
                sn_ww <= wc_words;
                sn_wr <= live_r[31:0];
                sn_er <= live_r[63:32];
                sn_ov <= wc_ovf;
                sn_un <= live_r[95:64];
                sn_st <= wc_stall;
                sn_oc <= 32'(wc_occ);
            end

            if (h_re) h_rdata <= rd_mux;
        end
    end

    // LEDs: RUN, and any error counter non-zero; the reset gates them with no clock edge
    assign led[0] = run_q & ~rst_w;
    assign led[1] = err_q & ~rst_w;
endmodule
