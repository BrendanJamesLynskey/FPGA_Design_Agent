// Register core of the 32-tap symmetric FIR: register map, input/output FIFOs, command and counter crossings.
// clk (25 MHz): register bus domain. clk_dsp (250 MHz): FIR datapath domain (p4_fir_dsp_ctl).
//
// Reading chosen where the request allows two: a sample pushed while a run is going is processed in that
// run if it reaches the datapath before the input FIFO has drained, else it stays for the next run; both
// outcomes keep the sample and the counts consistent.
// CLEAR takes effect on everything the host can read in the clock after the write (counts, STATUS, SAT_COUNT,
// SAMPLES_DONE, OUT_POP); the FIFO contents behind it are discarded by the clk_dsp side, and a RUN written
// after the CLEAR is held back (BUSY shows it) until that has finished.
module p4_fir_dsp_core (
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
    localparam logic [31:0] DESIGN_ID = 32'h2094_0001;
    localparam logic [11:0] A_ID      = 12'h000;
    localparam logic [11:0] A_BUILD   = 12'h004;
    localparam logic [11:0] A_SCRATCH = 12'h008;
    localparam logic [11:0] A_CTRL    = 12'h010;
    localparam logic [11:0] A_PUSH    = 12'h014;
    localparam logic [11:0] A_POP     = 12'h018;
    localparam logic [11:0] A_STATUS  = 12'h01C;
    localparam logic [11:0] A_SAT     = 12'h020;
    localparam logic [11:0] A_DONE    = 12'h024;
    localparam logic [11:0] DEPTH     = 12'd1024;
    localparam logic [5:0]  QEND      = 6'd48;

    assign sfp_tx_disable = 1'b1;

    // ------------------------------------------------------------------ build stamp
    logic [31:0] build;
    logic        unused_cfgclk;
    logic        unused_datavalid;
    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(build), .DATAVALID(unused_datavalid));

    // ------------------------------------------------------------------ reset into clk_dsp
    logic rst_d;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_d (
        .dest_arst(rst_d), .dest_clk(clk_dsp), .src_arst(rst));

    // ------------------------------------------------------------------ register-side state
    logic [11:0] in_count;      // samples in the input FIFO as the host sees them
    logic [11:0] out_cnt;       // results in the output FIFO as the host sees them
    logic [31:0] sat_count;
    logic [31:0] samples_done;
    logic [31:0] scratch;
    logic [10:0] wr_tot;        // accepted pushes, modulo 2048
    logic [10:0] clr_snap;
    logic        pend_clear;
    logic        pend_run;
    logic        sent_clear;
    logic        clr_win;
    logic [2:0]  win_tmr;
    logic [5:0]  qcnt;
    logic [3:0]  run_sent;

    typedef enum logic [1:0] {H_IDLE, H_WAIT, H_REL} hs_t;
    typedef enum logic [1:0] {FL_IDLE, FL_WAIT, FL_SETTLE} fl_t;
    hs_t         hs;
    fl_t         fl;
    logic [3:0]  fl_cnt;

    // FIFO signals
    logic [15:0] in_din;
    logic [15:0] in_dout;
    logic        in_wr_en;
    logic        in_rd_en;
    logic        in_empty;
    logic        in_wr_busy;
    logic        unused_in_full;
    logic        unused_in_ae;
    logic        unused_in_af;
    logic        unused_in_dv;
    logic        unused_in_db;
    logic        unused_in_ov;
    logic        unused_in_pe;
    logic        unused_in_pf;
    logic [11:0] unused_in_rdc;
    logic        unused_in_rb;
    logic        unused_in_sb;
    logic        unused_in_uf;
    logic        unused_in_wa;
    logic [11:0] unused_in_wdc;

    logic [15:0] out_din;
    logic [15:0] out_dout;
    logic        out_wr_en;
    logic        out_rd_en;
    logic        out_empty;
    logic        out_rd_busy;
    logic        out_wr_busy;
    logic        out_fifo_rst;
    logic [11:0] out_wr_count;
    logic        unused_out_full;
    logic        unused_out_ae;
    logic        unused_out_af;
    logic        unused_out_dv;
    logic        unused_out_db;
    logic        unused_out_ov;
    logic        unused_out_pe;
    logic        unused_out_pf;
    logic [11:0] unused_out_rdc;
    logic        unused_out_sb;
    logic        unused_out_uf;
    logic        unused_out_wa;

    // handshake and counters
    logic        hs_send;
    logic        hs_rcv;
    logic        hs_req;
    logic        hs_ack;
    logic [12:0] hs_in;
    logic [12:0] hs_out;
    logic [4:0]  pop_cnt_d;
    logic [4:0]  sat_cnt_d;
    logic [4:0]  out_cnt_d;
    logic [3:0]  dn_cnt_d;
    logic [4:0]  pop_s;
    logic [4:0]  sat_s;
    logic [4:0]  out_s;
    logic [3:0]  dn_s;

    // ------------------------------------------------------------------ input FIFO (clk -> clk_dsp)
    xpm_fifo_async #(
        .CDC_SYNC_STAGES(2), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2048),
        .READ_DATA_WIDTH(16), .READ_MODE("fwft"), .USE_ADV_FEATURES("0000"), .WRITE_DATA_WIDTH(16),
        .WR_DATA_COUNT_WIDTH(12), .RD_DATA_COUNT_WIDTH(12), .RELATED_CLOCKS(0), .SIM_ASSERT_CHK(0)
    ) u_in_fifo (
        .almost_empty(unused_in_ae), .almost_full(unused_in_af), .data_valid(unused_in_dv),
        .dbiterr(unused_in_db), .dout(in_dout), .empty(in_empty), .full(unused_in_full),
        .overflow(unused_in_ov), .prog_empty(unused_in_pe), .prog_full(unused_in_pf),
        .rd_data_count(unused_in_rdc), .rd_rst_busy(unused_in_rb), .sbiterr(unused_in_sb),
        .underflow(unused_in_uf), .wr_ack(unused_in_wa), .wr_data_count(unused_in_wdc),
        .wr_rst_busy(in_wr_busy), .din(in_din), .injectdbiterr(1'b0), .injectsbiterr(1'b0),
        .rd_clk(clk_dsp), .rd_en(in_rd_en), .rst(rst), .sleep(1'b0), .wr_clk(clk), .wr_en(in_wr_en));

    // ------------------------------------------------------------------ output FIFO (clk_dsp -> clk)
    // reset by rst_d (through out_fifo_rst) and by every CLEAR, in the write (clk_dsp) domain
    xpm_fifo_async #(
        .CDC_SYNC_STAGES(2), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2048),
        .READ_DATA_WIDTH(16), .READ_MODE("fwft"), .USE_ADV_FEATURES("0004"), .WRITE_DATA_WIDTH(16),
        .WR_DATA_COUNT_WIDTH(12), .RD_DATA_COUNT_WIDTH(12), .RELATED_CLOCKS(0), .SIM_ASSERT_CHK(0)
    ) u_out_fifo (
        .almost_empty(unused_out_ae), .almost_full(unused_out_af), .data_valid(unused_out_dv),
        .dbiterr(unused_out_db), .dout(out_dout), .empty(out_empty), .full(unused_out_full),
        .overflow(unused_out_ov), .prog_empty(unused_out_pe), .prog_full(unused_out_pf),
        .rd_data_count(unused_out_rdc), .rd_rst_busy(out_rd_busy), .sbiterr(unused_out_sb),
        .underflow(unused_out_uf), .wr_ack(unused_out_wa), .wr_data_count(out_wr_count),
        .wr_rst_busy(out_wr_busy), .din(out_din), .injectdbiterr(1'b0), .injectsbiterr(1'b0),
        .rd_clk(clk), .rd_en(out_rd_en), .rst(out_fifo_rst), .sleep(1'b0), .wr_clk(clk_dsp), .wr_en(out_wr_en));

    // ------------------------------------------------------------------ command crossing (clk -> clk_dsp)
    xpm_cdc_handshake #(
        .DEST_EXT_HSK(1), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_SYNC_FF(4), .WIDTH(13)
    ) u_cmd (
        .dest_ack(hs_ack), .dest_out(hs_out), .dest_req(hs_req), .src_rcv(hs_rcv),
        .dest_clk(clk_dsp), .src_clk(clk), .src_in(hs_in), .src_send(hs_send));

    // ------------------------------------------------------------------ datapath control (clk_dsp)
    p4_fir_dsp_ctl u_ctl (
        .clk(clk_dsp), .rst(rst_d),
        .dest_req(hs_req), .dest_out(hs_out), .dest_ack(hs_ack),
        .in_empty(in_empty), .in_dout(in_dout), .in_rd_en(in_rd_en),
        .out_wr_count(out_wr_count), .out_wr_busy(out_wr_busy), .out_fifo_rst(out_fifo_rst),
        .out_wr_en(out_wr_en), .out_din(out_din),
        .cnt_pop(pop_cnt_d), .cnt_sat(sat_cnt_d), .cnt_out(out_cnt_d), .cnt_dn(dn_cnt_d));

    // ------------------------------------------------------------------ counter crossings (clk_dsp -> clk)
    xpm_cdc_gray #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(5)) u_g_pop (
        .dest_out_bin(pop_s), .dest_clk(clk), .src_clk(clk_dsp), .src_in_bin(pop_cnt_d));
    xpm_cdc_gray #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(5)) u_g_sat (
        .dest_out_bin(sat_s), .dest_clk(clk), .src_clk(clk_dsp), .src_in_bin(sat_cnt_d));
    xpm_cdc_gray #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(5)) u_g_out (
        .dest_out_bin(out_s), .dest_clk(clk), .src_clk(clk_dsp), .src_in_bin(out_cnt_d));
    xpm_cdc_gray #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(4)) u_g_dn (
        .dest_out_bin(dn_s), .dest_clk(clk), .src_clk(clk_dsp), .src_in_bin(dn_cnt_d));

    // deltas of the crossed counters. Results and run-end are delayed two more clocks so they never
    // show on the register side before the output FIFO itself has the data.
    logic [4:0] pop_p = 5'd0;
    logic [4:0] sat_p = 5'd0;
    logic [4:0] out_1 = 5'd0;
    logic [4:0] out_2 = 5'd0;
    logic [4:0] out_p = 5'd0;
    logic [3:0] dn_1  = 4'd0;
    logic [3:0] dn_2  = 4'd0;
    always_ff @(posedge clk) begin
        pop_p <= pop_s;
        sat_p <= sat_s;
        out_1 <= out_s;
        out_2 <= out_1;
        out_p <= out_2;
        dn_1  <= dn_s;
        dn_2  <= dn_1;
    end

    logic [4:0]  pop_d;
    logic [4:0]  sat_d;
    logic [4:0]  out_d;
    assign pop_d = pop_s - pop_p;
    assign sat_d = sat_s - sat_p;
    assign out_d = out_2 - out_p;

    // ------------------------------------------------------------------ bus decode
    logic quiet;
    logic ign;
    logic busy;
    logic flush_busy;
    logic ctrl_wr;
    logic clr_req;
    logic run_ok;
    logic push_ok;
    logic out_can;
    logic host_pop;
    logic clear_done;
    logic [11:0] pop_eff;
    logic [11:0] out_eff;
    logic [31:0] sat_eff;
    logic [31:0] pop_eff32;

    assign quiet      = (qcnt != QEND);
    assign ign        = quiet || clr_win;
    assign busy       = pend_run || (run_sent != dn_2);
    assign flush_busy = pend_clear || ((hs != H_IDLE) && sent_clear) || (fl != FL_IDLE);
    assign ctrl_wr    = h_we && (h_addr == A_CTRL);
    assign clr_req    = ctrl_wr && h_wdata[0];
    assign run_ok     = ctrl_wr && h_wdata[1] && !h_wdata[0] && !busy && (in_count != 12'd0);
    assign push_ok    = h_we && (h_addr == A_PUSH) && (in_count < DEPTH) && !in_wr_busy;
    assign in_wr_en   = push_ok;
    assign in_din     = h_wdata[15:0];
    assign out_can    = (out_cnt != 12'd0) && !out_empty && !out_rd_busy && (fl == FL_IDLE);
    assign host_pop   = h_re && (h_addr == A_POP) && out_can;
    assign out_rd_en  = host_pop;
    assign clear_done = (hs == H_WAIT) && hs_rcv && sent_clear;
    assign pop_eff    = ign ? 12'd0 : {7'd0, pop_d};
    assign out_eff    = ign ? 12'd0 : {7'd0, out_d};
    assign pop_eff32  = ign ? 32'd0 : {27'd0, pop_d};
    assign sat_eff    = ign ? 32'd0 : {27'd0, sat_d};

    // ------------------------------------------------------------------ counts the host sees
    always_ff @(posedge clk) begin
        if (rst) begin
            in_count     <= 12'd0;
            out_cnt      <= 12'd0;
            sat_count    <= 32'd0;
            samples_done <= 32'd0;
            wr_tot       <= 11'd0;
        end else begin
            in_count     <= in_count + {11'd0, push_ok} - pop_eff;
            out_cnt      <= out_cnt + out_eff - {11'd0, host_pop};
            sat_count    <= sat_count + sat_eff;
            samples_done <= samples_done + pop_eff32;
            if (push_ok) wr_tot <= wr_tot + 11'd1;
            if (clr_req) begin
                in_count     <= 12'd0;
                out_cnt      <= 12'd0;
                sat_count    <= 32'd0;
                samples_done <= 32'd0;
            end
        end
    end

    // ------------------------------------------------------------------ command sequencer
    always_ff @(posedge clk) begin
        if (rst) begin
            hs         <= H_IDLE;
            fl         <= FL_IDLE;
            fl_cnt     <= 4'd0;
            pend_clear <= 1'b0;
            pend_run   <= 1'b0;
            sent_clear <= 1'b0;
            hs_send    <= 1'b0;
            hs_in      <= 13'd0;
            clr_win    <= 1'b0;
            win_tmr    <= 3'd0;
            qcnt       <= 6'd0;
            run_sent   <= dn_2;
            clr_snap   <= 11'd0;
        end else begin
            if (quiet) begin
                qcnt     <= qcnt + 6'd1;
                run_sent <= dn_2;
            end

            case (hs)
                H_IDLE: begin
                    if (!quiet) begin
                        if (pend_clear) begin
                            hs_in      <= {1'b1, 1'b0, clr_snap};
                            hs_send    <= 1'b1;
                            hs         <= H_WAIT;
                            sent_clear <= 1'b1;
                            pend_clear <= 1'b0;
                        end else if (pend_run && !flush_busy) begin
                            hs_in      <= {1'b0, 1'b1, 11'd0};
                            hs_send    <= 1'b1;
                            hs         <= H_WAIT;
                            sent_clear <= 1'b0;
                            pend_run   <= 1'b0;
                            run_sent   <= run_sent + 4'd1;
                        end
                    end
                end
                H_WAIT: begin
                    if (hs_rcv) begin
                        hs_send <= 1'b0;
                        hs      <= H_REL;
                    end
                end
                H_REL: begin
                    if (!hs_rcv) begin
                        hs         <= H_IDLE;
                        sent_clear <= 1'b0;
                    end
                end
                default: hs <= H_IDLE;
            endcase

            // after a CLEAR has completed in clk_dsp the output FIFO is reset: let its read side settle
            case (fl)
                FL_WAIT: begin
                    if (fl_cnt == 4'd0) fl <= FL_SETTLE;
                    else                fl_cnt <= fl_cnt - 4'd1;
                end
                FL_SETTLE: begin
                    if (!out_rd_busy) fl <= FL_IDLE;
                end
                default: ;
            endcase
            if (clear_done) begin
                fl     <= FL_WAIT;
                fl_cnt <= 4'd8;
            end

            // register-side ignore window for counter deltas after a CLEAR
            if (clear_done && !pend_clear) begin
                win_tmr <= 3'd4;
            end else if (win_tmr != 3'd0) begin
                win_tmr <= win_tmr - 3'd1;
                if (win_tmr == 3'd1) clr_win <= 1'b0;
            end

            if (clr_req) begin
                pend_clear <= 1'b1;
                clr_snap   <= wr_tot;
                pend_run   <= 1'b0;     // CLEAR wins over RUN
                clr_win    <= 1'b1;
                win_tmr    <= 3'd0;
            end else if (run_ok) begin
                pend_run <= 1'b1;
            end
        end
    end

    // ------------------------------------------------------------------ registers and read data
    logic [31:0] rd_val;
    always_comb begin
        case (h_addr)
            A_ID:      rd_val = DESIGN_ID;
            A_BUILD:   rd_val = build;
            A_SCRATCH: rd_val = scratch;
            A_POP:     rd_val = out_can ? {1'b1, 15'd0, out_dout} : 32'd0;
            A_STATUS:  rd_val = {out_cnt, 4'd0, in_count, 3'd0, busy};
            A_SAT:     rd_val = sat_count;
            A_DONE:    rd_val = samples_done;
            default:   rd_val = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch <= 32'd0;
            h_rdata <= 32'd0;
        end else begin
            if (h_we && (h_addr == A_SCRATCH)) scratch <= h_wdata;
            if (h_re) h_rdata <= rd_val;
        end
    end

    assign led[0] = busy;
    assign led[1] = (out_cnt != 12'd0);
endmodule
