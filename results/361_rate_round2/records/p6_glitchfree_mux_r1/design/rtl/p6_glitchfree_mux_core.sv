// p6_glitchfree_mux_core: register map, glitch-free clock mux (BUFGCTRL), frequency gate and LEDs; the muxed
// domain is p6_clk_mux.  Reset model "reprogram": every register has an initial value; the rst port
// (active high, synchronous, in clk) restarts the clk-domain registers to the same values.
//
// Readings chosen where the text allows two:
//  - SWITCHING = (SEL written differs from ACTIVE_SEL) or (a switch in service differs from ACTIVE_SEL); a SEL
//    write during a switch is queued (last write wins) and a new switch starts only after ACTIVE_SEL has changed.
//  - A switch is reported complete only after a guard of SWITCH_HOLD clk cycles from its start (the BUFGCTRL
//    needs a low phase of each clock, and ACTIVE_SEL crosses by a synchroniser), so SWITCHING lasts at least
//    that long.
//  - GATE_LEN written during a gate: no effect on the running gate (the gate length is copied at START).
//  - MUX_ERRS is never cleared (spec gives no clear mechanism).
//  - FREQ_COUNT / MUX_COUNT: the muxed-domain counter crosses to clk continuously by a Gray-coded counter
//    crossing (every sample is a valid count, +-1); a gate or SNAPSHOT takes the clk-side value at its
//    clk edges, so both ends of a gate see the same latency and the difference is exact in clk cycles.
//  - The BUFGCTRL select S1 belongs to clock B's domain, so sel_q is synchronised into clk_b (xpm_cdc_single)
//    before it drives S1; S0 stays in clk (the domain of I0).  If clock B does not run, S1 never changes and
//    SWITCHING stays 1 (no limit, as specified).
module p6_glitchfree_mux_core #(
    parameter logic [31:0] DESIGN_ID                = 32'h20960001,
    parameter int          B_DIV_VALUE              = 1,
    parameter logic [31:0] GATE_LEN_DEFAULT         = 32'd25000000,
    parameter logic [31:0] GATE_LEN_ZERO_SUBSTITUTE = 32'd1000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic        sfp_mgtrefclk0_p,
    input  logic        sfp_mgtrefclk0_n,
    output logic        sfp_tx_disable,
    output logic [1:0]  led
);
    localparam logic [2:0] BDIV_SEL    = 3'(B_DIV_VALUE - 1);
    localparam logic [4:0] SWITCH_HOLD = 5'd20;

    assign sfp_tx_disable = 1'b1;

    // ------------------------------------------------------------------ clock B and the mux
    logic refclk_div2, clk_b, clk_mux;
    logic sel_q = 1'b0;     // switch in service: drives the mux select (clk domain)
    logic mux_s0;
    logic sel_b;            // sel_q in the clk_b domain: drives S1

    assign mux_s0 = ~sel_q;

    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refclk (
        .I(sfp_mgtrefclk0_p), .IB(sfp_mgtrefclk0_n), .CEB(1'b0), .ODIV2(refclk_div2));

    BUFG_GT u_clk_b (
        .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(BDIV_SEL), .I(refclk_div2), .O(clk_b));

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_selb_x (
        .src_clk(clk), .src_in(sel_q), .dest_clk(clk_b), .dest_out(sel_b));

    // Clock A is selected at start-up by S0 = 1 (sel_q initial 0); the BUFGCTRL defaults apply.
    BUFGCTRL u_clk_mux (.I0(clk), .I1(clk_b), .S0(mux_s0), .S1(sel_b), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(clk_mux));

    // ------------------------------------------------------------------ muxed domain (clk_mux)
    logic        sel_m;
    logic        act_m;
    logic [31:0] cnt;
    logic [31:0] err_cnt;

    p6_clk_mux u_mux_dom (.clk_mux(clk_mux), .sel_m(sel_m), .act_m(act_m), .cnt(cnt), .err_cnt(err_cnt));

    // ------------------------------------------------------------------ crossings
    logic [31:0] cnt_c;     // muxed counter in clk
    logic [31:0] errs_c;    // error count in clk
    logic        act_s;     // ACTIVE_SEL in clk

    // sel_q is held until the switch is seen; four stages in clk_mux so ACTIVE_SEL changes only once
    // the new clock has produced several edges (the old clock is gone by then).
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sel_x (
        .src_clk(clk), .src_in(sel_q), .dest_clk(clk_mux), .dest_out(sel_m));
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_act_x (
        .src_clk(clk_mux), .src_in(act_m), .dest_clk(clk), .dest_out(act_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_cnt_x (
        .src_clk(clk_mux), .src_in_bin(cnt), .dest_clk(clk), .dest_out_bin(cnt_c));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_errs_x (
        .src_clk(clk_mux), .src_in_bin(err_cnt), .dest_clk(clk), .dest_out_bin(errs_c));

    // ------------------------------------------------------------------ clk domain
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.DATA(build_word));

    logic [31:0] scratch    = 32'd0;
    logic        sel_wr     = 1'b0;     // SEL as written (last write wins)
    logic        act_d      = 1'b0;     // ACTIVE_SEL
    logic [4:0]  hold       = 5'd0;     // guard since the start of the switch in service
    logic [31:0] sw_count   = 32'd0;
    logic [31:0] gate_len   = GATE_LEN_DEFAULT;
    logic [31:0] gcnt       = 32'd0;
    logic [31:0] start_val  = 32'd0;
    logic [31:0] freq_count = 32'd0;
    logic        busy       = 1'b0;
    logic        done       = 1'b0;
    logic [31:0] mux_count  = 32'd0;
    logic [31:0] rd_val;

    wire switching = (sel_wr != act_d) || (sel_q != act_d);
    wire sw_start  = (sel_q == act_d) && (sel_wr != sel_q);
    wire hold_end  = (hold == 5'd0);

    wire wr_scratch = h_we && (h_addr == 12'h008);
    wire wr_sel     = h_we && (h_addr == 12'h010);
    wire wr_gate    = h_we && (h_addr == 12'h01C);
    wire wr_fctrl   = h_we && (h_addr == 12'h020);
    wire wr_snap    = h_we && (h_addr == 12'h038);
    wire start_req  = wr_fctrl && h_wdata[0] && !busy;

    always_ff @(posedge clk) begin
        if (hold_end) act_d <= act_s;
        if (rst) begin
            scratch    <= 32'd0;
            sel_wr     <= 1'b0;
            sel_q      <= 1'b0;
            hold       <= 5'd0;
            sw_count   <= 32'd0;
            gate_len   <= GATE_LEN_DEFAULT;
            gcnt       <= 32'd0;
            start_val  <= 32'd0;
            freq_count <= 32'd0;
            busy       <= 1'b0;
            done       <= 1'b0;
            mux_count  <= 32'd0;
        end else begin
            if (wr_scratch) scratch <= h_wdata;
            if (wr_sel)     sel_wr  <= h_wdata[0];
            // a queued SEL starts only when the previous switch has ended
            if (sw_start) begin
                sel_q <= sel_wr;
                hold  <= SWITCH_HOLD;
            end else if (!hold_end) begin
                hold <= hold - 5'd1;
            end
            if (hold_end && (act_s != act_d)) sw_count <= sw_count + 32'd1;
            if (wr_gate) gate_len <= (h_wdata == 32'd0) ? GATE_LEN_ZERO_SUBSTITUTE : h_wdata;
            if (start_req) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                gcnt      <= gate_len;
                start_val <= cnt_c;
            end else if (busy) begin
                gcnt <= gcnt - 32'd1;
                if (gcnt[31:1] == 31'd0) begin
                    busy       <= 1'b0;
                    done       <= 1'b1;
                    freq_count <= cnt_c - start_val;
                end
            end
            if (wr_snap) mux_count <= cnt_c;
        end
    end

    assign led = {switching, act_d};

    always_comb begin
        rd_val = 32'd0;
        case (h_addr)
            12'h000: rd_val = DESIGN_ID;
            12'h004: rd_val = build_word;
            12'h008: rd_val = scratch;
            12'h010: rd_val = {31'd0, sel_wr};
            12'h014: rd_val = {30'd0, act_d, switching};
            12'h018: rd_val = 32'(B_DIV_VALUE);
            12'h01C: rd_val = gate_len;
            12'h020: rd_val = 32'd0;
            12'h024: rd_val = {30'd0, done, busy};
            12'h028: rd_val = freq_count;
            12'h02C: rd_val = errs_c;
            12'h030: rd_val = mux_count;
            12'h034: rd_val = sw_count;
            default: rd_val = 32'd0;
        endcase
    end

    // h_rdata is loaded on h_re and holds until the next h_re
    logic [31:0] rdata_r = 32'd0;
    always_ff @(posedge clk) begin
        if (h_re) rdata_r <= rd_val;
    end
    assign h_rdata = rdata_r;
endmodule
