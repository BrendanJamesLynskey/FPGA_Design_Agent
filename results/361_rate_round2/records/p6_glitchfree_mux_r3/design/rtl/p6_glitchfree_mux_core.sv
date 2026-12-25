// Register core of the glitch-free clock mux design. Everything here runs on clk (C3, 25 MHz); the
// clock mux, the muxed domain and their crossings are in mux_ctrl.
// B_DIV is fixed at build time to 1 (clock B undivided); the register reads the parameter back.
// Readings chosen: SEL is a level compared with ACTIVE_SEL when idle, so a write while SWITCHING
// is held (last write wins) and acted on when the switch ends; a write equal to the selection
// in force at that moment causes no switch and no count.
// MUX_COUNT and FREQ_COUNT come from a free-running Gray-coded copy of the muxed counter that
// crosses by xpm_cdc_gray; SNAPSHOT and the gate sample that copy in clk (start/end difference).
module p6_glitchfree_mux_core #(
    parameter int unsigned DESIGN_ID        = 546701313,
    parameter int unsigned B_DIV            = 1,
    parameter int unsigned GATE_LEN_DEFAULT = 25000000,
    parameter int unsigned GATE_LEN_MIN     = 1000,
    parameter int unsigned SCRATCH_RESET    = 0,
    parameter int unsigned SEL_RESET        = 0
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        clk_b,            // GT reference clock (IBUFDS_GTE4 ODIV2 via BUFG_GT), clock B
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [2:0] S_IDLE = 3'd0;
    localparam logic [2:0] S_WOFF = 3'd1;
    localparam logic [2:0] S_WON  = 3'd2;
    localparam logic [2:0] S_HOLD = 3'd3;

    // ---- build stamp ----
    // USR_ACCESSE2 DATA is static after configuration and has no relation to clk (it is timed by
    // the configuration clock), so it crosses into clk through a synchroniser.
    logic [31:0] usr_data, usr_data_c3;
    logic        usr_cfgclk_unused, usr_valid_unused;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .CFGCLK(usr_cfgclk_unused), .DATAVALID(usr_valid_unused));

    // SRC_INPUT_REG 0: src_clk is unused by the macro, tied to clk (a declared clock).
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0),
                           .WIDTH(32)) u_build_x (
        .src_clk(clk), .src_in(usr_data), .dest_clk(clk), .dest_out(usr_data_c3));

    // ---- clock mux and muxed domain ----
    logic        req_a, req_b, a_on, b_on, b_ack;
    logic [31:0] cnt_c3, errs_c3;

    mux_ctrl u_mux (.clk(clk), .clk_b(clk_b), .req_a(req_a), .req_b(req_b),
                    .a_on(a_on), .b_on(b_on), .b_ack(b_ack), .cnt_c3(cnt_c3), .errs_c3(errs_c3));

    // ---- register state ----
    logic [31:0] scratch, gate_len, swc, remain, start_val, fcount, mux_count;
    logic        sel_reg, active, busy, done, is_init, tgt;
    logic [2:0]  state;
    logic [4:0]  tmr;

    wire [9:0] waddr   = h_addr[11:2];
    wire       wr_scr  = h_we && (waddr == 10'h002);
    wire       wr_sel  = h_we && (waddr == 10'h004);
    wire       wr_gl   = h_we && (waddr == 10'h007);
    wire       wr_fc   = h_we && (waddr == 10'h008);
    wire       wr_snap = h_we && (waddr == 10'h00E);
    wire       unused_lo = &{1'b0, h_addr[1:0], usr_cfgclk_unused, usr_valid_unused};

    wire switching = ((state != S_IDLE) && !is_init) || (sel_reg != active);

    logic [31:0] build_q;
    logic [31:0] rd_val;

    always_comb begin
        case (waddr)
            10'h000: rd_val = DESIGN_ID[31:0];
            10'h001: rd_val = build_q;
            10'h002: rd_val = scratch;
            10'h004: rd_val = {31'd0, sel_reg};
            10'h005: rd_val = {30'd0, active, switching};
            10'h006: rd_val = 32'(B_DIV);
            10'h007: rd_val = gate_len;
            10'h009: rd_val = {30'd0, done, busy};
            10'h00A: rd_val = fcount;
            10'h00B: rd_val = errs_c3;
            10'h00C: rd_val = mux_count;
            10'h00D: rd_val = swc;
            default: rd_val = 32'd0;     // FREQ_CTRL reads 0 (START self-clears); SNAPSHOT is WO; unmapped
        endcase
    end

    always_ff @(posedge clk) begin
        build_q <= usr_data_c3;
        if (rst) begin
            scratch   <= SCRATCH_RESET[31:0];
            sel_reg   <= SEL_RESET[0];
            gate_len  <= GATE_LEN_DEFAULT[31:0];
            swc       <= 32'd0;
            remain    <= 32'd0;
            start_val <= 32'd0;
            fcount    <= 32'd0;
            mux_count <= 32'd0;
            busy      <= 1'b0;
            done      <= 1'b0;
            active    <= 1'b0;
            is_init   <= 1'b1;
            tgt       <= 1'b0;
            tmr       <= 5'd0;
            state     <= S_WOFF;      // after reset: re-enable clock A (old clock assumed B)
            req_b     <= 1'b0;
            req_a     <= ~b_ack;      // keep A running if it is; open it once B is seen off
            h_rdata   <= 32'd0;
        end else begin
            if (h_re) h_rdata <= rd_val;
            if (wr_scr) scratch <= h_wdata;
            if (wr_sel) sel_reg <= h_wdata[0];
            if (wr_gl)  gate_len <= (h_wdata < GATE_LEN_MIN[31:0]) ? GATE_LEN_MIN[31:0] : h_wdata;
            if (wr_snap) mux_count <= cnt_c3;

            // frequency gate (clk cycles); a START while busy is ignored
            if (wr_fc && h_wdata[0] && !busy) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                remain    <= gate_len;
                start_val <= cnt_c3;
            end else if (busy) begin
                remain <= remain - 32'd1;
                if (remain == 32'd1) begin
                    busy   <= 1'b0;
                    done   <= 1'b1;
                    fcount <= cnt_c3 - start_val;
                end
            end

            // clock switch FSM
            case (state)
                S_IDLE: begin
                    if (sel_reg != active) begin
                        tgt   <= sel_reg;
                        req_a <= 1'b0;
                        req_b <= 1'b0;
                        tmr   <= 5'd0;
                        state <= S_WOFF;
                    end
                end
                S_WOFF: begin   // wait for the old clock to be off before requesting the new one
                    if (tmr != 5'd31) tmr <= tmr + 5'd1;
                    if (tmr >= 5'd3 && (tgt || !b_ack)) begin
                        req_a <= ~tgt;
                        req_b <= tgt;
                        state <= S_WON;
                    end
                end
                S_WON: begin    // wait until the muxed clock samples the new request
                    if (tmr != 5'd31) tmr <= tmr + 5'd1;
                    if (tgt ? b_on : a_on) state <= S_HOLD;
                end
                S_HOLD: begin   // minimum switch length (not after configuration), then complete
                    if (tmr != 5'd31) tmr <= tmr + 5'd1;
                    if (tmr >= 5'd15 || is_init) begin
                        active  <= tgt;
                        is_init <= 1'b0;
                        if (!is_init) swc <= swc + 32'd1;
                        state   <= S_IDLE;
                    end
                end
                default: state <= S_IDLE;
            endcase
        end
    end

    assign led            = {switching, active};
    assign sfp_tx_disable = 1'b1;
endmodule
