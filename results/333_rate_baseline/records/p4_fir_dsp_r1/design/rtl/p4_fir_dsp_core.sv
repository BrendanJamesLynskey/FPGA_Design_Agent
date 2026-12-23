// p4_fir_dsp_core: register core of the 32-tap FIR. clk: register bus (25 MHz); dp_clk: datapath (250 MHz).
//
// Crossings (no pulse synchronisers): in_fifo and out_fifo are xpm_fifo_async; the CLEAR epoch, the RUN sequence
// and size, and the datapath's done / saturation counts and epoch acknowledge cross as xpm_cdc_gray buses.
//
// CLEAR: the epoch (2 bit) is bumped. Every IN_PUSH entry carries the epoch as a tag, so entries that are in the input
// FIFO at CLEAR are discarded by the datapath (stale tag). The datapath flushes history, pipeline and run, then
// acknowledges the epoch. The output FIFO is emptied by popping (scrub) until it stays empty; counters of the
// datapath are free running and the clk side keeps their value at CLEAR as a base. While this window runs
// (cl_state != IDLE) the datapath counts read 0 and OUT_POP reads 0; IN_PUSH is accepted; a RUN waits (BUSY=1).
// The start of rst (first clock of a reset) is a CLEAR too, so a reset restores the whole design.
//
// Two readings chosen (spec is silent):
//  - RUN and CLEAR in the same CTRL write: CLEAR wins (as model.py).
//  - Read and write of one cycle: a read returns the register value before that cycle's write (as model.py).
module p4_fir_dsp_core #(
    parameter int          FIFO_DEPTH = 1024,
    parameter logic [31:0] DESIGN_ID  = 32'd546570241
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        dp_clk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [1:0] CL_IDLE = 2'd0, CL_ACK = 2'd1, CL_MARG = 2'd2, CL_SCRUB = 2'd3;

    // ---------------- registers (clk) ----------------
    logic [31:0] scratch    = 32'd0;
    logic        rst_q      = 1'b0;
    logic [1:0]  epoch      = 2'd0;
    logic [31:0] pushed     = 32'd0;   // accepted pushes since CLEAR
    logic [31:0] popped     = 32'd0;   // valid pops since CLEAR
    logic [31:0] base_done  = 32'd0;
    logic [31:0] base_sat   = 32'd0;
    logic [1:0]  cl_state   = CL_IDLE;
    logic [3:0]  cl_cnt     = 4'd0;
    logic        run_pend   = 1'b0;
    logic        run_go     = 1'b0;
    logic        run_busy   = 1'b0;
    logic [3:0]  settle     = 4'd0;
    logic [10:0] run_n      = 11'd0;
    logic [1:0]  run_seq    = 2'd0;
    logic [31:0] run_target = 32'd0;

    // ---------------- build stamp ----------------
    logic [31:0] usr_data;
    (* ASYNC_REG = "TRUE" *) logic [31:0] usr_s1 = 32'd0;
    (* ASYNC_REG = "TRUE" *) logic [31:0] usr_q  = 32'd0;
    USR_ACCESSE2 u_usr (.DATA(usr_data));
    always_ff @(posedge clk) begin
        usr_s1 <= usr_data;
        usr_q  <= usr_s1;
    end

    // ---------------- crossings ----------------
    logic [1:0]  ep_dp, seq_dp, ack_dp, ack_seen;
    logic [10:0] run_n_dp;
    logic [31:0] done_dp, sat_dp, done_seen, sat_seen;
    logic        dp_rst;

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_x_ep (
        .src_clk(clk), .src_in_bin(epoch), .dest_clk(dp_clk), .dest_out_bin(ep_dp));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_x_seq (
        .src_clk(clk), .src_in_bin(run_seq), .dest_clk(dp_clk), .dest_out_bin(seq_dp));
    // run_n is written one clk before run_seq changes and held until the run is done: read only after seq_dp changed.
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(11)) u_x_run_n (
        .src_clk(clk), .src_in_bin(run_n), .dest_clk(dp_clk), .dest_out_bin(run_n_dp));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_x_ack (
        .src_clk(dp_clk), .src_in_bin(ack_dp), .dest_clk(clk), .dest_out_bin(ack_seen));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_x_done (
        .src_clk(dp_clk), .src_in_bin(done_dp), .dest_clk(clk), .dest_out_bin(done_seen));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_x_sat (
        .src_clk(dp_clk), .src_in_bin(sat_dp), .dest_clk(clk), .dest_out_bin(sat_seen));

    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_dp_rst (
        .src_arst(rst), .dest_clk(dp_clk), .dest_arst(dp_rst));

    // ---------------- FIFOs ----------------
    // 2048 deep, 1024 usable: the logic below never holds more than FIFO_DEPTH valid entries.
    logic        in_full, in_empty, in_rd_en, in_wr_en;
    logic [17:0] in_din, in_dout;
    logic        out_full, out_empty, out_rd_en, out_wr_en, out_wr_ok;
    logic [15:0] out_din, out_dout;

    xpm_fifo_async #(
        .CDC_SYNC_STAGES(3), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2048),
        .READ_DATA_WIDTH(18), .READ_MODE("fwft"), .USE_ADV_FEATURES("0000"), .WRITE_DATA_WIDTH(18), .RELATED_CLOCKS(0)
    ) u_in_fifo (
        .sleep(1'b0), .rst(rst), .wr_clk(clk), .wr_en(in_wr_en), .din(in_din), .full(in_full),
        .rd_clk(dp_clk), .rd_en(in_rd_en), .dout(in_dout), .empty(in_empty),
        .injectsbiterr(1'b0), .injectdbiterr(1'b0));

    // out_full is the write-side flag (dp_clk domain): it only gates the dp_clk write enable here and is never
    // read in the clk domain (that would be an unsynchronised crossing).
    assign out_wr_ok = out_wr_en && !out_full;

    xpm_fifo_async #(
        .CDC_SYNC_STAGES(3), .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(2048),
        .READ_DATA_WIDTH(16), .READ_MODE("fwft"), .USE_ADV_FEATURES("0000"), .WRITE_DATA_WIDTH(16), .RELATED_CLOCKS(0)
    ) u_out_fifo (
        .sleep(1'b0), .rst(dp_rst), .wr_clk(dp_clk), .wr_en(out_wr_ok), .din(out_din), .full(out_full),
        .rd_clk(clk), .rd_en(out_rd_en), .dout(out_dout), .empty(out_empty),
        .injectsbiterr(1'b0), .injectdbiterr(1'b0));

    // ---------------- datapath ----------------
    p4_fir_dp u_dp (
        .clk(dp_clk), .ep_in(ep_dp), .seq_in(seq_dp), .run_n_in(run_n_dp),
        .in_empty(in_empty), .in_dout(in_dout), .in_rd_en(in_rd_en),
        .out_wr_en(out_wr_en), .out_din(out_din),
        .ack_ep(ack_dp), .done_cnt(done_dp), .sat_cnt(sat_dp));

    // ---------------- derived values ----------------
    logic        clearing, out_idle;
    logic [31:0] done_eff, sat_eff, in_cnt32, out_cnt32, room32, n32;
    logic        busy;

    assign clearing  = (cl_state != CL_IDLE);
    // Empty is a read-side flag (clk domain). It is also high while the FIFO is in reset; that is harmless:
    // the scrub starts after the epoch acknowledge from dp_clk plus 9 clk, and nothing is written during reset.
    assign out_idle  = out_empty;
    assign done_eff  = clearing ? 32'd0 : (done_seen - base_done);
    assign sat_eff   = clearing ? 32'd0 : (sat_seen - base_sat);
    assign in_cnt32  = pushed - done_eff;
    assign out_cnt32 = done_eff - popped;
    assign room32    = 32'(FIFO_DEPTH) - out_cnt32;
    assign n32       = (in_cnt32 < room32) ? in_cnt32 : room32;
    assign busy      = run_busy || run_pend;

    assign led            = {(sat_eff != 32'd0), busy};
    assign sfp_tx_disable = 1'b1;

    // ---------------- bus decode ----------------
    logic wr_scr, wr_ctrl, wr_push, do_clear, do_run, rd_pop, push_ok, pop_ok, scrub_pop, rst_rise;

    assign rst_rise  = rst && !rst_q;
    assign wr_scr    = h_we && (h_addr == 12'h008);
    assign wr_ctrl   = h_we && (h_addr == 12'h010);
    assign wr_push   = h_we && (h_addr == 12'h014);
    assign do_clear  = (wr_ctrl && h_wdata[0]) || rst_rise;
    assign do_run    = wr_ctrl && h_wdata[1] && !h_wdata[0];
    assign rd_pop    = h_re && (h_addr == 12'h018);
    assign push_ok   = wr_push && !in_full && (in_cnt32 < 32'(FIFO_DEPTH));
    assign pop_ok    = rd_pop && !out_empty && !clearing;
    assign scrub_pop = (cl_state == CL_SCRUB) && !out_empty;

    assign in_wr_en  = push_ok;
    assign in_din    = {epoch, h_wdata[15:0]};
    assign out_rd_en = pop_ok || scrub_pop;

    // ---------------- control ----------------
    always_ff @(posedge clk) begin
        rst_q <= rst;
        if (rst)         scratch <= 32'd0;
        else if (wr_scr) scratch <= h_wdata;
        if (push_ok) pushed <= pushed + 32'd1;
        if (pop_ok)  popped <= popped + 32'd1;

        // clear window
        case (cl_state)
            CL_ACK: if (ack_seen == epoch) begin
                cl_state <= CL_MARG;
                cl_cnt   <= 4'd0;
            end
            CL_MARG: begin
                cl_cnt <= cl_cnt + 4'd1;
                if (cl_cnt == 4'd8) begin
                    base_done <= done_seen;
                    base_sat  <= sat_seen;
                    cl_state  <= CL_SCRUB;
                    cl_cnt    <= 4'd0;
                end
            end
            CL_SCRUB: begin
                if (out_idle) begin
                    cl_cnt <= cl_cnt + 4'd1;
                    if (cl_cnt == 4'd8) cl_state <= CL_IDLE;
                end else cl_cnt <= 4'd0;
            end
            default: cl_state <= CL_IDLE;
        endcase

        // run control
        if (run_go) begin
            run_seq <= run_seq + 2'd1;
            run_go  <= 1'b0;
        end
        if (do_run && !busy) run_pend <= 1'b1;
        if (run_pend && !clearing && !run_go) begin
            run_pend <= 1'b0;
            if (n32 != 32'd0) begin
                run_n      <= n32[10:0];
                run_target <= done_eff + n32;
                run_go     <= 1'b1;
                run_busy   <= 1'b1;
                settle     <= 4'd0;
            end
        end
        // BUSY drops a few clk after the last result is counted, so the output FIFO shows it by then.
        if (run_busy && !run_go && !run_pend && (done_eff == run_target)) begin
            settle <= settle + 4'd1;
            if (settle == 4'd8) run_busy <= 1'b0;
        end

        if (do_clear) begin
            epoch    <= epoch + 2'd1;
            pushed   <= 32'd0;
            popped   <= 32'd0;
            cl_state <= CL_ACK;
            cl_cnt   <= 4'd0;
            run_pend <= 1'b0;
            run_go   <= 1'b0;
            run_busy <= 1'b0;
            settle   <= 4'd0;
        end
    end

    // ---------------- register read ----------------
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= 32'd0;
        else if (h_re) begin
            case (h_addr)
                12'h000: h_rdata <= DESIGN_ID;
                12'h004: h_rdata <= usr_q;
                12'h008: h_rdata <= scratch;
                12'h018: h_rdata <= pop_ok ? {1'b1, 15'd0, out_dout} : 32'd0;
                12'h01c: h_rdata <= {out_cnt32[11:0], 4'd0, in_cnt32[11:0], 3'd0, busy};
                12'h020: h_rdata <= sat_eff;
                12'h024: h_rdata <= done_eff;
                default: h_rdata <= 32'd0;   // CTRL, IN_PUSH (write only) and unmapped addresses
            endcase
        end
    end
endmodule
