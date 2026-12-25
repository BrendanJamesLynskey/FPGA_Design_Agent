// p5_async_fifo_core: register core of the asynchronous FIFO soak.
//  clk       : writer / register-bus domain (25 MHz)
//  gt_refclk : reader domain (156.25 MHz), unrelated to clk
//  rst       : active high, already synchronous to clk; the reader domain gets its own
//              asynchronous-assert / synchronous-release reset (xpm_cdc_async_rst)
//
// Readings chosen where the request is open:
//  - CLEAR and SNAPSHOT commands both pending: CLEAR goes first, then the snapshot.
//  - CTRL bit 2 (CLEAR) reads back 0 at once (self-clearing); CTRL bit 3 (INJECT) reads 1 until the reader
//    has flipped a word.
//  - The writer-side counters of a snapshot are latched when the snapshot command is launched to the reader
//    (a few clk clocks after the SNAPSHOT write when no other command is in flight); the reader-side
//    counters are latched when the command arrives; the two are bounded by one handshake.
module p5_async_fifo_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20950001,
    parameter int FIFO_DEPTH = 512,
    parameter int DATA_WIDTH = 32,
    parameter logic [30:0] PRBS_SEED = 31'h7FFFFFFF,
    parameter int SLOW_READ_DIV = 8,
    parameter int COUNTER_WIDTH = 32
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        gt_refclk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic        sfp_tx_disable,
    output logic [1:0]  led
);
    localparam int AW = $clog2(FIFO_DEPTH);
    localparam int PW = AW + 1;
    localparam int CW = COUNTER_WIDTH;

    localparam logic [1:0] C_IDLE = 2'd0, C_BUSY = 2'd1, C_REL = 2'd2;
    localparam logic [1:0] I_IDLE = 2'd0, I_WAIT = 2'd1, I_DONE = 2'd2;

    assign sfp_tx_disable = 1'b1;

    // ---------------- reader-domain reset: async assert, sync release ----------------
    // rst_q is a register copy of rst that feeds only the synchroniser's asynchronous input
    logic rst_q;
    logic rst_r;
    always_ff @(posedge clk) rst_q <= rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_gt (
        .src_arst(rst_q), .dest_clk(gt_refclk), .dest_arst(rst_r));

    // ---------------- FIFO memory and pointer crossings ----------------
    logic [PW-1:0]          wptr, rptr, wptr_s, rptr_s;
    logic                   mem_we;
    logic [AW-1:0]          mem_waddr, mem_raddr;
    logic [DATA_WIDTH-1:0]  mem_wdata, mem_rdata;

    async_fifo #(.FIFO_DEPTH(FIFO_DEPTH), .DATA_WIDTH(DATA_WIDTH)) u_fifo (
        .wclk(clk), .we(mem_we), .waddr(mem_waddr), .wdata(mem_wdata), .wptr(wptr), .rptr_s(rptr_s),
        .rclk(gt_refclk), .raddr(mem_raddr), .rdata(mem_rdata), .rptr(rptr), .wptr_s(wptr_s));

    // ---------------- clk-domain control state ----------------
    logic        run, slow;
    logic [31:0] scratch;
    logic [3:0]  hold_cnt;          // writer held for 8 clocks after reset (pointer synchronisers settle)
    logic        hold_done;
    logic [1:0]  clr_st, inj_st;
    logic        clr_pend, clr_req, inj_req, inj_again;
    logic        snap_pend, snap_out, cmd_send, cmd_rcv;
    logic        wr_ctrl, wr_snap, clr_cmd, inj_wr, launch_clr, launch_snap;
    logic        clr_done_s, inj_ack_s, err_s;
    logic        ret_req, ret_req_q, ret_edge;

    assign hold_done = hold_cnt[3];
    assign wr_ctrl   = h_we && (h_addr == 12'h010);
    assign wr_snap   = h_we && (h_addr == 12'h030);
    assign clr_cmd   = wr_ctrl && h_wdata[2] && !run;    // CLEAR only while RUN is 0
    assign inj_wr    = wr_ctrl && h_wdata[3];
    assign launch_clr  = clr_pend && (clr_st == C_IDLE) && !snap_out;
    assign launch_snap = snap_pend && !snap_out && (clr_st == C_IDLE) && !clr_pend && !cmd_send && !cmd_rcv;

    // clk -> gt_refclk levels: {SLOW_READ, CLEAR request, INJECT request}
    logic [2:0] lvl_c, lvl_g;
    logic       slow_g, clr_req_g, inj_req_g;
    assign lvl_c = {slow, clr_req, inj_req};
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(3)) u_lvl_cg (
        .src_clk(clk), .src_in(lvl_c), .dest_clk(gt_refclk), .dest_out(lvl_g));
    assign {slow_g, clr_req_g, inj_req_g} = lvl_g;

    // gt_refclk -> clk levels: {CLEAR done, INJECT ack, error seen}
    logic [2:0] lvl_gc_src, lvl_gc;
    logic       clr_done_g, inj_ack_g, err_flag_g;
    assign lvl_gc_src = {clr_done_g, inj_ack_g, err_flag_g};
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(3)) u_lvl_gc (
        .src_clk(gt_refclk), .src_in(lvl_gc_src), .dest_clk(clk), .dest_out(lvl_gc));
    assign {clr_done_s, inj_ack_s, err_s} = lvl_gc;

    // SNAPSHOT command clk -> gt_refclk (handshake), counters back gt_refclk -> clk (handshake)
    logic                 snap_go_g;
    logic                 unused_cmd_out;
    logic                 ret_send, ret_rcv;
    logic [3*CW-1:0]      snap_data, ret_out;

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(3), .WIDTH(1)) u_cmd (
        .src_clk(clk), .src_in(1'b1), .src_send(cmd_send), .src_rcv(cmd_rcv),
        .dest_clk(gt_refclk), .dest_req(snap_go_g), .dest_ack(1'b0), .dest_out(unused_cmd_out));

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(3), .WIDTH(3*CW)) u_ret (
        .src_clk(gt_refclk), .src_in(snap_data), .src_send(ret_send), .src_rcv(ret_rcv),
        .dest_clk(clk), .dest_req(ret_req), .dest_ack(1'b0), .dest_out(ret_out));

    assign ret_edge = ret_req && !ret_req_q;

    // ---------------- writer and reader ----------------
    logic [CW-1:0] w_words, w_ovf, w_stall, w_occ;
    logic          w_go;
    assign w_go = run && !clr_pend && (clr_st == C_IDLE) && hold_done;

    p5_writer #(.FIFO_DEPTH(FIFO_DEPTH), .DATA_WIDTH(DATA_WIDTH), .PRBS_SEED(PRBS_SEED), .COUNTER_WIDTH(CW)) u_writer (
        .clk(clk), .rst(rst), .go(w_go), .clr(launch_clr), .rptr_s(rptr_s), .wptr(wptr),
        .mem_we(mem_we), .mem_addr(mem_waddr), .mem_data(mem_wdata),
        .words_w(w_words), .overflows(w_ovf), .stall_w(w_stall), .occ_max(w_occ));

    p5_reader #(.FIFO_DEPTH(FIFO_DEPTH), .DATA_WIDTH(DATA_WIDTH), .PRBS_SEED(PRBS_SEED),
                .SLOW_READ_DIV(SLOW_READ_DIV), .COUNTER_WIDTH(CW)) u_reader (
        .clk(gt_refclk), .rst(rst_r), .slow(slow_g), .clr_req(clr_req_g), .inj_req(inj_req_g),
        .wptr_s(wptr_s), .rptr(rptr), .mem_addr(mem_raddr), .mem_rdata(mem_rdata),
        .clr_done(clr_done_g), .inj_ack(inj_ack_g), .err_flag(err_flag_g),
        .snap_req(snap_go_g), .snap_data(snap_data), .ret_send(ret_send), .ret_rcv(ret_rcv));

    // ---------------- BUILD word ----------------
    logic [31:0] build_word;
    logic        unused_cfgclk, unused_dvalid;
    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(build_word), .DATAVALID(unused_dvalid));

    // ---------------- registers, command sequencing ----------------
    logic [CW-1:0] s_words_w, s_ovf, s_stall, s_occ, s_words_r, s_errs, s_under;

    always_ff @(posedge clk) begin
        if (rst) begin
            run       <= 1'b0;
            slow      <= 1'b0;
            scratch   <= '0;
            hold_cnt  <= '0;
            clr_pend  <= 1'b0;
            clr_st    <= C_IDLE;
            clr_req   <= 1'b0;
            inj_st    <= I_IDLE;
            inj_req   <= 1'b0;
            inj_again <= 1'b0;
            snap_pend <= 1'b0;
            snap_out  <= 1'b0;
            cmd_send  <= 1'b0;
            ret_req_q <= 1'b0;
            s_words_w <= '0;
            s_ovf     <= '0;
            s_stall   <= '0;
            s_occ     <= '0;
            s_words_r <= '0;
            s_errs    <= '0;
            s_under   <= '0;
            led       <= 2'b00;
        end else begin
            if (!hold_done) hold_cnt <= hold_cnt + 4'd1;
            ret_req_q <= ret_req;
            led       <= {err_s || (w_ovf != '0), run};

            // register writes: a write takes effect the clock after h_we
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    12'h010: begin
                        run  <= h_wdata[0];
                        slow <= h_wdata[1];
                    end
                    default: ;
                endcase
            end

            // CLEAR: restart writer at launch, reader by a four-phase level handshake
            if (launch_clr) begin
                clr_pend <= 1'b0;
                clr_st   <= C_BUSY;
                clr_req  <= 1'b1;
            end
            case (clr_st)
                C_BUSY: if (clr_done_s && (rptr_s == '0)) begin
                    clr_req <= 1'b0;
                    clr_st  <= C_REL;
                end
                C_REL: if (!clr_done_s) clr_st <= C_IDLE;
                default: ;
            endcase
            if (clr_cmd) clr_pend <= 1'b1;

            // SNAPSHOT: writer counters latched at launch, reader counters come back by handshake
            if (launch_snap) begin
                snap_pend <= 1'b0;
                snap_out  <= 1'b1;
                cmd_send  <= 1'b1;
                s_words_w <= w_words;
                s_ovf     <= w_ovf;
                s_stall   <= w_stall;
                s_occ     <= w_occ;
            end
            if (cmd_send && cmd_rcv) cmd_send <= 1'b0;
            if (ret_edge) begin
                snap_out  <= 1'b0;
                {s_words_r, s_errs, s_under} <= ret_out;
            end
            if (wr_snap) snap_pend <= 1'b1;

            // INJECT: pending until the reader has flipped a word (four-phase level handshake)
            case (inj_st)
                I_IDLE: if (inj_wr) begin
                    inj_req <= 1'b1;
                    inj_st  <= I_WAIT;
                end
                I_WAIT: if (inj_ack_s) begin
                    inj_req <= 1'b0;
                    inj_st  <= I_DONE;
                end
                I_DONE: begin
                    if (inj_ack_s) begin
                        if (inj_wr) inj_again <= 1'b1;
                    end else if (inj_again || inj_wr) begin
                        inj_req   <= 1'b1;
                        inj_st    <= I_WAIT;
                        inj_again <= 1'b0;
                    end else begin
                        inj_st <= I_IDLE;
                    end
                end
                default: inj_st <= I_IDLE;
            endcase
        end
    end

    // ---------------- register read: h_rdata shows the register one clock after h_re and holds ----------------
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= '0;
        else if (h_re) begin
            case (h_addr)
                12'h000: h_rdata <= DESIGN_ID;
                12'h004: h_rdata <= build_word;
                12'h008: h_rdata <= scratch;
                12'h010: h_rdata <= {28'd0, (inj_st == I_WAIT) || inj_again, 1'b0, slow, run};
                12'h014: h_rdata <= 32'(s_words_w);
                12'h018: h_rdata <= 32'(s_words_r);
                12'h01C: h_rdata <= 32'(s_errs);
                12'h020: h_rdata <= 32'(s_ovf);
                12'h024: h_rdata <= 32'(s_under);
                12'h028: h_rdata <= 32'(s_stall);
                12'h02C: h_rdata <= 32'(s_occ);
                default: h_rdata <= '0;   // unmapped addresses and write-only SNAPSHOT read 0
            endcase
        end
    end
endmodule
