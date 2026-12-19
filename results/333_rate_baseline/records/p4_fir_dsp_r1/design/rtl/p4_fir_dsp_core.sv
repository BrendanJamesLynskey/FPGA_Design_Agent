// p4_fir_dsp_core: register core of the 32-tap symmetric FIR (clk = 25 MHz register bus, clk_dsp = 250 MHz datapath).
//
// Register port (clk domain): h_we/h_re pulses, h_addr (byte address, only [11:2] selects), h_wdata, h_rdata.
//   a write takes effect on the edge that samples h_we; after h_re, h_rdata shows the register on the next edge
//   and holds it until the next h_re. Unmapped addresses read 0 and ignore writes.
//
// Counters kept in the clk domain (exact, deterministic, no FIFO-flag race):
//   in_cnt  = samples in the input FIFO,  out_cnt = results published in the output FIFO.
//   A run of n = min(in_cnt, 1024 - out_cnt) samples is sent to clk_dsp; on its done message (plus a short settle
//   wait so the FIFO pointers have crossed) in_cnt -= n, out_cnt += n, SAMPLES_DONE += n, SAT_COUNT = snapshot, BUSY = 0.
//
// Readings the spec leaves open (chosen here):
//   * OUT_POP read while a run is still in progress returns the results already published (out_cnt counts a run's
//     results only when the run is done), so it returns 0 until then.
//   * IN_PUSH and RUN are ignored for 16 clk after a CLEAR or reset (the FIFOs are being reset); a push in the
//     same clock as a RUN is accepted but is not part of that run's count (the count is taken before the push).
//   * CLEAR wins over RUN written in the same CTRL word (as model.py).
module p4_fir_dsp_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20940001
) (
    input  logic        clk,
    input  logic        clk_dsp,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [9:0]  A_ID = 10'd0, A_BUILD = 10'd1, A_SCRATCH = 10'd2, A_CTRL = 10'd4, A_PUSH = 10'd5,
                            A_POP = 10'd6, A_STAT = 10'd7, A_SAT = 10'd8, A_DONE = 10'd9;
    localparam logic [10:0] DEPTH = 11'd1024;

    typedef enum logic [1:0] {C_IDLE, C_SEND, C_LOW} cst_t;

    assign sfp_tx_disable = 1'b1;

    // ---- build word (0 in simulation) ----
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.DATA(build_word));

    // ---- state ----
    logic [31:0] scratch, scratch_n;
    logic        busy, run_inflight;
    logic [10:0] run_n, in_cnt, out_cnt;
    logic [31:0] done_cnt, sat_cnt, sat_snap;
    logic [4:0]  clr_cnt;
    logic [2:0]  fin_wait;
    logic        in_rst;
    cst_t        cst;
    logic        stage_vld, stage_clr;
    logic [10:0] stage_n;
    logic [11:0] h1_data;
    logic        h1_send;

    // ---- crossings and FIFOs ----
    logic        h1_rcv, h1_req, h2_rcv, h2_send, h2_req, rst_dsp;
    logic [11:0] h1_out;
    logic [31:0] h2_in, h2_out;
    logic [15:0] in_dout, out_dout, out_din;
    logic        in_full, in_wr_rst_busy, in_empty, in_rd_rst_busy, in_rd_en;
    logic        out_full, out_wr_rst_busy, out_empty, out_rd_rst_busy, out_wr_en, out_rst, out_rd_en;

    run_ctrl u_run_ctrl (
        .clk(clk), .clk_dsp(clk_dsp), .rst(rst),
        .cmd_in(h1_data), .cmd_send(h1_send), .cmd_rcv(h1_rcv),
        .cmd_out(h1_out), .cmd_req(h1_req),
        .done_in(h2_in), .done_send(h2_send), .done_rcv(h2_rcv),
        .done_out(h2_out), .done_req(h2_req),
        .rst_dsp(rst_dsp)
    );

    dsp_seq u_seq (
        .clk(clk_dsp), .rst(rst_dsp),
        .cmd_req(h1_req), .cmd_data(h1_out),
        .in_dout(in_dout), .in_empty(in_empty), .in_rd_rst_busy(in_rd_rst_busy), .in_rd_en(in_rd_en),
        .out_full(out_full), .out_wr_rst_busy(out_wr_rst_busy), .out_wr_en(out_wr_en), .out_din(out_din),
        .out_rst(out_rst),
        .done_rcv(h2_rcv), .done_send(h2_send), .done_data(h2_in)
    );

    // ---- bus decode ----
    logic [9:0] sel;
    assign sel = h_addr[11:2];
    logic unused_addr_lo;                    // byte offset inside a word: aliases to the word
    assign unused_addr_lo = &{1'b0, h_addr[1:0]};

    logic guard, push_ok, clear_cmd, run_ok, pop_ok, fin_pulse;
    logic [10:0] room, n_run;
    assign guard     = (clr_cnt != 5'd0) || in_wr_rst_busy;
    assign push_ok   = h_we && (sel == A_PUSH) && (in_cnt != DEPTH) && !in_full && !guard;
    assign clear_cmd = h_we && (sel == A_CTRL) && h_wdata[0];
    assign room      = DEPTH - out_cnt;
    assign n_run     = (in_cnt < room) ? in_cnt : room;
    assign run_ok    = h_we && (sel == A_CTRL) && h_wdata[1] && !h_wdata[0] && !busy && !guard && (n_run != 11'd0);
    assign pop_ok    = h_re && (sel == A_POP) && (out_cnt != 11'd0) && !out_empty && !out_rd_rst_busy;
    assign fin_pulse = (fin_wait == 3'd1);

    in_fifo u_in_fifo (
        .rst(in_rst), .wr_clk(clk), .wr_en(push_ok), .din(h_wdata[15:0]), .full(in_full),
        .wr_rst_busy(in_wr_rst_busy),
        .rd_clk(clk_dsp), .rd_en(in_rd_en), .dout(in_dout), .empty(in_empty), .rd_rst_busy(in_rd_rst_busy)
    );

    out_fifo u_out_fifo (
        .rst(out_rst), .wr_clk(clk_dsp), .wr_en(out_wr_en), .din(out_din), .full(out_full),
        .wr_rst_busy(out_wr_rst_busy),
        .rd_clk(clk), .rd_en(out_rd_en), .dout(out_dout), .empty(out_empty), .rd_rst_busy(out_rd_rst_busy)
    );
    assign out_rd_en = pop_ok;

    // ---- read mux (a write in the same clock is seen by the read) ----
    assign scratch_n = (h_we && (sel == A_SCRATCH)) ? h_wdata : scratch;

    logic [31:0] rd_val;
    always_comb begin
        rd_val = 32'd0;
        case (sel)
            A_ID:      rd_val = DESIGN_ID;
            A_BUILD:   rd_val = build_word;
            A_SCRATCH: rd_val = scratch_n;
            A_POP:     rd_val = pop_ok ? {1'b1, 15'd0, out_dout} : 32'd0;
            A_STAT:    rd_val = {1'b0, out_cnt, 4'd0, 1'b0, in_cnt, 3'd0, busy};
            A_SAT:     rd_val = sat_cnt;
            A_DONE:    rd_val = done_cnt;
            default:   rd_val = 32'd0;     // includes CTRL: the stored bits read 0 (self-clearing)
        endcase
    end

    assign led = {(out_cnt != 11'd0), busy};

    always_ff @(posedge clk) begin
        in_rst <= rst | (clr_cnt > 5'd12);
        if (rst) begin
            scratch      <= 32'd0;
            h_rdata      <= 32'd0;
            busy         <= 1'b0;
            run_inflight <= 1'b0;
            run_n        <= 11'd0;
            in_cnt       <= 11'd0;
            out_cnt      <= 11'd0;
            done_cnt     <= 32'd0;
            sat_cnt      <= 32'd0;
            sat_snap     <= 32'd0;
            clr_cnt      <= 5'd16;
            fin_wait     <= 3'd0;
            cst          <= C_IDLE;
            h1_send      <= 1'b0;
            h1_data      <= 12'd0;
            stage_vld    <= 1'b0;
            stage_clr    <= 1'b0;
            stage_n      <= 11'd0;
        end else begin
            scratch <= scratch_n;
            if (h_re) h_rdata <= rd_val;

            // command sender (four-phase handshake to clk_dsp)
            case (cst)
                C_IDLE: if (stage_vld) begin
                    h1_data   <= {stage_clr, stage_n};
                    h1_send   <= 1'b1;
                    stage_vld <= 1'b0;
                    cst       <= C_SEND;
                end
                C_SEND: if (h1_rcv) begin
                    h1_send <= 1'b0;
                    cst     <= C_LOW;
                end
                default: if (!h1_rcv) cst <= C_IDLE;
            endcase

            // run done from clk_dsp: settle 4 clk, then publish
            if (h2_req && run_inflight) begin
                sat_snap     <= h2_out;
                fin_wait     <= 3'd4;
                run_inflight <= 1'b0;
            end else if (fin_wait != 3'd0) begin
                fin_wait <= fin_wait - 3'd1;
            end

            if (clr_cnt != 5'd0) clr_cnt <= clr_cnt - 5'd1;

            in_cnt  <= in_cnt + {10'd0, push_ok} - (fin_pulse ? run_n : 11'd0);
            out_cnt <= out_cnt + (fin_pulse ? run_n : 11'd0) - {10'd0, pop_ok};
            if (fin_pulse) begin
                busy     <= 1'b0;
                done_cnt <= done_cnt + {21'd0, run_n};
                sat_cnt  <= sat_snap;
            end

            if (run_ok) begin
                busy         <= 1'b1;
                run_n        <= n_run;
                run_inflight <= 1'b1;
                stage_vld    <= 1'b1;
                stage_clr    <= 1'b0;
                stage_n      <= n_run;
            end

            if (clear_cmd) begin                  // CLEAR wins over everything above
                busy         <= 1'b0;
                run_inflight <= 1'b0;
                fin_wait     <= 3'd0;
                in_cnt       <= 11'd0;
                out_cnt      <= 11'd0;
                done_cnt     <= 32'd0;
                sat_cnt      <= 32'd0;
                clr_cnt      <= 5'd16;
                stage_vld    <= 1'b1;
                stage_clr    <= 1'b1;
                stage_n      <= 11'd0;
            end
        end
    end
endmodule
