// Register core of the glitch-free clock mux design. clk is clock A (clk_c3) and the register-bus
// clock; gt_refclk is clock B (the GT reference clock after B_DIV, already through its clock buffer).
// Reading choices (spec silent):
//  - START written while a SEL switch is already in progress starts the gate (FREQ_COUNT is then
//    not valid, as the spec says for any switch inside a gate).
//  - SNAPSHOT written while the previous snapshot is still crossing is ignored.
module p6_glitchfree_mux_core #(
    parameter int B_DIV = 1,
    parameter int GATE_LEN_DEFAULT = 25000000,
    parameter int GATE_LEN_MIN = 1000,
    parameter int DESIGN_ID = 546701313
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        gt_refclk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_id,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [31:0] GATE_MIN_V = 32'(GATE_LEN_MIN);
    localparam logic [31:0] SETTLE_V   = 32'd10;  // clk cycles for the held edge count to cross
    localparam logic        C_ONE      = 1'b1;
    localparam logic        C_ZERO     = 1'b0;

    assign sfp_tx_disable = C_ONE;  // laser off, always

    // ---------------- register state (clk domain) ----------------
    logic [31:0] scratch;
    logic        sel_reg;       // SEL register
    logic        sel_app;       // SEL as applied to the mux (held during a gate and a switch)
    logic [31:0] gate_len;
    logic        busy, done, gate_open;
    logic [31:0] rem;
    logic [31:0] freq_count;
    logic        snap_req;
    logic [31:0] sw_count;
    logic        armed;
    logic        act_prev = 1'b0;
    logic [31:0] rdata_q = 32'd0;

    // ---------------- crossings ----------------
    logic        gate_s, sel_s, snap_req_s;          // into mux_clk
    logic        active_m, active_c3, cap_ack_m, cap_ack_c3;    // out of mux_clk
    logic [31:0] err_m, edge_m, cap_m;
    logic [31:0] err_c3, edge_c3, cap_c3;
    logic        mux_clk;
    logic        sel_app_n;
    logic        sel_b;       // sel_app synchronised to clock B (drives BUFGCTRL S1)

    assign sel_app_n = ~sel_app;

    // The BUFGCTRL select of each input is timed in that input's own clock domain: S0 comes from
    // clk (clock A) directly, S1 through a synchroniser into clock B.
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_selb (
        .src_clk(clk), .src_in(sel_app), .dest_clk(gt_refclk), .dest_out(sel_b));

    // BUFGCTRL glitch-free mux: S0/S1 select clock A / clock B, CE tied on.
    BUFGCTRL u_mux (.O(mux_clk), .CE0(C_ONE), .CE1(C_ONE), .I0(clk), .I1(gt_refclk), .IGNORE0(C_ZERO), .IGNORE1(C_ZERO), .S0(sel_app_n), .S1(sel_b));

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_gate (
        .src_clk(clk), .src_in(gate_open), .dest_clk(mux_clk), .dest_out(gate_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_sel (
        .src_clk(clk), .src_in(sel_app), .dest_clk(mux_clk), .dest_out(sel_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_snapreq (
        .src_clk(clk), .src_in(snap_req), .dest_clk(mux_clk), .dest_out(snap_req_s));

    p6_muxed_domain u_mux_dom (
        .mux_clk(mux_clk), .gate_s(gate_s), .sel_s(sel_s), .snap_req_s(snap_req_s),
        .active_m(active_m), .err_count(err_m), .edge_count(edge_m), .cap(cap_m), .cap_ack(cap_ack_m));

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_active (
        .src_clk(mux_clk), .src_in(active_m), .dest_clk(clk), .dest_out(active_c3));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_x_ack (
        .src_clk(mux_clk), .src_in(cap_ack_m), .dest_clk(clk), .dest_out(cap_ack_c3));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_x_err (
        .src_clk(mux_clk), .src_in_bin(err_m), .dest_clk(clk), .dest_out_bin(err_c3));
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_x_edge (
        .src_clk(mux_clk), .src_in_bin(edge_m), .dest_clk(clk), .dest_out_bin(edge_c3));
    // The snapshot is static between snapshots (data held, acknowledge a clock later).
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0),
                           .WIDTH(32)) u_x_cap (
        .src_clk(mux_clk), .src_in(cap_m), .dest_clk(clk), .dest_out(cap_c3));

    // ---------------- status ----------------
    wire switching = (sel_app != active_c3) || (!busy && (sel_reg != active_c3));

    // ---------------- register write/control ----------------
    wire wr_start = h_we && (h_addr == 12'h020) && h_wdata[0] && !busy;
    wire wr_snap  = h_we && (h_addr == 12'h038);

    always_ff @(posedge clk) begin
        act_prev <= active_c3;
        if (rst) begin
            scratch    <= 32'd0;
            sel_reg    <= 1'b0;
            sel_app    <= 1'b0;
            gate_len   <= 32'(GATE_LEN_DEFAULT);
            busy       <= 1'b0;
            done       <= 1'b0;
            gate_open  <= 1'b0;
            rem        <= 32'd0;
            freq_count <= 32'd0;
            snap_req   <= 1'b0;
            sw_count   <= 32'd0;
            armed      <= 1'b0;
        end else begin
            // plain registers
            if (h_we && h_addr == 12'h008) scratch <= h_wdata;
            if (h_we && h_addr == 12'h010) sel_reg <= h_wdata[0];
            if (h_we && h_addr == 12'h01C) gate_len <= (h_wdata < GATE_MIN_V) ? GATE_MIN_V : h_wdata;

            // the mux request follows SEL only while no gate runs and no switch is in progress
            if (!busy && sel_app == active_c3) sel_app <= sel_reg;

            // frequency gate: gate_len cycles open, then SETTLE_V cycles for the count to cross
            if (wr_start) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                gate_open <= 1'b1;
                rem       <= gate_len;
            end else if (busy) begin
                if (rem == 32'd1) begin
                    if (gate_open) begin
                        gate_open <= 1'b0;
                        rem       <= SETTLE_V;
                    end else begin
                        busy       <= 1'b0;
                        done       <= 1'b1;
                        freq_count <= edge_c3;
                    end
                end else begin
                    rem <= rem - 32'd1;
                end
            end

            // snapshot request level: raised by a SNAPSHOT write, dropped when acknowledged
            if (wr_snap && !snap_req && !cap_ack_c3) snap_req <= 1'b1;
            else if (snap_req && cap_ack_c3)         snap_req <= 1'b0;

            // SWITCH_COUNT: completed ACTIVE_SEL changes; a change left over from before a reset is not counted
            if (sel_app == active_c3) armed <= 1'b1;
            if (armed && active_c3 != act_prev) sw_count <= sw_count + 32'd1;
        end
    end

    // ---------------- read port: registered, shows the register the clock after h_re ----------------
    always_ff @(posedge clk) begin
        if (h_re) begin
            case (h_addr)
                12'h000: rdata_q <= 32'(DESIGN_ID);
                12'h004: rdata_q <= build_id;
                12'h008: rdata_q <= scratch;
                12'h010: rdata_q <= {31'd0, sel_reg};
                12'h014: rdata_q <= {30'd0, active_c3, switching};
                12'h018: rdata_q <= 32'(B_DIV);
                12'h01C: rdata_q <= gate_len;
                12'h020: rdata_q <= 32'd0;                     // START self-clears
                12'h024: rdata_q <= {30'd0, done, busy};
                12'h028: rdata_q <= freq_count;
                12'h02C: rdata_q <= err_c3;
                12'h030: rdata_q <= cap_c3;                    // MUX_COUNT
                12'h034: rdata_q <= sw_count;
                default: rdata_q <= 32'd0;                     // SNAPSHOT (WO) and unmapped read 0
            endcase
        end
    end
    assign h_rdata = rdata_q;

    // ---------------- LEDs ----------------
    logic [1:0] led_q = 2'b00;
    always_ff @(posedge clk) led_q <= {(err_c3 != 32'd0), active_c3};
    assign led = led_q;
endmodule
