// Register core of the asynchronous FIFO soak test.
// clk (25 MHz clk_c3): register bus, writer, CTRL, snapshot registers, LEDs.  clk_gt (156.25 MHz): reader.
// rst is the raw active-high reset: xpm_cdc_async_rst makes it assert asynchronously and release
// synchronously in each domain; everything else uses the synchronised resets as synchronous resets.
//
// Readings chosen where the spec allows two:
//  * CLEAR does not touch the snapshot registers (0x014..0x02C): they keep the last latched values until the
//    next SNAPSHOT write (the other reading: CLEAR zeroes them). A pending INJECT also survives CLEAR.
//  * led[1] is cleared by CLEAR (the counters it flags are then zero).
//  * A SNAPSHOT publishes all seven values in one clock (staged, committed when the reader's counters arrive).
module p5_async_fifo_core #(
    parameter logic [31:0] DESIGN_ID            = 32'h20950001,
    parameter int          FIFO_DEPTH           = 512,
    parameter logic [31:0] PRBS_SEED            = 32'h7FFFFFFF,
    parameter int          SLOW_READ_DIV_CYCLES = 8
) (
    input  logic        clk,        // clk_c3, bus and writer clock
    input  logic        clk_gt,     // reader clock
    input  logic        rst,        // raw reset, active high
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable,
    output logic        rst_bus     // reset synchronised to clk, for jtag_bus
);
    localparam int AW = $clog2(FIFO_DEPTH);

    assign sfp_tx_disable = 1'b1;

    // ---------------------------------------------------------------- resets
    logic rst_c, rst_g;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_c (
        .dest_arst(rst_c), .dest_clk(clk), .src_arst(rst));
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_g (
        .dest_arst(rst_g), .dest_clk(clk_gt), .src_arst(rst));
    assign rst_bus = rst_c;

    // ---------------------------------------------------------------- BUILD word
    logic [31:0] usr_data, build_word;
    logic        usr_valid;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .DATAVALID(usr_valid));
    assign build_word = usr_valid ? usr_data : 32'h0;

    // ---------------------------------------------------------------- control registers (clk)
    logic        run, slow;
    logic [31:0] scratch;
    logic [1:0]  inj_c, snap_c;
    logic        ctrl_wr, start_now, clear_now, snap_wr;

    assign ctrl_wr   = h_we && (h_addr == 12'h010);
    assign start_now = ctrl_wr & h_wdata[0] & ~run;     // RUN 0 to 1
    assign clear_now = ctrl_wr & h_wdata[2] & ~run;     // CLEAR only counts while RUN is 0
    assign snap_wr   = h_we && (h_addr == 12'h030);

    always_ff @(posedge clk) begin
        if (rst_c) begin
            run     <= 1'b0;
            slow    <= 1'b0;
            scratch <= '0;
            inj_c   <= '0;
            snap_c  <= '0;
        end else if (h_we) begin
            case (h_addr)
                12'h008: scratch <= h_wdata;
                12'h010: begin
                    run  <= h_wdata[0];
                    slow <= h_wdata[1];
                    if (h_wdata[3]) inj_c <= inj_c + 2'd1;
                end
                12'h030: snap_c <= snap_c + 2'd1;
                default: ;
            endcase
        end
    end

    // ---------------------------------------------------------------- CLEAR flush window (15 clk)
    // Phases: 1..15. The reader side flushes for the whole window; the writer side is held from phase 1 and
    // reset from phase 4 on, so the reader is already flushing when the write pointer jumps to 0.
    logic [3:0] clr_cnt, clr_nxt;
    logic       flush_q, wrst_q;

    always_comb begin
        if (clear_now)            clr_nxt = 4'd1;
        else if (clr_cnt == 4'd0) clr_nxt = 4'd0;
        else                      clr_nxt = clr_cnt + 4'd1;   // 15 + 1 wraps to 0
    end

    always_ff @(posedge clk) begin
        if (rst_c) begin
            clr_cnt <= '0;
            flush_q <= 1'b0;
            wrst_q  <= 1'b0;
        end else begin
            clr_cnt <= clr_nxt;
            flush_q <= (clr_nxt != 4'd0);
            wrst_q  <= (clr_nxt >= 4'd4);
        end
    end

    // ---------------------------------------------------------------- control levels to clk_gt
    logic [2:0] ctl_g;
    logic       run_g, slow_g, flush_g;
    xpm_cdc_array_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(3)) u_ctl (
        .src_clk(clk), .src_in({flush_q, slow, run}), .dest_clk(clk_gt), .dest_out(ctl_g));
    assign run_g   = ctl_g[0];
    assign slow_g  = ctl_g[1];
    assign flush_g = ctl_g[2];

    // INJECT and SNAPSHOT requests cross as 2-bit counters (a change is a request), never as pulses
    logic [1:0] inj_g, snap_g;
    xpm_cdc_gray #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_inj (
        .src_clk(clk), .src_in_bin(inj_c), .dest_clk(clk_gt), .dest_out_bin(inj_g));
    xpm_cdc_gray #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_snapreq (
        .src_clk(clk), .src_in_bin(snap_c), .dest_clk(clk_gt), .dest_out_bin(snap_g));

    // ---------------------------------------------------------------- FIFO, writer, reader
    logic [AW:0]  f_occ;
    logic         f_push, f_pop, f_empty;
    logic [31:0]  f_wdata, f_rdata;
    logic [31:0]  c_words, c_stall, c_ovf, c_occ;
    logic         wrst;

    assign wrst = rst_c | wrst_q;

    p5_fifo_writer #(.SEED(PRBS_SEED[30:0]), .AW(AW)) u_writer (
        .clk(clk), .rst(wrst), .hold(flush_q), .run(run), .start(start_now), .f_occ(f_occ),
        .f_push(f_push), .f_wdata(f_wdata),
        .c_words(c_words), .c_stall(c_stall), .c_ovf(c_ovf), .c_occ(c_occ));

    async_fifo #(.AW(AW), .DW(32)) u_fifo (
        .wclk(clk), .wrst(wrst), .push(f_push), .wdata(f_wdata), .w_occ(f_occ),
        .rclk(clk_gt), .rrst(rst_g | flush_g), .pop(f_pop), .rdata(f_rdata), .r_empty(f_empty));

    logic        hs_send, hs_rcv, hs_req, err_g;
    logic [0:0]  err_c;
    logic [95:0] hs_data, hs_out;

    p5_fifo_reader #(.SEED(PRBS_SEED[30:0]), .SLOW_DIV(SLOW_READ_DIV_CYCLES)) u_reader (
        .clk(clk_gt), .rst_hard(rst_g), .flush(flush_g), .run(run_g), .slow(slow_g),
        .inj_cnt(inj_g), .snap_cnt(snap_g),
        .f_empty(f_empty), .f_pop(f_pop), .f_rdata(f_rdata),
        .hs_send(hs_send), .hs_rcv(hs_rcv), .hs_data(hs_data), .err_flag(err_g));

    // reader counters to the bus domain at SNAPSHOT: handshake, committed together with the writer values
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(4), .WIDTH(96)) u_hs (
        .src_clk(clk_gt), .src_in(hs_data), .src_send(hs_send), .src_rcv(hs_rcv),
        .dest_clk(clk), .dest_ack(1'b0), .dest_out(hs_out), .dest_req(hs_req));

    // sticky error level of the reader to the bus domain
    xpm_cdc_array_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(1)) u_err (
        .src_clk(clk_gt), .src_in(err_g), .dest_clk(clk), .dest_out(err_c));

    // ---------------------------------------------------------------- snapshot registers (clk)
    logic [127:0] w_hold;       // writer values staged at the SNAPSHOT write
    logic [31:0]  snap_ww, snap_wr_c, snap_err, snap_ovf, snap_unf, snap_stall, snap_occ;

    always_ff @(posedge clk) begin
        if (snap_wr) w_hold <= {c_words, c_ovf, c_stall, c_occ};
    end

    always_ff @(posedge clk) begin
        if (rst_c) begin
            snap_ww    <= '0;
            snap_wr_c  <= '0;
            snap_err   <= '0;
            snap_ovf   <= '0;
            snap_unf   <= '0;
            snap_stall <= '0;
            snap_occ   <= '0;
        end else if (hs_req) begin
            snap_ww    <= w_hold[127:96];
            snap_ovf   <= w_hold[95:64];
            snap_stall <= w_hold[63:32];
            snap_occ   <= w_hold[31:0];
            snap_wr_c  <= hs_out[31:0];
            snap_err   <= hs_out[63:32];
            snap_unf   <= hs_out[95:64];
        end
    end

    // ---------------------------------------------------------------- register read
    always_ff @(posedge clk) begin
        if (rst_c) h_rdata <= '0;
        else if (h_re) begin
            case (h_addr)
                12'h000: h_rdata <= DESIGN_ID;
                12'h004: h_rdata <= build_word;
                12'h008: h_rdata <= scratch;
                12'h010: h_rdata <= {30'b0, slow, run};
                12'h014: h_rdata <= snap_ww;
                12'h018: h_rdata <= snap_wr_c;
                12'h01C: h_rdata <= snap_err;
                12'h020: h_rdata <= snap_ovf;
                12'h024: h_rdata <= snap_unf;
                12'h028: h_rdata <= snap_stall;
                12'h02C: h_rdata <= snap_occ;
                default: h_rdata <= '0;
            endcase
        end
    end

    // ---------------------------------------------------------------- LEDs
    logic led_flag;
    always_ff @(posedge clk) begin
        if (rst_c | flush_q)                  led_flag <= 1'b0;
        else if (err_c[0] | (c_ovf != 32'd0)) led_flag <= 1'b1;
    end

    // gated by the asynchronously asserted reset so the LEDs clear without a clock edge
    assign led = {led_flag, run} & {2{~rst_c}};
endmodule
