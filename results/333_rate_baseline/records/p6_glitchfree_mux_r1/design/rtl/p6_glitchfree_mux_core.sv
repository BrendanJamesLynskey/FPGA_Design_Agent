// Register core of the glitch-free clock multiplexer (clk domain) with the clock-B
// buffer chain, the BUFGCTRL mux and the crossings to and from the muxed domain.
// Reset model: reprogram (initial values, no reset input).
//
// Register port (clk domain): h_we/h_re pulses, h_addr byte address, h_wdata, h_rdata.
// A write takes effect the clock after h_we; h_rdata shows the addressed register the
// clock after h_re and holds it until the next read. Unmapped addresses read 0 and
// ignore writes.
//
// Choices where the request allows two readings:
//  - SEL write while SWITCHING: the value is kept in SEL (last write wins) and acted on
//    when the switch in progress ends; the switch in progress is never aborted.
//  - SNAPSHOT / FREQ_COUNT cross from the muxed clock as sampled (held) values: the
//    muxed domain samples on a request level, the value crosses through xpm_cdc_gray
//    while it is static, and an acknowledge level says when it is stable. FREQ_COUNT is
//    counted in the muxed domain while a gate level (GATE_LEN clk cycles) is high.
//  - BUSY stays 1 until FREQ_COUNT is loaded (a few clk cycles after the gate).
//  - FREQ_CTRL reads 0 (START self-clears).
//  - The clk -> mux_clk level crossings (select, snapshot request, gate) use a 2-bit
//    xpm_cdc_gray ({1'b0, level}: one bit changes per step) so that XPM times them with
//    a datapath-only max delay instead of a false path (the clock-mux check reads the
//    false path as a hidden crossing). The decoded level is registered in the muxed
//    domain before it leaves it (no logic ahead of a synchroniser).
module p6_glitchfree_mux_core #(
    parameter int B_DIV            = 1,
    parameter int GATE_LEN_DEFAULT = 25000000,
    parameter int DESIGN_ID        = 546701313
) (
    input  logic        clk,
    input  logic        gt_refclk_p,
    input  logic        gt_refclk_n,
    output logic [1:0]  led = 2'b00,
    output logic        sfp_tx_disable,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata = 32'd0
);
    assign sfp_tx_disable = 1'b1;

    localparam logic HI = 1'b1;
    localparam logic LO = 1'b0;

    // ---------------------------------------------------------------- clock B and mux
    logic gtref_o;
    logic gtref_odiv2;
    logic clkb_bufg;
    logic mux_clk;
    logic sel_cur   = 1'b0;   // select driving the BUFGCTRL (clock B when 1)
    logic sel_cur_n = 1'b1;
    logic sel_b;              // sel_cur taken into the clock-B domain for the S1 pin
    logic [2:0] div_sel;
    assign div_sel = 3'(B_DIV - 1);

    // O may only drive a GT; the fabric clock comes from ODIV2, which with
    // REFCLK_HROW_CK_SEL = 2'b00 is the undivided reference (B_DIV is done in BUFG_GT).
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_gt_buf (
        .O(gtref_o), .ODIV2(gtref_odiv2), .CEB(LO), .I(gt_refclk_p), .IB(gt_refclk_n));

    BUFG_GT u_bufg_gt (.O(clkb_bufg), .CE(HI), .CEMASK(3'b000), .CLR(LO), .CLRMASK(3'b000), .DIV(div_sel), .I(gtref_odiv2));

    // The S1 pin belongs to clock B: its select comes from a register on clock B.
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_x_selb (
        .src_clk(clk), .src_in(sel_cur), .dest_clk(clkb_bufg), .dest_out(sel_b));

    // Glitch-free mux of clock A (I0 = clk) and clock B (I1): S0 selects A, S1 selects B.
    BUFGCTRL u_mux (.O(mux_clk), .CE0(HI), .CE1(HI), .I0(clk), .I1(clkb_bufg), .IGNORE0(LO), .IGNORE1(LO), .S0(sel_cur_n), .S1(sel_b));

    logic [31:0] build_word;
    logic [31:0] build_q;
    logic        usr_cfgclk;
    logic        usr_valid;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk), .DATA(build_word), .DATAVALID(usr_valid));

    // The USR_ACCESS word is fixed after configuration; it enters clk through a synchroniser.
    // src_clk is unused with SRC_INPUT_REG = 0, so it is tied to clk (the configuration
    // clock is not used as a design clock).
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)) u_x_build (
        .src_clk(clk), .src_in(build_word), .dest_clk(clk), .dest_out(build_q));

    // ---------------------------------------------------------------- crossings
    logic        act_m;       // select as seen in the muxed domain (3 stages on mux_clk)
    logic        act_mr = 1'b0;  // act_m registered in the muxed domain
    logic        act_c;       // ACTIVE_SEL in clk
    logic        snap_req = 1'b0;
    logic        req_m;
    logic        ack_m;
    logic        ack_c;
    logic        gate_lvl = 1'b0;
    logic        gate_m;
    logic        gate_q;
    logic        gate_echo;
    logic [31:0] held;
    logic [31:0] held_c;
    logic [31:0] fc;
    logic [31:0] fc_c;
    logic [31:0] errs;
    logic [31:0] errs_c;
    logic [1:0]  act_m2;
    logic [1:0]  req_m2;
    logic [1:0]  gate_m2;

    logic unused_ok;
    assign unused_ok = &{1'b0, gtref_o, usr_valid, usr_cfgclk, act_m2[1], req_m2[1], gate_m2[1]};

    // The new select reaches act_m only through mux_clk edges, so ACTIVE_SEL changes only
    // after the muxed clock has restarted on the new source.
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_x_sel (
        .src_clk(clk), .src_in_bin({1'b0, sel_cur}), .dest_clk(mux_clk), .dest_out_bin(act_m2));
    assign act_m = act_m2[0];
    always_ff @(posedge mux_clk) act_mr <= act_m;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_act (
        .src_clk(mux_clk), .src_in(act_mr), .dest_clk(clk), .dest_out(act_c));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_x_req (
        .src_clk(clk), .src_in_bin({1'b0, snap_req}), .dest_clk(mux_clk), .dest_out_bin(req_m2));
    assign req_m = req_m2[0];
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_ack (
        .src_clk(mux_clk), .src_in(ack_m), .dest_clk(clk), .dest_out(ack_c));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)) u_x_gate (
        .src_clk(clk), .src_in_bin({1'b0, gate_lvl}), .dest_clk(mux_clk), .dest_out_bin(gate_m2));
    assign gate_m = gate_m2[0];
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(1), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_echo (
        .src_clk(mux_clk), .src_in(gate_q), .dest_clk(clk), .dest_out(gate_echo));

    // held and fc are static while their acknowledge level is being waited for.
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_held (
        .src_clk(mux_clk), .src_in_bin(held), .dest_clk(clk), .dest_out_bin(held_c));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_fc (
        .src_clk(mux_clk), .src_in_bin(fc), .dest_clk(clk), .dest_out_bin(fc_c));
    // MUX_ERRS only ever steps by one.
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_g_errs (
        .src_clk(mux_clk), .src_in_bin(errs), .dest_clk(clk), .dest_out_bin(errs_c));

    p6_mux_domain u_mux_domain (
        .mux_clk(mux_clk), .req_m(req_m), .gate_m(gate_m), .ack_m(ack_m), .gate_q(gate_q),
        .held(held), .fc(fc), .errs(errs)
    );

    // ---------------------------------------------------------------- registers (clk)
    logic [31:0] scratch    = 32'd0;
    logic        sel        = 1'b0;
    logic [31:0] gate_len   = 32'(GATE_LEN_DEFAULT);
    logic        busy       = 1'b0;
    logic        done       = 1'b0;
    logic [31:0] freq_count = 32'd0;
    logic [31:0] mux_count  = 32'd0;
    logic [31:0] swc        = 32'd0;

    logic we_scratch;
    logic we_sel;
    logic we_gate;
    logic start_w;
    logic snap_w;
    assign we_scratch = h_we && (h_addr == 12'h008);
    assign we_sel     = h_we && (h_addr == 12'h010);
    assign we_gate    = h_we && (h_addr == 12'h01C);
    assign start_w    = h_we && (h_addr == 12'h020) && h_wdata[0] && !busy;  // START while BUSY is ignored
    assign snap_w     = h_we && (h_addr == 12'h038);

    always_ff @(posedge clk) begin
        if (we_scratch) scratch  <= h_wdata;
        if (we_sel)     sel      <= h_wdata[0];
        if (we_gate)    gate_len <= h_wdata;
    end

    // ---------------------------------------------------------------- switch control
    typedef enum logic {S_IDLE, S_SWITCH} sw_t;
    sw_t sw_state = S_IDLE;

    always_ff @(posedge clk) begin
        case (sw_state)
            S_IDLE: if (sel != act_c) begin
                sel_cur   <= sel;
                sel_cur_n <= ~sel;
                sw_state  <= S_SWITCH;
            end
            S_SWITCH: if (act_c == sel_cur) begin
                sw_state <= S_IDLE;
                swc      <= swc + 32'd1;
            end
            default: sw_state <= S_IDLE;
        endcase
    end

    logic switching;
    assign switching = (sw_state == S_SWITCH) || (sel != act_c);

    // ---------------------------------------------------------------- frequency gate
    typedef enum logic [2:0] {F_IDLE, F_GATE, F_DRAIN, F_S1, F_S2, F_CAP} fq_t;
    fq_t         fq_state = F_IDLE;
    logic [31:0] gate_cnt = 32'd0;

    always_ff @(posedge clk) begin
        case (fq_state)
            F_IDLE: if (start_w) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                gate_cnt  <= gate_len;
                gate_lvl  <= 1'b1;
                fq_state  <= F_GATE;
            end
            F_GATE: begin
                if (gate_cnt > 32'd1) gate_cnt <= gate_cnt - 32'd1;
                else if (gate_echo) begin      // the muxed domain has seen the gate
                    gate_lvl <= 1'b0;
                    fq_state <= F_DRAIN;
                end
            end
            F_DRAIN: if (!gate_echo) fq_state <= F_S1;   // gate ended in the muxed domain
            F_S1:    fq_state <= F_S2;                   // settle: fc is static
            F_S2:    fq_state <= F_CAP;
            F_CAP: begin
                freq_count <= fc_c;
                busy       <= 1'b0;
                done       <= 1'b1;
                fq_state   <= F_IDLE;
            end
            default: fq_state <= F_IDLE;
        endcase
    end

    // ---------------------------------------------------------------- snapshot
    typedef enum logic [1:0] {N_IDLE, N_WAIT, N_S1} sn_t;
    sn_t  sn_state = N_IDLE;
    logic snap_rq  = 1'b0;     // a SNAPSHOT write that arrived while one was in flight

    always_ff @(posedge clk) begin
        case (sn_state)
            N_IDLE: if (snap_w) begin
                snap_req <= ~snap_req;
                sn_state <= N_WAIT;
            end
            N_WAIT: begin
                if (snap_w) snap_rq <= 1'b1;
                if (ack_c == snap_req) sn_state <= N_S1;
            end
            N_S1: begin
                mux_count <= held_c;
                if (snap_w || snap_rq) begin   // sample again, the latest write wins
                    snap_req <= ~snap_req;
                    snap_rq  <= 1'b0;
                    sn_state <= N_WAIT;
                end else sn_state <= N_IDLE;
            end
            default: sn_state <= N_IDLE;
        endcase
    end

    // ---------------------------------------------------------------- read and LEDs
    logic [31:0] rd_next;
    always_comb begin
        rd_next = 32'd0;
        case (h_addr)
            12'h000: rd_next = 32'(DESIGN_ID);
            12'h004: rd_next = build_q;
            12'h008: rd_next = scratch;
            12'h010: rd_next = {31'd0, sel};
            12'h014: rd_next = {30'd0, act_c, switching};
            12'h018: rd_next = 32'(B_DIV) & 32'h0000_000F;
            12'h01C: rd_next = gate_len;
            12'h020: rd_next = 32'd0;                    // START self-clears
            12'h024: rd_next = {30'd0, done, busy};
            12'h028: rd_next = freq_count;
            12'h02C: rd_next = errs_c;
            12'h030: rd_next = mux_count;
            12'h034: rd_next = swc;
            default: rd_next = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (h_re) h_rdata <= rd_next;
        led[0] <= act_c;
        led[1] <= (errs_c != 32'd0);
    end
endmodule
