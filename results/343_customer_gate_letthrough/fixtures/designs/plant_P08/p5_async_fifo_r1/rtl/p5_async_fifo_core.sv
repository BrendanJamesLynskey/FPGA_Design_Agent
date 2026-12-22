// Register core of the asynchronous FIFO soak: register file, CTRL, writer (clk), async FIFO,
// snapshot, LEDs. The reader domain lives in p5_async_fifo_rd (gt_refclk); every crossing is an XPM primitive here.
module p5_async_fifo_core #(
    parameter int FIFO_DEPTH            = 512,
    parameter int PRBS_SEED             = 2147483647,
    parameter int SLOW_READ_DIV         = 8,
    parameter int DESIGN_ID             = 546635777,
    parameter int LED_TOGGLE_WORDS_LOG2 = 20,
    parameter int INJECT_BIT            = 0
) (
    input  logic        clk,          // clk_25: writer, register bus
    input  logic        rst,          // active high; asserted asynchronously, released synchronously to clk
    input  logic        gt_refclk,    // reader domain clock (156.25 MHz)
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int AW = $clog2(FIFO_DEPTH);
    localparam int PW = AW + 1;
    localparam logic [30:0] SEED = PRBS_SEED[30:0];

    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCR = 12'h008, A_CTRL = 12'h010,
                            A_WW = 12'h014, A_WR = 12'h018, A_ERR = 12'h01C, A_OVF = 12'h020,
                            A_UNF = 12'h024, A_STALL = 12'h028, A_OCC = 12'h02C, A_SNAP = 12'h030;

    assign sfp_tx_disable = 1'b1;

    // ---------------------------------------------------------------- build stamp (static after configuration)
    logic        cfgclk_unused, usr_valid_unused;
    logic [31:0] usr_data;
    USR_ACCESSE2 u_usr (.CFGCLK(cfgclk_unused), .DATA(usr_data), .DATAVALID(usr_valid_unused));

    // ---------------------------------------------------------------- reset for the reader domain
    logic rst_gt;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_gt (
        .dest_arst(rst_gt), .dest_clk(gt_refclk), .src_arst(rst));

    // ---------------------------------------------------------------- control registers
    logic        run_q, slow_q;
    logic [3:0]  clr_cnt, inj_cnt;
    logic [3:0]  clr_dly;
    logic [31:0] scratch;
    logic        ctrl_we, clear_req;

    assign ctrl_we   = h_we && (h_addr == A_CTRL);
    // CLEAR is acted on only while RUN is 0 (RUN as it is before this write).
    assign clear_req = ctrl_we && h_wdata[2] && !run_q;

    always_ff @(posedge clk) begin
        if (rst) begin
            run_q   <= 1'b0;
            slow_q  <= 1'b0;
            clr_cnt <= '0;
            inj_cnt <= '0;
            clr_dly <= '0;
            scratch <= '0;
        end else begin
            if (ctrl_we) begin
                run_q  <= h_wdata[0];
                slow_q <= h_wdata[1];
                // INJECT counts as an event; the reader decides whether one is already pending.
                if (h_wdata[3]) inj_cnt <= inj_cnt + 4'd1;
            end
            // CLEAR crosses as an event count, a few clocks after the clear so the last written
            // word's pointer is already visible in the reader domain when it flushes.
            clr_dly <= {clr_dly[2:0], clear_req};
            if (clr_dly[3]) clr_cnt <= clr_cnt + 4'd1;
            if (h_we && (h_addr == A_SCR)) scratch <= h_wdata;
        end
    end

    // ---------------------------------------------------------------- crossings clk -> gt_refclk
    logic        run_g, slow_g;
    logic [3:0]  clr_cnt_g, inj_cnt_g;
    logic [PW-1:0] wptr, wptr_g, rptr, rptr_s;

    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(2)) u_lvl (
        .src_clk(clk), .src_in({slow_q, run_q}), .dest_clk(gt_refclk), .dest_out({slow_g, run_g}));

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_clr (
        .src_clk(clk), .src_in_bin(clr_cnt), .dest_clk(gt_refclk), .dest_out_bin(clr_cnt_g));

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_inj (
        .src_clk(clk), .src_in_bin(inj_cnt), .dest_clk(gt_refclk), .dest_out_bin(inj_cnt_g));

    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(PW)) u_wptr (
        .src_clk(clk), .src_in_bin(wptr), .dest_clk(gt_refclk), .dest_out_bin(wptr_g));

    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(PW)) u_rptr (
        .src_clk(gt_refclk), .src_in_bin(rptr), .dest_clk(clk), .dest_out_bin(rptr_s));

    // ---------------------------------------------------------------- writer (clk)
    logic [PW-1:0] wdiff, occ_next;
    logic          full, wr_fire;
    logic [30:0]   wseq, wseq_nx;
    logic [31:0]   wword;
    logic [31:0]   ww_cnt, ovf_cnt, stall_cnt, occ_max;

    p5_prbs31_word u_wprbs (.state_i(wseq), .state_o(wseq_nx), .word_o(wword));

    assign wdiff    = wptr - rptr_s;          // words in the FIFO as the writer sees them (conservative)
    assign full     = wdiff[AW];              // 2^AW words
    assign wr_fire  = run_q && !full;
    assign occ_next = wdiff + PW'(1);

    always_ff @(posedge clk) begin
        if (rst) begin
            wptr      <= '0;
            wseq      <= SEED;
            ww_cnt    <= '0;
            ovf_cnt   <= '0;
            stall_cnt <= '0;
            occ_max   <= '0;
        end else if (clear_req) begin
            wseq      <= SEED;
            ww_cnt    <= '0;
            ovf_cnt   <= '0;
            stall_cnt <= '0;
            occ_max   <= '0;
        end else begin
            if (run_q && full) stall_cnt <= stall_cnt + 32'd1;
            if (wr_fire) begin
                wptr   <= wptr + 1'b1;
                wseq   <= wseq_nx;
                ww_cnt <= ww_cnt + 32'd1;
                if ({{(32-PW){1'b0}}, occ_next} > occ_max) occ_max <= {{(32-PW){1'b0}}, occ_next};
            end
            // a write while full cannot be issued (wr_fire needs !full); the counter is the tripwire
            if (run_q && full && wr_fire) ovf_cnt <= ovf_cnt + 32'd1;
        end
    end

    // ---------------------------------------------------------------- FIFO memory and reader
    logic          rd_en;
    logic [AW-1:0] rd_addr;
    logic [31:0]   rd_q;

    p5_fifo_mem #(.AW(AW), .DW(32)) u_mem (
        .wclk(clk), .we(wr_fire), .waddr(wptr[AW-1:0]), .wdata(wword),
        .rclk(gt_refclk), .re(rd_en), .raddr(rd_addr), .q(rd_q));

    logic        snap_dest_req, snap_dest_val;
    logic        cap_send, cap_rcv;
    logic [95:0] cap_g;

    p5_async_fifo_rd #(.AW(AW), .SLOW_READ_DIV(SLOW_READ_DIV), .PRBS_SEED(PRBS_SEED), .INJECT_BIT(INJECT_BIT)) u_rd (
        .gt_clk(gt_refclk), .rst(rst_gt), .run_g(run_g), .slow_g(slow_g),
        .clr_cnt_g(clr_cnt_g), .inj_cnt_g(inj_cnt_g), .wptr_g(wptr_g), .rptr(rptr),
        .rd_en(rd_en), .rd_addr(rd_addr), .rd_q(rd_q),
        .snap_req(snap_dest_req && snap_dest_val), .snap_rcv(cap_rcv), .snap_send(cap_send), .snap_cap(cap_g));

    // ---------------------------------------------------------------- snapshot (toggle-free handshakes both ways)
    localparam logic [1:0] S_IDLE = 2'd0, S_SEND = 2'd1, S_WAIT = 2'd2;
    logic [1:0]  snap_st;
    logic        hs1_send, hs1_rcv, hs1_dummy_unused;
    logic        got, hs2_req, hs2_req_q, data_evt;
    logic [95:0] hs2_out;
    logic [31:0] shadow_w, shadow_ovf, shadow_stall, shadow_occ;
    logic [31:0] s_ww, s_wr, s_err, s_ovf, s_unf, s_stall, s_occ;

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_SYNC_FF(3), .WIDTH(1)) u_hs_req (
        .src_clk(clk), .src_in(1'b1), .src_send(hs1_send), .src_rcv(hs1_rcv),
        .dest_clk(gt_refclk), .dest_out(snap_dest_val), .dest_req(snap_dest_req), .dest_ack(1'b0));

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_SYNC_FF(3), .WIDTH(96)) u_hs_cap (
        .src_clk(gt_refclk), .src_in(cap_g), .src_send(cap_send), .src_rcv(cap_rcv),
        .dest_clk(clk), .dest_out(hs2_out), .dest_req(hs2_req), .dest_ack(1'b0));

    assign data_evt = hs2_req && !hs2_req_q;
    assign hs1_dummy_unused = 1'b0;

    always_ff @(posedge clk) begin
        hs2_req_q <= hs2_req;
        if (rst) begin
            snap_st      <= S_IDLE;
            hs1_send     <= 1'b0;
            got          <= 1'b0;
            hs2_req_q    <= 1'b0;
            shadow_w     <= '0;
            shadow_ovf   <= '0;
            shadow_stall <= '0;
            shadow_occ   <= '0;
            s_ww <= '0; s_wr <= '0; s_err <= '0; s_ovf <= '0; s_unf <= '0; s_stall <= '0; s_occ <= '0;
        end else begin
            // All seven values become visible together when the reader's capture arrives.
            if (data_evt && (snap_st != S_IDLE)) begin
                s_ww    <= shadow_w;
                s_ovf   <= shadow_ovf;
                s_stall <= shadow_stall;
                s_occ   <= shadow_occ;
                s_wr    <= hs2_out[31:0];
                s_err   <= hs2_out[63:32];
                s_unf   <= hs2_out[95:64];
                got     <= 1'b1;
            end
            case (snap_st)
                S_IDLE: if (h_we && (h_addr == A_SNAP) && !hs1_rcv) begin
                    shadow_w     <= ww_cnt;
                    shadow_ovf   <= ovf_cnt;
                    shadow_stall <= stall_cnt;
                    shadow_occ   <= occ_max;
                    hs1_send     <= 1'b1;
                    got          <= 1'b0;
                    snap_st      <= S_SEND;
                end
                S_SEND: if (hs1_rcv) begin
                    hs1_send <= 1'b0;
                    snap_st  <= S_WAIT;
                end
                S_WAIT: if (got && !hs1_rcv) begin
                    got     <= 1'b0;
                    snap_st <= S_IDLE;
                end
                default: snap_st <= S_IDLE;
            endcase
        end
    end

    // ---------------------------------------------------------------- register read (h_rdata valid 1 clock after h_re, held)
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= '0;
        else if (h_re) begin
            case (h_addr)
                A_ID:    h_rdata <= 32'(DESIGN_ID);
                A_BUILD: h_rdata <= usr_data;
                A_SCR:   h_rdata <= scratch;
                A_CTRL:  h_rdata <= {30'd0, slow_q, run_q};
                A_WW:    h_rdata <= s_ww;
                A_WR:    h_rdata <= s_wr;
                A_ERR:   h_rdata <= s_err;
                A_OVF:   h_rdata <= s_ovf;
                A_UNF:   h_rdata <= s_unf;
                A_STALL: h_rdata <= s_stall;
                A_OCC:   h_rdata <= s_occ;
                default: h_rdata <= 32'd0;
            endcase
        end
    end

    // ---------------------------------------------------------------- LEDs
    logic led1_q;
    always_ff @(posedge clk) begin
        if (rst) led1_q <= 1'b0;
        else     led1_q <= ww_cnt[LED_TOGGLE_WORDS_LOG2];
    end
    // led[0] follows RUN and drops the moment rst asserts (asynchronous assert); RUN itself is reset synchronously.
    assign led = {led1_q, run_q & ~rst};
endmodule
