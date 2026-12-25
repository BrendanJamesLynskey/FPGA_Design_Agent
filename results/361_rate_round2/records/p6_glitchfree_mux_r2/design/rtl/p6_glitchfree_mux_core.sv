// p6_glitchfree_mux_core: register map, SEL/switch controller, frequency gate, clock mux and the
// muxed-domain checker. Reset model "reprogram": no reset input, every register has an initial value.
//
// Clock plan: clk = clock A (25 MHz C3), clk_b = GT reference clock through IBUFDS_GTE4 + BUFG_GT,
// clk_mux = BUFGCTRL output (A or B). All crossings are XPM primitives.
module p6_glitchfree_mux_core #(
    parameter int B_DIV = 1,
    parameter int GATE_LEN_DEFAULT = 25000000,
    parameter int GATE_LEN_MIN = 1000,
    parameter int DESIGN_ID = 546701313
) (
    input  logic        clk,
    input  logic        mgtrefclk0_p,
    input  logic        mgtrefclk0_n,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic        sfp_tx_disable,
    output logic [1:0]  led
);
    // ---- register addresses (byte) ----
    localparam logic [11:0] A_ID          = 12'h000;
    localparam logic [11:0] A_BUILD       = 12'h004;
    localparam logic [11:0] A_SCRATCH     = 12'h008;
    localparam logic [11:0] A_SEL         = 12'h010;
    localparam logic [11:0] A_STATUS      = 12'h014;
    localparam logic [11:0] A_B_DIV       = 12'h018;
    localparam logic [11:0] A_GATE_LEN    = 12'h01C;
    localparam logic [11:0] A_FREQ_CTRL   = 12'h020;
    localparam logic [11:0] A_FREQ_STATUS = 12'h024;
    localparam logic [11:0] A_FREQ_COUNT  = 12'h028;
    localparam logic [11:0] A_MUX_ERRS    = 12'h02C;
    localparam logic [11:0] A_MUX_COUNT   = 12'h030;
    localparam logic [11:0] A_SWITCH_CNT  = 12'h034;
    localparam logic [11:0] A_SNAPSHOT    = 12'h038;

    // Clocks of the gate: the count arrives in clk after gate_en falls; the value is taken TAIL_LAST+1
    // clocks after the gate ends (gate_en sync 3 + gray source reg 1 + gray sync 2 + 1 margin).
    localparam logic [3:0] TAIL_LAST = 4'd7;
    // Mux-domain clocks the selection must be stable before ACTIVE_SEL follows it.
    localparam logic [3:0] ACT_DELAY = 4'd7;

    assign sfp_tx_disable = 1'b1;

    // ---- clock B and the multiplexer ----
    logic unused_gt_o, gt_odiv2, clk_b, clk_mux;
    logic sel_drive = 1'b0;
    logic sel_drive_n;
    logic sel_b;               // sel_drive taken into the clock B domain (drives S1, same domain as I1)
    logic [2:0] bufg_div;
    logic tie_hi, tie_lo;
    assign sel_drive_n = ~sel_drive;
    assign bufg_div = 3'(B_DIV - 1);
    assign tie_hi = 1'b1;
    assign tie_lo = 1'b0;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_ibufds (.I(mgtrefclk0_p), .IB(mgtrefclk0_n), .CEB(1'b0), .O(unused_gt_o), .ODIV2(gt_odiv2));
    BUFG_GT u_bufg_gt (.CE(1'b1), .CEMASK(3'b000), .CLR(1'b0), .CLRMASK(3'b000), .DIV(bufg_div), .I(gt_odiv2), .O(clk_b));
    // Select for clock B crosses into the clock B domain by a synchroniser, so S1 is a same-clock path.
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_selb_x (.src_clk(clk), .src_in(sel_drive), .dest_clk(clk_b), .dest_out(sel_b));
    // Glitch-free mux: S0 = A selected (clk domain), S1 = B selected (clk_b domain); the primitive does the hand-over itself.
    BUFGCTRL u_mux (.O(clk_mux), .CE0(tie_hi), .CE1(tie_hi), .I0(clk), .I1(clk_b), .IGNORE0(tie_lo), .IGNORE1(tie_lo), .S0(sel_drive_n), .S1(sel_b));

    logic [31:0] build_word;
    logic        unused_cfgclk;
    USR_ACCESSE2 u_usr (.DATA(build_word), .CFGCLK(unused_cfgclk));

    // ---- clk (clock A) domain state ----
    logic [31:0] scratch = '0;
    logic        sel_req = 1'b0;               // last SEL value written
    logic [31:0] gate_len = 32'(GATE_LEN_DEFAULT);
    logic        busy = 1'b0;
    logic        done = 1'b0;
    logic        gate_en = 1'b0;
    logic        tail_run = 1'b0;
    logic [31:0] gate_cnt = '0;
    logic [3:0]  tail_cnt = '0;
    logic [31:0] freq_count = '0;
    logic [31:0] mux_count = '0;
    logic [31:0] switch_count = '0;
    logic        switching = 1'b0;
    logic        tgt = 1'b0;
    logic        rd_v = 1'b0;
    logic [11:0] addr_q = '0;
    logic [31:0] rdata_n;

    logic        act_s;        // ACTIVE_SEL in clk
    logic [31:0] edge_c3;      // gate edge count in clk
    logic [31:0] errs_c3;      // MUX_ERRS in clk
    logic [31:0] cnt_c3;       // muxed counter in clk

    always_comb begin
        rdata_n = 32'd0;
        case (addr_q)
            A_ID:          rdata_n = 32'(DESIGN_ID);
            A_BUILD:       rdata_n = build_word;
            A_SCRATCH:     rdata_n = scratch;
            A_SEL:         rdata_n = {31'd0, sel_req};
            A_STATUS:      rdata_n = {30'd0, act_s, switching};
            A_B_DIV:       rdata_n = 32'(B_DIV);
            A_GATE_LEN:    rdata_n = gate_len;
            A_FREQ_STATUS: rdata_n = {30'd0, done, busy};
            A_FREQ_COUNT:  rdata_n = freq_count;
            A_MUX_ERRS:    rdata_n = errs_c3;
            A_MUX_COUNT:   rdata_n = mux_count;
            A_SWITCH_CNT:  rdata_n = switch_count;
            default:       rdata_n = 32'd0;     // FREQ_CTRL (self-clearing START), SNAPSHOT (WO), unmapped
        endcase
    end

    always_ff @(posedge clk) begin
        // Read: the address is taken at h_re, the data is shown one clock later and held until the next read
        // (h_rdata is valid 2 clocks after h_re).
        rd_v <= h_re;
        if (h_re) addr_q <= h_addr;
        if (rd_v) h_rdata <= rdata_n;

        // Register writes (take effect the clock after h_we); unmapped and read-only addresses are ignored.
        if (h_we) begin
            case (h_addr)
                A_SCRATCH:  scratch <= h_wdata;
                A_SEL:      sel_req <= h_wdata[0];
                A_GATE_LEN: gate_len <= (h_wdata < 32'(GATE_LEN_MIN)) ? 32'(GATE_LEN_MIN) : h_wdata;
                A_SNAPSHOT: mux_count <= cnt_c3;
                default: ;
            endcase
        end

        // Frequency gate. START (bit 0 of FREQ_CTRL) is a pulse, so it clears itself. Written while BUSY it is
        // ignored. BUSY lasts until the count has crossed back, then DONE is set.
        if (h_we && (h_addr == A_FREQ_CTRL) && h_wdata[0] && !busy) begin
            busy <= 1'b1;
            done <= 1'b0;
            gate_en <= 1'b1;
            gate_cnt <= gate_len - 32'd1;
        end else if (gate_en) begin
            if (gate_cnt == 32'd0) begin
                gate_en <= 1'b0;
                tail_run <= 1'b1;
                tail_cnt <= 4'd0;
            end else begin
                gate_cnt <= gate_cnt - 32'd1;
            end
        end else if (tail_run) begin
            tail_cnt <= tail_cnt + 4'd1;
            if (tail_cnt == TAIL_LAST) begin
                tail_run <= 1'b0;
                busy <= 1'b0;
                done <= 1'b1;
                freq_count <= edge_c3;
            end
        end

        // Switch controller. A switch starts only when no gate is running and none is in progress and SEL
        // differs from the clock that is active. A SEL write while switching only changes sel_req (last wins);
        // it is acted on when the switch ends, in the same clock so SWITCHING does not drop in between.
        // Reading chosen: a START written while a switch is in progress is accepted (the spec does not hold
        // it off); the switch is never aborted.
        if (!switching) begin
            if (!busy && (sel_req != act_s)) begin
                switching <= 1'b1;
                tgt <= sel_req;
                sel_drive <= sel_req;
            end
        end else if (act_s == tgt) begin
            switch_count <= switch_count + 32'd1;
            if (!busy && (sel_req != act_s)) begin
                tgt <= sel_req;
                sel_drive <= sel_req;
            end else begin
                switching <= 1'b0;
            end
        end
    end

    assign led = {switching, act_s};

    // ---- muxed domain (clk_mux) ----
    logic        gate_m, sel_m;
    logic        gate_q = 1'b0;
    logic        act_m = 1'b0;
    logic [3:0]  act_dly = '0;
    logic [31:0] cnt = '0;
    logic [31:0] prev = 32'hFFFFFFFF;
    logic [31:0] twin = '0;                 // Gray coded twin of cnt
    logic        err_f = 1'b0;
    logic [31:0] errs = '0;
    logic [31:0] edge_cnt = '0;

    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_gate_x (.src_clk(clk), .src_in(gate_en), .dest_clk(clk_mux), .dest_out(gate_m));
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sel_x (.src_clk(clk), .src_in(sel_drive), .dest_clk(clk_mux), .dest_out(sel_m));

    // Gray increment: even parity flips bit 0, odd parity flips the bit left of the lowest set bit.
    function automatic logic [31:0] gray_inc(input logic [31:0] g);
        logic [31:0] lsb;
        lsb = g & (~g + 32'd1);
        if (!(^g)) gray_inc = g ^ 32'd1;
        else if (lsb[31]) gray_inc = 32'd0;
        else gray_inc = g ^ (lsb << 1);
    endfunction

    always_ff @(posedge clk_mux) begin
        // free-running counter and the independently coded Gray twin
        cnt <= cnt + 32'd1;
        prev <= cnt;
        twin <= gray_inc(twin);
        // every muxed clock: twin agrees with the counter and the counter stepped by exactly 1
        err_f <= (twin != (cnt ^ (cnt >> 1))) || (cnt != (prev + 32'd1));
        if (err_f) errs <= errs + 32'd1;

        // edges counted in the gate (the count restarts at the first edge of a gate, holds after it)
        gate_q <= gate_m;
        if (gate_m) edge_cnt <= (gate_q ? edge_cnt : 32'd0) + 32'd1;

        // ACTIVE_SEL follows SEL after it has been stable for ACT_DELAY muxed clocks, i.e. once the
        // multiplexer has moved and the new clock has run for a few cycles.
        if (sel_m == act_m) begin
            act_dly <= 4'd0;
        end else if (act_dly == ACT_DELAY) begin
            act_m <= sel_m;
            act_dly <= 4'd0;
        end else begin
            act_dly <= act_dly + 4'd1;
        end
    end

    // ---- crossings from clk_mux to clk ----
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_act_x (.src_clk(clk_mux), .src_in(act_m), .dest_clk(clk), .dest_out(act_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_edge_x (.src_clk(clk_mux), .src_in_bin(edge_cnt), .dest_clk(clk), .dest_out_bin(edge_c3));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_errs_x (.src_clk(clk_mux), .src_in_bin(errs), .dest_clk(clk), .dest_out_bin(errs_c3));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_cnt_x (.src_clk(clk_mux), .src_in_bin(cnt), .dest_clk(clk), .dest_out_bin(cnt_c3));
endmodule
