// p4_fir_dsp_core: register core of the 32-tap symmetric FIR. Register bus (h_* port) in clk (25 MHz);
// the filter runs in clk_dp (250 MHz) inside fir_engine. This module has registers in clk only: the two
// asynchronous FIFOs and the Gray counter crossings (XPM primitives) carry everything across.
//
// Reset model: reprogram. Registers take their initial values at configuration. rst is the startup pulse of
// the register port (not a board pin): it holds the input FIFO in reset, zeroes SCRATCH and, when it ends, a
// CLEAR is run internally so the FIFOs, filter history and counters of both clock domains start from one
// known state.
//
// Choices where the requirements allow two readings:
//  * CLEAR and RUN in the same CTRL write: CLEAR wins (as in model.py), RUN is dropped.
//  * RUN written while a CLEAR is still being carried out (the clk_dp side needs about 120 clk_dp clocks plus
//    the time to drain the stale input words): the RUN is accepted and BUSY is 1; it starts when the CLEAR is done.
//  * While a CLEAR is being carried out the counts, SAT_COUNT, SAMPLES_DONE and OUT_POP read as after the CLEAR
//    (0); IN_PUSH is accepted at once.
module p4_fir_dsp_core #(
    parameter logic [31:0] ID_VALUE = 32'h20940001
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
    localparam logic [11:0] A_ID     = 12'h000;
    localparam logic [11:0] A_BUILD  = 12'h004;
    localparam logic [11:0] A_SCR    = 12'h008;
    localparam logic [11:0] A_CTRL   = 12'h010;
    localparam logic [11:0] A_PUSH   = 12'h014;
    localparam logic [11:0] A_POP    = 12'h018;
    localparam logic [11:0] A_STATUS = 12'h01C;
    localparam logic [11:0] A_SAT    = 12'h020;
    localparam logic [11:0] A_DONE   = 12'h024;

    // ---------------------------------------------------------------- state (clk)
    logic [31:0] scratch = '0;
    logic [31:0] rdata_q = '0;
    logic [10:0] in_cnt = '0;        // input FIFO count 0..1024
    logic [10:0] out_cnt = '0;       // output FIFO count 0..1024
    logic [31:0] done_cnt = '0;      // SAMPLES_DONE
    logic [31:0] sat_cnt = '0;       // SAT_COUNT
    logic [3:0]  clr_req = '0;
    logic [1:0]  run_req = '0;
    logic        run_pend = 1'b0;
    logic [11:0] pop_tot = '0;
    logic        auto_pend = 1'b1;   // the startup CLEAR is owed until rst has ended
    logic [31:0] proc_q = '0;
    logic [31:0] sat_q = '0;

    // ---------------------------------------------------------------- crossings and FIFOs
    logic [3:0]  clr_ack_s;
    logic [1:0]  run_done_s;
    logic [31:0] proc_s;
    logic [31:0] sat_s;
    logic [3:0]  clr_req_d;
    logic [1:0]  run_req_d;
    logic [11:0] pop_d;
    logic [3:0]  clr_ack_d;
    logic [1:0]  run_done_d;
    logic [31:0] proc_d;
    logic [31:0] sat_d;

    logic [16:0] in_din;
    logic        in_wr_en;
    logic [16:0] in_dout;
    logic        in_empty;
    logic        in_wr_rst_busy;
    logic        in_rd_rst_busy;
    logic        in_rd_en;
    logic        out_wr_en;
    logic [15:0] out_din;
    logic        out_rst;
    logic [15:0] out_dout;
    logic        out_empty;
    logic        out_wr_rst_busy;
    logic        out_rd_rst_busy;
    logic        out_rd_en;
    logic [31:0] build_word;

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_g_clr_req (
        .src_clk(clk), .src_in_bin(clr_req), .dest_clk(clk_dp), .dest_out_bin(clr_req_d));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_g_run_req (
        .src_clk(clk), .src_in_bin(run_req), .dest_clk(clk_dp), .dest_out_bin(run_req_d));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(12)) u_g_pop (
        .src_clk(clk), .src_in_bin(pop_tot), .dest_clk(clk_dp), .dest_out_bin(pop_d));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_g_clr_ack (
        .src_clk(clk_dp), .src_in_bin(clr_ack_d), .dest_clk(clk), .dest_out_bin(clr_ack_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_g_run_done (
        .src_clk(clk_dp), .src_in_bin(run_done_d), .dest_clk(clk), .dest_out_bin(run_done_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_proc (
        .src_clk(clk_dp), .src_in_bin(proc_d), .dest_clk(clk), .dest_out_bin(proc_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_sat (
        .src_clk(clk_dp), .src_in_bin(sat_d), .dest_clk(clk), .dest_out_bin(sat_s));

    // Input FIFO: clk -> clk_dp, 17 bit words (bit 16 = clear marker). 2048 physical words hold the 1024 samples
    // allowed by in_cnt plus stale words and markers that the clk_dp side is still discarding.
    xpm_fifo_async #(
        .CDC_SYNC_STAGES(3), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2048),
        .READ_DATA_WIDTH(17), .READ_MODE("fwft"), .RELATED_CLOCKS(0), .USE_ADV_FEATURES("0000"),
        .WRITE_DATA_WIDTH(17)
    ) u_in_fifo (
        .rst(rst), .wr_clk(clk), .wr_en(in_wr_en), .din(in_din),
        .rd_clk(clk_dp), .rd_en(in_rd_en), .dout(in_dout), .empty(in_empty),
        .wr_rst_busy(in_wr_rst_busy), .rd_rst_busy(in_rd_rst_busy),
        .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0));

    // Output FIFO: clk_dp -> clk, 16 bit results, reset by the engine during a CLEAR.
    xpm_fifo_async #(
        .CDC_SYNC_STAGES(3), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2048),
        .READ_DATA_WIDTH(16), .READ_MODE("fwft"), .RELATED_CLOCKS(0), .USE_ADV_FEATURES("0000"),
        .WRITE_DATA_WIDTH(16)
    ) u_out_fifo (
        .rst(out_rst), .wr_clk(clk_dp), .wr_en(out_wr_en), .din(out_din),
        .rd_clk(clk), .rd_en(out_rd_en), .dout(out_dout), .empty(out_empty),
        .wr_rst_busy(out_wr_rst_busy), .rd_rst_busy(out_rd_rst_busy),
        .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0));

    fir_engine u_engine (
        .clk_dp(clk_dp),
        .in_dout(in_dout), .in_empty(in_empty), .in_rd_rst_busy(in_rd_rst_busy), .in_rd_en(in_rd_en),
        .out_wr_rst_busy(out_wr_rst_busy), .out_wr_en(out_wr_en), .out_din(out_din), .out_rst(out_rst),
        .clr_req_s(clr_req_d), .run_req_s(run_req_d), .pop_s(pop_d),
        .clr_ack(clr_ack_d), .run_done(run_done_d), .proc_total(proc_d), .sat_total(sat_d));

    USR_ACCESSE2 u_usr (.DATA(build_word));

    // ---------------------------------------------------------------- control (clk)
    logic        clearing;       // a CLEAR is being carried out
    logic        busy;
    logic        we_ok;
    logic        clear_cmd;
    logic        auto_fire;
    logic        clear_ev;
    logic        run_cmd;
    logic        push_ok;
    logic        pop_ok;
    logic [31:0] arr_proc;
    logic [31:0] arr_sat;

    assign clearing  = (clr_req != clr_ack_s) || out_rd_rst_busy;
    assign busy      = run_pend || (!clearing && (run_req != run_done_s));
    assign we_ok     = h_we && !rst && !in_wr_rst_busy;
    assign clear_cmd = we_ok && (h_addr == A_CTRL) && h_wdata[0];
    assign auto_fire = auto_pend && !rst && !in_wr_rst_busy && !clear_cmd;
    assign clear_ev  = clear_cmd || auto_fire;
    assign run_cmd   = we_ok && (h_addr == A_CTRL) && h_wdata[1] && !h_wdata[0] && !busy;
    assign push_ok   = we_ok && (h_addr == A_PUSH) && !in_cnt[10] && !auto_fire;
    assign in_wr_en  = push_ok || clear_ev;
    assign in_din    = clear_ev ? 17'h10000 : {1'b0, h_wdata[15:0]};
    assign pop_ok    = h_re && !rst && (h_addr == A_POP) && !clearing && (out_cnt != 11'd0) && !out_empty;
    assign out_rd_en = pop_ok;
    assign arr_proc  = proc_s - proc_q;
    assign arr_sat   = sat_s - sat_q;

    always_ff @(posedge clk) begin
        proc_q <= proc_s;
        sat_q  <= sat_s;

        // startup: when rst ends, run one internal CLEAR
        if (rst) auto_pend <= 1'b1;
        else if (auto_fire) auto_pend <= 1'b0;

        if (we_ok && (h_addr == A_SCR)) scratch <= h_wdata;

        // CLEAR / RUN requests towards clk_dp
        if (clear_ev) begin
            clr_req  <= clr_req + 4'd1;
            run_pend <= 1'b0;
        end else if (run_cmd) begin
            run_pend <= 1'b1;
        end else if (run_pend && !clearing) begin
            run_pend <= 1'b0;
            run_req  <= run_req + 2'd1;
        end

        if (pop_ok) pop_tot <= pop_tot + 12'd1;

        // counts: a CLEAR zeroes them at once and they stay 0 while the clk_dp side carries it out
        if (clear_ev) begin
            in_cnt   <= 11'd0;
            out_cnt  <= 11'd0;
            done_cnt <= 32'd0;
            sat_cnt  <= 32'd0;
        end else if (clearing) begin
            in_cnt   <= in_cnt + {10'd0, push_ok};
            out_cnt  <= 11'd0;
            done_cnt <= 32'd0;
            sat_cnt  <= 32'd0;
        end else begin
            in_cnt   <= in_cnt + {10'd0, push_ok} - arr_proc[10:0];
            out_cnt  <= out_cnt + arr_proc[10:0] - {10'd0, pop_ok};
            done_cnt <= done_cnt + arr_proc;
            sat_cnt  <= sat_cnt + arr_sat;
        end

        // read: the addressed register is shown the clock after h_re and held until the next h_re
        if (h_re) begin
            case (h_addr)
                A_ID:     rdata_q <= ID_VALUE;
                A_BUILD:  rdata_q <= build_word;
                A_SCR:    rdata_q <= scratch;
                A_POP:    rdata_q <= pop_ok ? {1'b1, 15'd0, out_dout} : 32'd0;
                A_STATUS: rdata_q <= {1'b0, out_cnt, 4'd0, 1'b0, in_cnt, 3'd0, busy};
                A_SAT:    rdata_q <= sat_cnt;
                A_DONE:   rdata_q <= done_cnt;
                default:  rdata_q <= 32'd0;     // CTRL, IN_PUSH and unmapped addresses read 0
            endcase
        end

        // startup pulse: SCRATCH and a pending RUN return to 0 (the rest follows from the CLEAR at its end)
        if (rst) begin
            scratch  <= '0;
            run_pend <= 1'b0;
        end
    end

    assign h_rdata        = rdata_q;
    assign led            = {(out_cnt != 11'd0), busy};
    assign sfp_tx_disable = 1'b1;
endmodule
