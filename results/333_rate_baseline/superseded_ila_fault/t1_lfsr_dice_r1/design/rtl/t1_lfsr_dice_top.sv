// Electronic dice: 16-bit Galois LFSR, debounced BTNC roll, digit 0 of the 7-segment display,
// UART register window through the test shell. One clock domain, CLK100MHZ.
module t1_lfsr_dice_top #(
    parameter int          CLKS_PER_BIT     = 868,
    parameter int          TIMEOUT_CYCLES   = 100000,
    parameter logic [31:0] BUILD_STAMP      = 32'h0,
    parameter int          DEBOUNCE_CYCLES  = 1000000,
    parameter int          REFRESH_BITS     = 17,
    parameter logic [15:0] LFSR_RESET_STATE = 16'hACE1,
    parameter logic [15:0] TAPS_RESET       = 16'hB400
) (
    input  logic       CLK100MHZ,
    input  logic       CPU_RESETN,
    input  logic       BTNC,
    output logic       CA,
    output logic       CB,
    output logic       CC,
    output logic       CD,
    output logic       CE,
    output logic       CF,
    output logic       CG,
    output logic       DP,
    output logic [7:0] AN,
    input  logic       UART_TXD_IN,
    output logic       UART_RXD_OUT
);
    localparam int CW = $clog2(DEBOUNCE_CYCLES) + 1;
    localparam logic [CW-1:0] DEB = CW'(DEBOUNCE_CYCLES);

    logic clk;
    assign clk = CLK100MHZ;

    // ---- reset: active-low async button -> synchronised, active high inside ----
    logic rst_n_sync, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_clk(clk), .src_arst(CPU_RESETN), .dest_arst(rst_n_sync));
    assign rst = ~rst_n_sync;

    // ---- button synchroniser, debounce, one pulse per press ----
    logic btn_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_btn_sync (
        .src_clk(clk), .src_in(BTNC), .dest_clk(clk), .dest_out(btn_s));

    logic [CW-1:0] db_cnt, db_nxt;
    logic          fired, pulse_r;
    assign db_nxt = db_cnt + CW'(1);

    always_ff @(posedge clk) begin
        pulse_r <= 1'b0;
        if (rst) begin
            db_cnt <= '0;
            fired  <= 1'b0;
        end else if (btn_s) begin
            if (!fired) begin
                db_cnt <= db_nxt;
                if (db_nxt >= DEB) begin
                    pulse_r <= 1'b1;
                    fired   <= 1'b1;
                end
            end
        end else begin
            db_cnt <= '0;
            fired  <= 1'b0;
        end
    end

    // ---- test shell window ----
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic [15:0] unused_wdata_hi;
    assign unused_wdata_hi = win_wdata[31:16];

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h44494345), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(clk), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---- LFSR core and registers ----
    logic [15:0] state, seed, taps, left, hist, rolls;
    logic [2:0]  roll;
    logic [15:0] nxt_raw, nxt;
    logic [2:0]  mod6;
    logic [2:0]  roll_nxt;

    assign nxt_raw  = {1'b0, state[15:1]} ^ (state[0] ? taps : 16'h0);
    assign nxt      = (nxt_raw == 16'h0) ? 16'h0001 : nxt_raw;   // never 0
    assign mod6     = 3'(nxt % 16'd6);
    assign roll_nxt = mod6 + 3'd1;

    logic wr_seed, wr_taps, wr_step;
    assign wr_seed = win_wr && (win_addr == 7'd1);
    assign wr_taps = win_wr && (win_addr == 7'd2);
    assign wr_step = win_wr && (win_addr == 7'd5);

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= LFSR_RESET_STATE;
            seed  <= LFSR_RESET_STATE;
            taps  <= TAPS_RESET;
            left  <= '0;
            roll  <= '0;
            hist  <= '0;
            rolls <= '0;
        end else begin
            if (wr_taps) taps <= win_wdata[15:0];
            // Reading chosen: a register write in the same clock as a roll pulse or burst step wins;
            // the pulse / step is dropped.
            if (wr_seed) begin
                seed  <= win_wdata[15:0];
                state <= (win_wdata[15:0] == 16'h0) ? 16'h0001 : win_wdata[15:0];
                left  <= '0;
            end else if (wr_step) begin
                left <= win_wdata[15:0];
            end else if (left != 16'h0) begin
                state <= nxt;
                left  <= left - 16'd1;
            end else if (pulse_r) begin
                state <= nxt;
                roll  <= roll_nxt;
                hist  <= {hist[11:0], 1'b0, roll_nxt};
                rolls <= rolls + 16'd1;
            end
        end
    end

    // ---- register read, valid the cycle after win_rd ----
    always_ff @(posedge clk) begin
        if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {16'h0, state};
                7'd1:    win_rdata <= {16'h0, seed};
                7'd2:    win_rdata <= {16'h0, taps};
                7'd3:    win_rdata <= {29'h0, roll};
                7'd4:    win_rdata <= {16'h0, hist};
                7'd5:    win_rdata <= {16'h0, left};
                7'd6:    win_rdata <= {16'h0, rolls};
                default: win_rdata <= 32'h0;
            endcase
        end
    end

    // ---- display: digit multiplexer, only digit 0 can light ----
    logic [REFRESH_BITS+2:0] disp_cnt;
    logic                    digit0, lit;
    logic [6:0]              seg;   // bit0 = a ... bit6 = g, 1 = lit

    always_ff @(posedge clk) begin
        if (rst) disp_cnt <= '0;
        else     disp_cnt <= disp_cnt + 1'b1;
    end

    assign digit0 = (disp_cnt[REFRESH_BITS +: 3] == 3'd0);
    assign lit    = digit0 && (roll >= 3'd1) && (roll <= 3'd6);

    always_comb begin
        case (roll)
            3'd1:    seg = 7'h06;
            3'd2:    seg = 7'h5B;
            3'd3:    seg = 7'h4F;
            3'd4:    seg = 7'h66;
            3'd5:    seg = 7'h6D;
            3'd6:    seg = 7'h7D;
            default: seg = 7'h00;
        endcase
    end

    assign {CG, CF, CE, CD, CC, CB, CA} = lit ? ~seg : 7'h7F;
    assign DP = 1'b1;
    assign AN = lit ? 8'hFE : 8'hFF;
endmodule
