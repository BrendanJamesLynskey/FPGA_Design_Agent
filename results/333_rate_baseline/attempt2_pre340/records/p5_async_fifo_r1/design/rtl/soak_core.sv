// Register-port core of the async FIFO soak: register map, CTRL, snapshot, LEDs, writer (clk), reader (clk_rd).
// Readings chosen where the spec is open:
//  - RUN and CLEAR/INJECT in one CTRL write: CLEAR/INJECT see the RUN value before that write.
//  - A CLEAR holds the writer off for HOLD_W clk cycles and the reader for 16 clk_rd cycles, so that the
//    restarted pointers cross the clocks before either side uses them (RUN is 0 when CLEAR is accepted).
//  - INJECT written while RUN is 0 is ignored; a pending INJECT stays armed until a word is received (RUN 1),
//    CLEAR or rst.
module soak_core #(
    parameter int COUNTER_WIDTH = 32,
    parameter int FIFO_DEPTH = 512,
    parameter int PRBS_SEED = 2147483647,
    parameter int SLOW_READ_DIV_CYCLES = 8,
    parameter int DESIGN_ID = 546635777,
    parameter int SYNC_STAGES = 2
) (
    input  logic        clk,          // clk_wr: writer and register bus
    input  logic        clk_rd,       // reader clock
    input  logic        rst,          // active high, asynchronous
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int CW = COUNTER_WIDTH;
    localparam int FW = $clog2(FIFO_DEPTH) + 1;
    localparam logic [3:0] HOLD_W = 4'd8;

    // ---------------- resets: asserted asynchronously, released synchronously in each domain
    logic rst_w;
    logic rst_r;
    rst_gen u_rst_gen (.clk_wr(clk), .clk_rd(clk_rd), .rst(rst), .rst_w(rst_w), .rst_r(rst_r));

    // ---------------- BUILD stamp
    logic [31:0] build_word;
    logic        build_valid;
    logic [31:0] build_sync;
    logic [31:0] build_q;
    USR_ACCESSE2 u_usr (.DATA(build_word), .DATAVALID(build_valid));
    // DATA comes from the configuration clock (CCLK) and is static after configuration: it enters the
    // clk domain through a named synchroniser. src_clk is tied to clk (a real clock; unused with SRC_INPUT_REG 0).
    xpm_cdc_array_single #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0),
                           .WIDTH(32)) u_build_cdc (
        .src_clk(clk), .src_in(build_word), .dest_clk(clk), .dest_out(build_sync));
    always_ff @(posedge clk) begin
        // DATAVALID is not needed to qualify the static word
        build_q <= build_valid ? build_sync : build_sync;
    end

    // ---------------- clk (writer / bus) domain
    logic        run;
    logic        slow;
    logic [31:0] scratch;
    logic        clr_p;
    logic [3:0]  clr_cnt;
    logic [3:0]  inj_cnt;
    logic [3:0]  snap_cnt;
    logic [3:0]  hold_w;
    logic        quiet_w;
    logic        active_w;
    logic        led_err;
    logic        err_lvl;

    logic [CW-1:0] ww_cnt, ovf_cnt, stall_cnt, occ_cnt;
    logic [CW-1:0] snap_ww, snap_ovf, snap_stall, snap_occ;
    logic [CW-1:0] snap_wr, snap_err, snap_unf;
    logic          snap_v;
    logic [CW-1:0] dst_wr, dst_err, dst_unf;

    assign quiet_w  = |hold_w;
    assign active_w = run && !quiet_w;

    always_ff @(posedge clk) begin
        if (rst_w) begin
            run        <= 1'b0;
            slow       <= 1'b0;
            scratch    <= '0;
            clr_p      <= 1'b0;
            clr_cnt    <= '0;
            inj_cnt    <= '0;
            snap_cnt   <= '0;
            hold_w     <= HOLD_W;
            led_err    <= 1'b0;
            snap_ww    <= '0;
            snap_ovf   <= '0;
            snap_stall <= '0;
            snap_occ   <= '0;
            snap_wr    <= '0;
            snap_err   <= '0;
            snap_unf   <= '0;
            h_rdata    <= '0;
        end else begin
            clr_p <= 1'b0;
            if (quiet_w) hold_w <= hold_w - 1'b1;
            if (clr_p) hold_w <= HOLD_W;
            if (clr_p) led_err <= 1'b0;
            else if ((err_lvl && !quiet_w) || (|ovf_cnt)) led_err <= 1'b1;

            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    12'h010: begin
                        run  <= h_wdata[0];
                        slow <= h_wdata[1];
                        if (h_wdata[2] && !run) begin
                            clr_p   <= 1'b1;
                            clr_cnt <= clr_cnt + 1'b1;
                        end
                        if (h_wdata[3] && run) inj_cnt <= inj_cnt + 1'b1;
                    end
                    12'h030: begin
                        snap_ww    <= ww_cnt;
                        snap_ovf   <= ovf_cnt;
                        snap_stall <= stall_cnt;
                        snap_occ   <= occ_cnt;
                        snap_cnt   <= snap_cnt + 1'b1;
                    end
                    default: ;
                endcase
            end

            // commit: the clk_rd counters are taken from the handshake only when it delivers a snapshot
            if (snap_v) begin
                snap_wr  <= dst_wr;
                snap_err <= dst_err;
                snap_unf <= dst_unf;
            end

            if (h_re) begin
                case (h_addr)
                    12'h000: h_rdata <= 32'(DESIGN_ID);
                    12'h004: h_rdata <= build_q;
                    12'h008: h_rdata <= scratch;
                    12'h010: h_rdata <= {30'd0, slow, run};
                    12'h014: h_rdata <= 32'(snap_ww);
                    12'h018: h_rdata <= 32'(snap_wr);
                    12'h01C: h_rdata <= 32'(snap_err);
                    12'h020: h_rdata <= 32'(snap_ovf);
                    12'h024: h_rdata <= 32'(snap_unf);
                    12'h028: h_rdata <= 32'(snap_stall);
                    12'h02C: h_rdata <= 32'(snap_occ);
                    default: h_rdata <= 32'd0;
                endcase
            end
        end
    end

    // rst takes the LEDs off at once (asynchronous assertion), the registers follow at the next clock
    assign led = {led_err && !rst_w, run && !rst_w};
    assign sfp_tx_disable = 1'b1;

    // ---------------- FIFO, writer
    logic [FW-1:0] wr_fill;
    logic          wr_full, wr_ovf, wr_en;
    logic [31:0]   wr_data;
    logic          rd_en_f, rd_empty, rd_und;
    logic [31:0]   rd_data;
    logic          clr_r;

    async_fifo #(.DEPTH(FIFO_DEPTH), .DW(32), .SYNC_STAGES(SYNC_STAGES)) u_fifo (
        .clk_wr(clk), .rst_wr(rst_w), .wr_clr(clr_p), .wr_en(wr_en), .wr_data(wr_data),
        .wr_fill(wr_fill), .wr_full(wr_full), .wr_ovf(wr_ovf),
        .clk_rd(clk_rd), .rst_rd(rst_r), .rd_clr(clr_r), .rd_en(rd_en_f), .rd_data(rd_data),
        .rd_empty(rd_empty), .rd_und(rd_und));

    prbs_writer #(.CW(CW), .FW(FW), .SEED(31'(PRBS_SEED))) u_writer (
        .clk(clk), .rst(rst_w), .clr(clr_p), .active(active_w), .fill(wr_fill), .full(wr_full),
        .fifo_ovf(wr_ovf), .wr_en(wr_en), .wr_data(wr_data),
        .ww_cnt(ww_cnt), .ovf_cnt(ovf_cnt), .stall_cnt(stall_cnt), .occ_cnt(occ_cnt));

    // ---------------- clk -> clk_rd crossings
    logic run_r;
    logic slow_r;
    logic inj_r;
    logic snap_req;

    xpm_cdc_array_single #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(1),
                           .WIDTH(2)) u_ctl_cdc (
        .src_clk(clk), .src_in({slow, run}), .dest_clk(clk_rd), .dest_out({slow_r, run_r}));

    event_cdc #(.W(4), .SYNC_STAGES(SYNC_STAGES)) u_ev_clr (
        .src_clk(clk), .src_cnt(clr_cnt), .dest_clk(clk_rd), .dest_rst(rst_r), .dest_ev(clr_r));
    event_cdc #(.W(4), .SYNC_STAGES(SYNC_STAGES)) u_ev_inj (
        .src_clk(clk), .src_cnt(inj_cnt), .dest_clk(clk_rd), .dest_rst(rst_r), .dest_ev(inj_r));
    event_cdc #(.W(4), .SYNC_STAGES(SYNC_STAGES)) u_ev_snap (
        .src_clk(clk), .src_cnt(snap_cnt), .dest_clk(clk_rd), .dest_rst(rst_r), .dest_ev(snap_req));

    // ---------------- reader
    logic [CW-1:0] rd_wr_cnt, rd_err_cnt, rd_unf_cnt;
    logic          err_flag_r;

    prbs_checker #(.CW(CW), .SEED(31'(PRBS_SEED)), .DIV(SLOW_READ_DIV_CYCLES), .HOLD(16)) u_checker (
        .clk(clk_rd), .rst(rst_r), .clr(clr_r), .run(run_r), .slow(slow_r), .inj_arm(inj_r),
        .fifo_empty(rd_empty), .fifo_data(rd_data), .fifo_und(rd_und), .fifo_rd(rd_en_f),
        .wr_cnt(rd_wr_cnt), .err_cnt(rd_err_cnt), .unf_cnt(rd_unf_cnt), .err_flag(err_flag_r));

    // ---------------- clk_rd -> clk crossings
    snapshot_cdc #(.CW(CW), .SYNC_STAGES(SYNC_STAGES)) u_snap (
        .clk_rd(clk_rd), .rst_rd(rst_r), .req(snap_req),
        .cnt_wr(rd_wr_cnt), .cnt_err(rd_err_cnt), .cnt_unf(rd_unf_cnt),
        .clk_wr(clk), .dst_valid(snap_v), .dst_wr(dst_wr), .dst_err(dst_err), .dst_unf(dst_unf));

    // sticky error level for led[1]
    xpm_cdc_array_single #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(1),
                           .WIDTH(1)) u_err_cdc (
        .src_clk(clk_rd), .src_in(err_flag_r), .dest_clk(clk), .dest_out(err_lvl));
endmodule
