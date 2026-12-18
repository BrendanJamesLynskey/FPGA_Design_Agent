// Register core of the async FIFO soak: JTAG register port (clk25), PRBS-31 writer (clk25), 512 x 32 async FIFO,
// reader (gt_refclk, rd_side), the two handshake crossings, LEDs and sfp_tx_disable.
//
// Readings chosen where the request allows two:
//  - CLEAR accepted only if RUN was 0 before the write (a write of RUN=1 and CLEAR=1 together to a stopped design clears).
//  - A CLEAR holds the writer off until the reader reports the clear done (so the FIFO is empty on both sides).
//  - INJECT while one is pending is ignored; INJECT reads 1 in CTRL until the flipped word has been received.
//  - SNAPSHOT latches the four writer-side counters in the write clock and the three reader counters
//    in the reader clock a few clocks later (handshake); all are valid in the shadows within 8 bus clocks.
module p5_async_fifo_core #(
    parameter int DEPTH                = 512,
    parameter int DATA_WIDTH           = 32,
    parameter int PRBS_SEED            = 2147483647,
    parameter int DESIGN_ID            = 546635777,
    parameter int SLOW_READ_DIV_CYCLES = 8,
    parameter int COUNTER_WIDTH        = 32
) (
    input  logic        clk25,
    input  logic        gt_refclk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int CW  = COUNTER_WIDTH;
    localparam int AW  = $clog2(DEPTH);
    localparam int H2W = 7 + 3 * CW;

    assign sfp_tx_disable = 1'b1;

    // ---------------- reset for the reader domain ----------------
    logic rst_r, rst_gt;
    always_ff @(posedge clk25) rst_r <= rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_gt (
        .src_arst(rst_r), .dest_clk(gt_refclk), .dest_arst(rst_gt));

    // ---------------- build stamp ----------------
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.DATA(build_word));

    // ---------------- clk25 state ----------------
    logic [31:0]   scratch;
    logic          run, slow, inj_t, inj_d_rx, err_rd;
    logic [3:0]    snap_cnt, clr_cnt, clr_ack;
    logic [CW-1:0] words_w, stall_w, ovf_w, occ_max;
    logic [CW-1:0] sh_w, sh_r, sh_e, sh_o, sh_u, sh_s, sh_m;
    logic [30:0]   wseq, wseq_n;
    logic [DATA_WIDTH-1:0] wword;

    logic          fifo_full, fifo_ovf, fifo_rd_empty, fifo_rd_under, fifo_rd_en, fifo_rd_flush;
    logic [AW:0]   fifo_occ;
    logic [DATA_WIDTH-1:0] fifo_rd_data;

    logic wr_ctrl, wr_snap, clr_ok, inj_pend, hold, wr_attempt, do_wr, stall;
    assign wr_ctrl    = h_we && (h_addr == 12'h010);
    assign wr_snap    = h_we && (h_addr == 12'h030);
    assign clr_ok     = wr_ctrl && h_wdata[2] && !run;
    assign inj_pend   = inj_t ^ inj_d_rx;
    assign hold       = (clr_cnt != clr_ack);
    assign wr_attempt = run && !hold;
    assign do_wr      = wr_attempt && !fifo_full;
    assign stall      = wr_attempt && fifo_full;

    prbs31_step #(.DATA_WIDTH(DATA_WIDTH)) u_wprbs (.state(wseq), .next_state(wseq_n), .word(wword));

    // ---------------- handshake crossings ----------------
    logic [10:0]    bundle, h1_in, bundle_sent, b_data;
    logic           h1_send, h1_rcv, b_req;
    logic [H2W-1:0] h2_out, h2_data;
    logic           h2_req, h2_send, h2_rcv;

    assign bundle = {snap_cnt, clr_cnt, inj_t, slow, run};

    ctrl_cdc u_ctrl_cdc (
        .src_clk(clk25), .src_in(h1_in), .src_send(h1_send), .src_rcv(h1_rcv),
        .dest_clk(gt_refclk), .dest_out(b_data), .dest_req(b_req));

    snap_cdc #(.WIDTH(H2W)) u_snap_cdc (
        .src_clk(gt_refclk), .src_in(h2_data), .src_send(h2_send), .src_rcv(h2_rcv),
        .dest_clk(clk25), .dest_out(h2_out), .dest_req(h2_req));

    // ---------------- FIFO and reader ----------------
    async_fifo #(.DEPTH(DEPTH), .DW(DATA_WIDTH)) u_fifo (
        .wr_clk(clk25), .wr_rst(rst), .wr_en(do_wr), .wr_data(wword),
        .wr_full(fifo_full), .wr_overflow(fifo_ovf), .wr_occ(fifo_occ),
        .rd_clk(gt_refclk), .rd_rst(rst_gt), .rd_en(fifo_rd_en), .rd_flush(fifo_rd_flush),
        .rd_data(fifo_rd_data), .rd_empty(fifo_rd_empty), .rd_underflow(fifo_rd_under));

    rd_side #(.CW(CW), .DW(DATA_WIDTH), .SEED(PRBS_SEED), .DIV(SLOW_READ_DIV_CYCLES)) u_rd (
        .clk(gt_refclk), .rst(rst_gt),
        .rd_en(fifo_rd_en), .rd_flush(fifo_rd_flush), .rd_data(fifo_rd_data),
        .rd_empty(fifo_rd_empty), .rd_underflow(fifo_rd_under),
        .b_req(b_req), .b_data(b_data),
        .h2_send(h2_send), .h2_rcv(h2_rcv), .h2_data(h2_data));

    // ---------------- clk25 logic ----------------
    always_ff @(posedge clk25) begin
        if (rst) begin
            scratch     <= '0;
            run         <= 1'b0;
            slow        <= 1'b0;
            inj_t       <= 1'b0;
            inj_d_rx    <= 1'b0;
            err_rd      <= 1'b0;
            snap_cnt    <= '0;
            clr_cnt     <= '0;
            clr_ack     <= '0;
            words_w     <= '0;
            stall_w     <= '0;
            ovf_w       <= '0;
            occ_max     <= '0;
            wseq        <= PRBS_SEED[30:0];
            sh_w        <= '0;
            sh_r        <= '0;
            sh_e        <= '0;
            sh_o        <= '0;
            sh_u        <= '0;
            sh_s        <= '0;
            sh_m        <= '0;
            h1_send     <= 1'b0;
            h1_in       <= '0;
            bundle_sent <= '0;
            h_rdata     <= '0;
        end else begin
            // register writes (take effect the clock after h_we)
            if (h_we && h_addr == 12'h008) scratch <= h_wdata;
            if (wr_ctrl) begin
                run  <= h_wdata[0];
                slow <= h_wdata[1];
                if (h_wdata[3] && !inj_pend) inj_t <= ~inj_t;
            end
            if (wr_snap) begin
                snap_cnt <= snap_cnt + 4'd1;
                sh_w     <= words_w;
                sh_o     <= ovf_w;
                sh_s     <= stall_w;
                sh_m     <= occ_max;
            end

            // writer
            if (do_wr) begin
                words_w <= words_w + 1'b1;
                wseq    <= wseq_n;
            end
            if (stall)    stall_w <= stall_w + 1'b1;
            if (fifo_ovf) ovf_w   <= ovf_w + 1'b1;
            if (wr_attempt && (CW'(fifo_occ) > occ_max)) occ_max <= CW'(fifo_occ);

            // CLEAR (only while RUN was 0): counters to 0, writer sequence restarted, writer held until the reader is done
            if (clr_ok) begin
                clr_cnt <= clr_cnt + 4'd1;
                words_w <= '0;
                stall_w <= '0;
                ovf_w   <= '0;
                occ_max <= '0;
                wseq    <= PRBS_SEED[30:0];
            end

            // report from the reader domain
            if (h2_req) begin
                err_rd   <= h2_out[3*CW+1];
                inj_d_rx <= h2_out[3*CW+2];
                clr_ack  <= h2_out[3*CW+6:3*CW+3];
                if (h2_out[3*CW]) begin
                    sh_r <= h2_out[CW-1:0];
                    sh_e <= h2_out[2*CW-1:CW];
                    sh_u <= h2_out[3*CW-1:2*CW];
                end
            end

            // control bundle to the reader: one transfer at a time, the latest state each time
            if (h1_send && h1_rcv) begin
                h1_send <= 1'b0;
            end else if (!h1_send && !h1_rcv && (bundle != bundle_sent)) begin
                h1_in       <= bundle;
                bundle_sent <= bundle;
                h1_send     <= 1'b1;
            end

            // register read: value shown the clock after h_re and held
            if (h_re) begin
                case (h_addr)
                    12'h000: h_rdata <= DESIGN_ID[31:0];
                    12'h004: h_rdata <= build_word;
                    12'h008: h_rdata <= scratch;
                    12'h010: h_rdata <= {28'd0, inj_pend, 1'b0, slow, run};
                    12'h014: h_rdata <= 32'(sh_w);
                    12'h018: h_rdata <= 32'(sh_r);
                    12'h01C: h_rdata <= 32'(sh_e);
                    12'h020: h_rdata <= 32'(sh_o);
                    12'h024: h_rdata <= 32'(sh_u);
                    12'h028: h_rdata <= 32'(sh_s);
                    12'h02C: h_rdata <= 32'(sh_m);
                    default: h_rdata <= 32'd0;
                endcase
            end
        end
    end

    assign led = {err_rd || (ovf_w != '0), run};
endmodule
