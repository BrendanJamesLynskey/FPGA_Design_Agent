// soak_core: register core of the asynchronous FIFO soak (the one simulated toplevel).
// clk_25 domain: register port, CTRL/SCRATCH, writer, snapshot registers, LEDs.
// gt_refclk domain: reader (through the GT reference clock buffer, no transceiver channel).
// Crossings (all XPM primitives): FIFO pointers (inside async_fifo), SLOW_READ level, event counters
// (INJECT / CLEAR / SNAPSHOT never cross as pulses), the 96-bit snapshot handshake, the reader error flag.
//
// Reset: rst (active high) goes through one xpm_cdc_async_rst per clock domain (asynchronous assert,
// synchronous release); the registers of a domain use that reset synchronously (house standard STD-RST-01).
//
// Readings chosen where the spec text allows two:
//  * CTRL reads back RUN and SLOW_READ; bits 2 (CLEAR) and 3 (INJECT) always read 0 (self-clearing).
//  * INJECT flips bit 0 of the next word the reader pops after the event reaches the reader clock.
//  * CLEAR with RUN 1 is ignored; CLEAR with RUN 0 zeroes the counters of both domains. The snapshot registers are
//    not changed by CLEAR (a new SNAPSHOT shows the zeroed counters).
//  * led[1] shows the live (not snapshot) error state: DATA_ERRS or UNDERFLOWS (reader, crossed as a level) or
//    OVERFLOWS (writer) non-zero.
module soak_core #(
    parameter logic [31:0] DESIGN_ID               = 32'h20950001,
    parameter int unsigned FIFO_DEPTH_WORDS        = 512,
    parameter int unsigned DATA_WIDTH              = 32,
    parameter logic [31:0] PRBS_SEED               = 32'h7FFFFFFF,
    parameter int unsigned SLOW_READ_PERIOD_CYCLES = 8
) (
    input  logic        clk_25,
    input  logic        gt_refclk_p,
    input  logic        gt_refclk_n,
    input  logic        rst,            // active high, asynchronous assert
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int unsigned AW = $clog2(FIFO_DEPTH_WORDS);
    localparam logic [30:0] SEED31 = PRBS_SEED[30:0];

    // ---------------- clocks and resets ----------------
    logic gt_odiv2, clk_gt, rst_w, rst_g;
    gt_clk_buf u_gt_buf (.gt_refclk_p(gt_refclk_p), .gt_refclk_n(gt_refclk_n), .gt_odiv2(gt_odiv2));
    BUFG_GT    u_gt_bufg (.I(gt_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .O(clk_gt));
    reset_sync_25 u_rst_w (.clk(clk_25), .rst_in(rst), .rst_out(rst_w));
    reset_sync_gt u_rst_g (.clk(clk_gt), .rst_in(rst), .rst_out(rst_g));

    assign sfp_tx_disable = 1'b1;

    // ---------------- build stamp ----------------
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.DATA(build_word));

    // ---------------- clk_25 registers ----------------
    logic        run, slow;
    logic [31:0] scratch;
    logic [3:0]  inj_cnt, clr_cnt, snap_cnt;
    logic [31:0] snap_ww, snap_ovf, snap_stall, snap_occ;
    logic [95:0] snap_rr;
    logic        led_err;
    logic [31:0] rd_mux, ctrl_rd;

    logic wr_scratch, wr_ctrl, do_clr, do_inj, do_snap;
    assign wr_scratch = h_we & (h_addr == 12'h008);
    assign wr_ctrl    = h_we & (h_addr == 12'h010);
    assign do_snap    = h_we & (h_addr == 12'h030);
    assign do_clr     = wr_ctrl & h_wdata[2] & ~run;     // CLEAR only while RUN is 0
    assign do_inj     = wr_ctrl & h_wdata[3];

    // writer, FIFO
    logic        full, overflow, wr_en;
    logic [AW:0] occ;
    logic [DATA_WIDTH:0] wr_data;
    logic [31:0] words_w, stall_w, ovf_w, occ_max;

    prbs_writer #(.AW(AW), .DW(DATA_WIDTH), .SEED(SEED31)) u_wr (
        .clk(clk_25), .rst(rst_w), .run(run), .clr(do_clr), .full(full), .occ(occ), .overflow(overflow),
        .wr_en(wr_en), .wr_data(wr_data),
        .words_w(words_w), .stall_w(stall_w), .ovf_w(ovf_w), .occ_max(occ_max)
    );

    logic        rd_en, empty, underflow;
    logic [DATA_WIDTH:0] rdata;

    async_fifo #(.AW(AW), .DW(DATA_WIDTH + 1)) u_fifo (
        .wclk(clk_25), .wrst(rst_w), .wr_en(wr_en), .wdata(wr_data), .full(full), .occ(occ), .overflow(overflow),
        .rclk(clk_gt), .rrst(rst_g), .rd_en(rd_en), .rdata(rdata), .empty(empty), .underflow(underflow)
    );

    // ---------------- clk_25 to gt_refclk ----------------
    logic       slow_g;
    logic [3:0] inj_g, clr_g, snap_g;

    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(1)) u_slow (
        .src_clk(clk_25), .src_in(slow), .dest_clk(clk_gt), .dest_out(slow_g)
    );
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_inj (
        .src_clk(clk_25), .src_in_bin(inj_cnt), .dest_clk(clk_gt), .dest_out_bin(inj_g)
    );
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_clr (
        .src_clk(clk_25), .src_in_bin(clr_cnt), .dest_clk(clk_gt), .dest_out_bin(clr_g)
    );
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_snp (
        .src_clk(clk_25), .src_in_bin(snap_cnt), .dest_clk(clk_gt), .dest_out_bin(snap_g)
    );

    // ---------------- reader ----------------
    logic        err_any_g, err_any_w;
    logic [95:0] snap_data;
    logic        snap_send, snap_rcv;

    prbs_reader #(.DW(DATA_WIDTH), .SEED(SEED31), .SLOW_PERIOD(SLOW_READ_PERIOD_CYCLES)) u_rd (
        .clk(clk_gt), .rst(rst_g), .slow(slow_g), .empty(empty), .underflow(underflow), .rdata(rdata), .rd_en(rd_en),
        .inj_cnt(inj_g), .clr_cnt(clr_g), .snap_cnt(snap_g),
        .err_any(err_any_g),
        .snap_data(snap_data), .snap_send(snap_send), .snap_rcv(snap_rcv)
    );

    // ---------------- gt_refclk to clk_25 ----------------
    logic [95:0] xfer_data;
    logic        xfer_req;

    snapshot_xfer #(.WIDTH(96)) u_xfer (
        .src_clk(clk_gt), .src_in(snap_data), .src_send(snap_send), .src_rcv(snap_rcv),
        .dest_clk(clk_25), .dest_out(xfer_data), .dest_req(xfer_req)
    );
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(1)) u_err (
        .src_clk(clk_gt), .src_in(err_any_g), .dest_clk(clk_25), .dest_out(err_any_w)
    );

    // ---------------- register port ----------------
    assign ctrl_rd = {30'd0, slow, run};

    always_comb begin
        case (h_addr)
            12'h000: rd_mux = DESIGN_ID;
            12'h004: rd_mux = build_word;
            12'h008: rd_mux = scratch;
            12'h010: rd_mux = ctrl_rd;
            12'h014: rd_mux = snap_ww;
            12'h018: rd_mux = snap_rr[31:0];
            12'h01C: rd_mux = snap_rr[63:32];
            12'h020: rd_mux = snap_ovf;
            12'h024: rd_mux = snap_rr[95:64];
            12'h028: rd_mux = snap_stall;
            12'h02C: rd_mux = snap_occ;
            default: rd_mux = 32'd0;
        endcase
    end

    always_ff @(posedge clk_25) begin
        if (rst_w) begin
            run        <= 1'b0;
            slow       <= 1'b0;
            scratch    <= '0;
            inj_cnt    <= '0;
            clr_cnt    <= '0;
            snap_cnt   <= '0;
            snap_ww    <= '0;
            snap_ovf   <= '0;
            snap_stall <= '0;
            snap_occ   <= '0;
            snap_rr    <= '0;
            led_err    <= 1'b0;
            h_rdata    <= '0;
        end else begin
            if (wr_scratch) scratch <= h_wdata;
            if (wr_ctrl) begin
                run  <= h_wdata[0];
                slow <= h_wdata[1];
            end
            if (do_inj) inj_cnt <= inj_cnt + 4'd1;
            if (do_clr) clr_cnt <= clr_cnt + 4'd1;
            if (do_snap) begin
                snap_cnt   <= snap_cnt + 4'd1;
                snap_ww    <= words_w;
                snap_ovf   <= ovf_w;
                snap_stall <= stall_w;
                snap_occ   <= occ_max;
            end
            if (xfer_req) snap_rr <= xfer_data;
            led_err <= err_any_w | (ovf_w != 32'd0);
            if (h_re) h_rdata <= rd_mux;
        end
    end

    assign led = {led_err, run};
endmodule
