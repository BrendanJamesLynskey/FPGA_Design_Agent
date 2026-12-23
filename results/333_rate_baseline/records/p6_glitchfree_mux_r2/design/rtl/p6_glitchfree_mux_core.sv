// Register core of p6_glitchfree_mux. Reset model: reprogram (initial values at configuration); the
// internal power-on `rst` from the top (not a pin) also returns the clk-domain control registers to the
// same values, so a restart of the bus in a running design starts clean.
// Clock A = clk (register bus, control, gate counter); clock B = gt_refclk (undivided, B_DIV = 1);
// mux_clk = BUFGCTRL (configured as BUFGMUX_CTRL) of the two: S0 is a clk register, S1 a gt_refclk register.
module p6_glitchfree_mux_core #(
    parameter logic [3:0]  B_DIV            = 4'd1,
    parameter logic [31:0] GATE_LEN_DEFAULT = 32'd25000000,
    parameter logic [31:0] DESIGN_ID        = 32'h20960001
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        gt_refclk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    // mux_clk edges to wait after the selection moves before ACTIVE_SEL follows. The old clock can supply
    // at most about 8 edges while a B-to-A switch completes (A low phase 20 ns, B period 6.4 ns, plus the
    // skew between the two select paths), so the 12th edge is always on the new clock.
    localparam logic [3:0] SWITCH_EDGES = 4'd12;

    assign sfp_tx_disable = 1'b1;

    // constants for the clock mux control pins
    localparam logic TIE_HI = 1'b1;
    localparam logic TIE_LO = 1'b0;

    // ---------------- clk domain registers ----------------
    logic [31:0] scratch    = 32'h0;
    logic        sel        = 1'b0;
    logic [31:0] gate_len   = GATE_LEN_DEFAULT;
    logic        busy       = 1'b0;
    logic        done       = 1'b0;
    logic [31:0] rem        = 32'h0;
    logic [31:0] start_cnt  = 32'h0;
    logic [31:0] freq_count = 32'h0;
    logic [31:0] mux_count  = 32'h0;
    logic [31:0] sw_cnt     = 32'h0;
    logic        active_q   = 1'b0;
    logic [31:0] build_q    = 32'h0;
    logic        s0_a       = 1'b1;   // BUFGCTRL S0 (clock A selected), clk register

    // ---------------- mux domain ----------------
    logic        sel_m;
    logic        sel_r     = 1'b0;
    logic        active_m  = 1'b0;
    logic [3:0]  wcnt      = 4'd0;
    logic        mux_clk;
    logic [31:0] bin_cnt;
    logic [31:0] err_cnt;

    // gt_refclk domain copy of SEL, the register that drives S1
    logic        sel_g;
    logic        s1_b = 1'b0;

    // crossings (clk <-> mux_clk)
    logic        active_s;
    logic [31:0] cnt_clk;
    logic [31:0] err_clk;

    // Each synchroniser has its own source register (SRC_INPUT_REG), so SEL does not fan out across clocks.
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1)) u_sel_x (
        .src_clk(clk), .src_in(sel), .dest_clk(mux_clk), .dest_out(sel_m));

    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1)) u_selb_x (
        .src_clk(clk), .src_in(sel), .dest_clk(gt_refclk), .dest_out(sel_g));

    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1)) u_act_x (
        .src_clk(mux_clk), .src_in(active_m), .dest_clk(clk), .dest_out(active_s));

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_cnt_x (
        .src_clk(mux_clk), .src_in_bin(bin_cnt), .dest_clk(clk), .dest_out_bin(cnt_clk));

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_err_x (
        .src_clk(mux_clk), .src_in_bin(err_cnt), .dest_clk(clk), .dest_out_bin(err_clk));

    // Glitch-free clock mux: BUFGCTRL wired as BUFGMUX_CTRL (S0 = ~SEL, S1 = SEL, CE tied 1), but with
    // each select driven by a register on the clock it belongs to (S0 on clk, S1 on gt_refclk), so no
    // select pin is a clock crossing. The primitive switches at the safe point of each clock.
    // S0 is 1 from configuration (s0_a initial value), so clock A is selected at start-up.
    always_ff @(posedge clk) begin
        s0_a <= ~sel;
    end
    always_ff @(posedge gt_refclk) begin
        s1_b <= sel_g;
    end

    BUFGCTRL u_clkmux (.I0(clk), .I1(gt_refclk), .S0(s0_a), .S1(s1_b), .CE0(TIE_HI), .CE1(TIE_HI), .IGNORE0(TIE_LO), .IGNORE1(TIE_LO), .O(mux_clk));

    p6_mux_checker u_chk (.mux_clk(mux_clk), .bin_cnt(bin_cnt), .err_cnt(err_cnt));

    // ACTIVE_SEL follows the selection after SWITCH_EDGES mux_clk edges (the mux is then on the new clock).
    // A selection that reverts before that never became active and is not counted as a switch.
    always_ff @(posedge mux_clk) begin
        sel_r <= sel_m;
        if (sel_r == active_m) wcnt <= 4'd0;
        else if (wcnt == SWITCH_EDGES - 4'd1) begin
            active_m <= sel_r;
            wcnt     <= 4'd0;
        end else wcnt <= wcnt + 4'd1;
    end

    // BUILD: USR_ACCESS word of the bitstream. It is constant after configuration; it crosses from the
    // configuration clock into clk through a synchroniser (SRC_INPUT_REG 0: the source clock port is not
    // used by the macro, clk is wired there only so the port has a declared clock). DATAVALID crosses
    // with the word and qualifies it. Static: the word never changes while the design runs.
    logic [31:0] usr_data;
    logic        usr_valid;
    logic [32:0] usr_sync;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .DATAVALID(usr_valid));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0),
                           .WIDTH(33)) u_usr_x (
        .src_clk(clk), .src_in({usr_valid, usr_data}), .dest_clk(clk), .dest_out(usr_sync));

    // ---------------- register bus ----------------
    logic [31:0] rd_val;
    always_comb begin
        case (h_addr)
            12'h000: rd_val = DESIGN_ID;
            12'h004: rd_val = build_q;
            12'h008: rd_val = scratch;
            12'h010: rd_val = {31'b0, sel};
            12'h014: rd_val = {30'b0, active_q, (sel != active_q)};
            12'h018: rd_val = {28'b0, B_DIV};
            12'h01C: rd_val = gate_len;
            12'h020: rd_val = 32'h0;
            12'h024: rd_val = {30'b0, done, busy};
            12'h028: rd_val = freq_count;
            12'h02C: rd_val = err_clk;
            12'h030: rd_val = mux_count;
            12'h034: rd_val = sw_cnt;
            default: rd_val = 32'h0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (usr_sync[32]) build_q <= usr_sync[31:0];

        // read: data shows one clock after h_re and holds until the next h_re
        if (h_re) h_rdata <= rd_val;

        active_q <= active_s;

        if (rst) begin
            scratch    <= 32'h0;
            sel        <= 1'b0;
            gate_len   <= GATE_LEN_DEFAULT;
            busy       <= 1'b0;
            done       <= 1'b0;
            freq_count <= 32'h0;
            mux_count  <= 32'h0;
            sw_cnt     <= 32'h0;
        end else begin
            // one count per real change of ACTIVE_SEL
            if (active_s != active_q) sw_cnt <= sw_cnt + 32'd1;

            // frequency gate: GATE_LEN clk cycles; mux_clk edges counted as the difference of the crossed counter
            if (busy) begin
                if (rem <= 32'd1) begin
                    busy       <= 1'b0;
                    done       <= 1'b1;
                    freq_count <= cnt_clk - start_cnt;
                end else rem <= rem - 32'd1;
            end

            // writes take effect the clock after h_we; unmapped addresses ignore writes
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch  <= h_wdata;
                    12'h010: sel      <= h_wdata[0];
                    12'h01C: gate_len <= h_wdata;
                    12'h020: begin
                        // START (self-clearing: no state); ignored while BUSY
                        if (h_wdata[0] && !busy) begin
                            busy      <= 1'b1;
                            done      <= 1'b0;
                            rem       <= gate_len;
                            start_cnt <= cnt_clk;
                        end
                    end
                    12'h038: mux_count <= cnt_clk;
                    default: ;
                endcase
            end
        end
    end

    initial h_rdata = 32'h0;

    assign led = {(err_clk != 32'h0), active_q};
endmodule
