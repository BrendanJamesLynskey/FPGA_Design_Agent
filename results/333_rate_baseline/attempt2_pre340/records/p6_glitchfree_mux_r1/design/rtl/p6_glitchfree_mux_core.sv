// Register core: common map + glitch-free clock mux control, self-checking muxed domain, frequency gate.
// Reset model "reprogram": c3-domain registers take initial values; rst only releases the muxed domain.
// Reading choices (spec silent): a SEL write inside a switch is queued, the latest value wins and is acted on when the
// switch ends; GATE_LEN is sampled at START; SNAPSHOT copies the most recent sampled word (a few clocks stale).
// The register-bus clock port is named clk_c3 (the bench looks the clock up by that name).
module p6_glitchfree_mux_core #(
    parameter logic [31:0] DESIGN_ID        = 32'h20960001,
    parameter int          B_DIV            = 1,
    parameter logic [31:0] GATE_LEN_DEFAULT = 32'd25000000,
    parameter logic [31:0] GATE_LEN_MIN     = 32'd1000,
    parameter logic        SEL_RESET        = 1'b0
) (
    input  logic        clk_c3,       // buffered C3 clock: register-bus clock and clock A
    input  logic        rst,          // active high, clk_c3 domain
    input  logic        gt_refclk,    // clock B after IBUFDS_GTE4 + BUFG_GT (undivided)
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata = 32'd0,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [3:0] B_DIV_V = 4'(B_DIV);

    assign sfp_tx_disable = 1'b1;

    // ---------------------------------------------------------------- functions (64-bit Gray code)
    function automatic logic [63:0] g2b64(input logic [63:0] g);
        logic [63:0] b;
        b[63] = g[63];
        for (int i = 62; i >= 0; i--) b[i] = b[i+1] ^ g[i];
        return b;
    endfunction

    function automatic logic [63:0] b2g64(input logic [63:0] b);
        return b ^ (b >> 1);
    endfunction

    // ---------------------------------------------------------------- clk_c3 domain state
    logic        sel_reg  = SEL_RESET;
    logic        active   = SEL_RESET;
    logic        busy_sw  = 1'b0;
    logic        tgt      = SEL_RESET;
    logic        ena      = ~SEL_RESET;
    logic [31:0] sw_count = 32'd0;
    logic [31:0] scratch  = 32'd0;
    logic [31:0] gate_len = GATE_LEN_DEFAULT;
    logic        busy     = 1'b0;
    logic        done     = 1'b0;
    logic        gate_en  = 1'b0;
    logic [31:0] gcnt     = 32'd0;
    logic [31:0] freq_count = 32'd0;
    logic [31:0] smp_errs = 32'd0;
    logic [31:0] smp_cnt  = 32'd0;
    logic [31:0] mux_count = 32'd0;
    logic        led_err  = 1'b0;

    logic        enb_c3;
    logic        switching;
    logic [31:0] build_w;
    logic [31:0] rd_val;

    USR_ACCESSE2 u_usr (.DATA(build_w));

    assign switching = busy_sw | (sel_reg != active);
    assign led = {led_err, active};

    // ---------------------------------------------------------------- register read
    always_comb begin
        rd_val = 32'd0;
        if (h_addr[1:0] == 2'b00) begin
            case (h_addr[11:2])
                10'd0:   rd_val = DESIGN_ID;
                10'd1:   rd_val = build_w;
                10'd2:   rd_val = scratch;
                10'd4:   rd_val = {31'd0, sel_reg};
                10'd5:   rd_val = {30'd0, active, switching};
                10'd6:   rd_val = {28'd0, B_DIV_V};
                10'd7:   rd_val = gate_len;
                10'd9:   rd_val = {30'd0, done, busy};
                10'd10:  rd_val = freq_count;
                10'd11:  rd_val = smp_errs;
                10'd12:  rd_val = mux_count;
                10'd13:  rd_val = sw_count;
                default: rd_val = 32'd0;
            endcase
        end
    end

    always_ff @(posedge clk_c3) begin
        if (h_re) h_rdata <= rd_val;
    end

    // ---------------------------------------------------------------- register write
    always_ff @(posedge clk_c3) begin
        if (h_we && h_addr[1:0] == 2'b00) begin
            case (h_addr[11:2])
                10'd2:   scratch   <= h_wdata;
                10'd4:   sel_reg   <= h_wdata[0];
                10'd7:   gate_len  <= (h_wdata < GATE_LEN_MIN) ? GATE_LEN_MIN : h_wdata;
                10'd14:  mux_count <= smp_cnt;
                default: ;
            endcase
        end
    end

    // ---------------------------------------------------------------- clock select handshake
    // ena (clk_c3 domain) and enb (gt_refclk domain) are mutually exclusive: each is set only after the other
    // has been seen low through a synchroniser.
    logic [1:0] sb_src, sb_dst;
    logic       enb = SEL_RESET;
    assign sb_src = {tgt, ena};

    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(2)
    ) u_sel_to_b (
        .src_clk(clk_c3), .src_in(sb_src), .dest_clk(gt_refclk), .dest_out(sb_dst)
    );

    always_ff @(posedge gt_refclk) enb <= sb_dst[1] & ~sb_dst[0];

    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)
    ) u_enb_to_c3 (
        .src_clk(gt_refclk), .src_in(enb), .dest_clk(clk_c3), .dest_out(enb_c3)
    );

    always_ff @(posedge clk_c3) begin
        ena <= ~tgt & ~enb_c3;
        if (!busy_sw) begin
            if (sel_reg != active) begin
                busy_sw <= 1'b1;
                tgt     <= sel_reg;
            end
        end else begin
            if ((tgt && enb_c3) || (!tgt && ena && !enb_c3)) begin
                busy_sw  <= 1'b0;
                active   <= tgt;
                sw_count <= sw_count + 32'd1;
            end
        end
    end

    // ---------------------------------------------------------------- the glitch-free mux
    // CE0 = ena, CE1 = enb (mutually exclusive by the handshake above); S0 = S1 = 1; no ignore.
    logic clk_mux;
    BUFGCTRL u_clkmux (.O(clk_mux), .CE0(ena), .CE1(enb), .I0(clk_c3), .I1(gt_refclk), .IGNORE0(1'b0), .IGNORE1(1'b0), .S0(1'b1), .S1(1'b1));

    // ---------------------------------------------------------------- muxed domain (clk_mux)
    logic mrst;
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)
    ) u_mrst (
        .dest_arst(mrst), .dest_clk(clk_mux), .src_arst(rst)
    );

    logic [63:0] cnt  = 64'd0;   // binary counter
    logic [63:0] gry  = 64'd0;   // Gray twin, incremented in the Gray domain (independent coding)
    logic [63:0] gb;             // stage 1: twin converted to binary
    logic [63:0] cn1;            // stage 1: counter delayed
    logic [63:0] nx;             // stage 1: counter + 1
    logic [63:0] nxp;            // stage 2: previous nx
    logic        eq_g, eq_i;     // stage 2 compare flags
    logic [3:0]  vld  = 4'd0;
    logic [31:0] errs = 32'd0;

    always_ff @(posedge clk_mux) begin
        if (mrst) begin
            cnt  <= 64'd0;
            gry  <= 64'd0;
            vld  <= 4'd0;
            errs <= 32'd0;
        end else begin
            cnt <= cnt + 64'd1;
            gry <= b2g64(g2b64(gry) + 64'd1);
            vld <= {vld[2:0], 1'b1};
            if (vld[3] && !(eq_g && eq_i) && errs != 32'hFFFFFFFF) errs <= errs + 32'd1;
        end
        gb  <= g2b64(gry);
        cn1 <= cnt;
        nx  <= cnt + 64'd1;
        nxp <= nx;
        eq_g <= (gb == cn1);
        eq_i <= (cn1 == nxp);
    end

    // ---- sampler: {errs, counter low word} to clk_c3 by handshake, continuously
    logic [63:0] sm_hold;
    logic        sm_send = 1'b0;
    logic        sm_rcv;
    logic        sm_req;
    logic [63:0] sm_out;

    always_ff @(posedge clk_mux) begin
        if (!sm_send && !sm_rcv) begin
            sm_hold <= {errs, cnt[31:0]};
            sm_send <= 1'b1;
        end else if (sm_rcv) begin
            sm_send <= 1'b0;
        end
    end

    xpm_cdc_handshake #(
        .DEST_EXT_HSK(0), .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_SYNC_FF(2), .WIDTH(64)
    ) u_mux_sample (
        .src_clk(clk_mux), .src_in(sm_hold), .src_send(sm_send), .src_rcv(sm_rcv),
        .dest_clk(clk_c3), .dest_ack(1'b0), .dest_req(sm_req), .dest_out(sm_out)
    );

    always_ff @(posedge clk_c3) begin
        if (sm_req) begin
            smp_errs <= sm_out[63:32];
            smp_cnt  <= sm_out[31:0];
        end
        led_err <= (smp_errs != 32'd0);
    end

    // ---- frequency gate: edges of clk_mux counted while gate_en (synchronised) is high
    logic        ge_s;
    logic        ge_d     = 1'b0;
    logic [31:0] edcnt    = 32'd0;
    logic        res_pend = 1'b0;
    logic        res_rcv;
    logic        res_send;
    logic        fin;
    logic        fr_req;
    logic [31:0] fr_out;

    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)
    ) u_gate (
        .src_clk(clk_c3), .src_in(gate_en), .dest_clk(clk_mux), .dest_out(ge_s)
    );

    assign fin      = ge_d & ~ge_s;
    assign res_send = fin | res_pend;

    always_ff @(posedge clk_mux) begin
        ge_d <= ge_s;
        if (ge_s) edcnt <= ge_d ? (edcnt + 32'd1) : 32'd1;
        res_pend <= res_send & ~res_rcv;
    end

    xpm_cdc_handshake #(
        .DEST_EXT_HSK(0), .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_SYNC_FF(2), .WIDTH(32)
    ) u_freq_result (
        .src_clk(clk_mux), .src_in(edcnt), .src_send(res_send), .src_rcv(res_rcv),
        .dest_clk(clk_c3), .dest_ack(1'b0), .dest_req(fr_req), .dest_out(fr_out)
    );

    // ---- gate control in clk_c3
    logic start;
    assign start = h_we && (h_addr == 12'h020) && h_wdata[0] && !busy;

    always_ff @(posedge clk_c3) begin
        if (gate_en) begin
            if (gcnt == 32'd0) gate_en <= 1'b0;
            else               gcnt    <= gcnt - 32'd1;
        end
        if (start) begin
            busy    <= 1'b1;
            done    <= 1'b0;
            gate_en <= 1'b1;
            gcnt    <= gate_len - 32'd1;
        end
        if (fr_req) begin
            freq_count <= fr_out;
            busy       <= 1'b0;
            done       <= 1'b1;
        end
    end

endmodule
