// Electronic dice: 16-bit Galois LFSR, debounced BTNC roll, shell register window, mux display.
module t1_lfsr_dice_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          REFRESH_BITS    = 16
) (
    input  logic       CLK100MHZ,
    input  logic       CPU_RESETN,
    input  logic       BTNC,
    input  logic       UART_TXD_IN,
    output logic       UART_RXD_OUT,
    output logic [7:0] AN,
    output logic       CA,
    output logic       CB,
    output logic       CC,
    output logic       CD,
    output logic       CE,
    output logic       CF,
    output logic       CG,
    output logic       DP
);
    localparam int DW = $clog2(DEBOUNCE_CYCLES + 1);

    // ---------------- reset: async assert, sync release; active high inside ----------------
    logic rst_n_sync, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_sync;

    // ---------------- button synchroniser and debounce ----------------
    logic btn_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_btn (
        .dest_out(btn_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(BTNC));

    logic          dstate;
    logic [DW-1:0] dcnt;
    logic          press;   // accepted rising edge, one cycle
    assign press = (btn_s != dstate) && (dcnt == DW'(DEBOUNCE_CYCLES - 1)) && btn_s;

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            dstate <= 1'b0;
            dcnt   <= '0;
        end else if (btn_s == dstate) begin
            dcnt <= '0;
        end else if (dcnt == DW'(DEBOUNCE_CYCLES - 1)) begin
            dstate <= btn_s;
            dcnt   <= '0;
        end else begin
            dcnt <= dcnt + 1'b1;
        end
    end

    // ---------------- shell ----------------
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h44494345), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---------------- LFSR core ----------------
    logic [15:0] s, taps, seed, left, hist, rolls;
    logic [2:0]  roll;
    logic [15:0] s_next, s_step, wd;
    logic [2:0]  roll_new;
    assign wd     = win_wdata[15:0];
    assign s_next = (s >> 1) ^ (s[0] ? taps : 16'h0);
    assign s_step = (s_next == 16'h0) ? 16'h0001 : s_next;   // S never 0
    assign roll_new = 3'(s_step % 16'd6) + 3'd1;

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            s     <= 16'hACE1;
            taps  <= 16'hB400;
            seed  <= 16'hACE1;
            left  <= 16'h0;
            roll  <= 3'd0;
            hist  <= 16'h0;
            rolls <= 16'h0;
        end else if (win_wr && win_addr == 7'd1) begin
            // SEED write: load (0 -> 1) and end burst; a press in the same clock is lost
            seed <= wd;
            s    <= (wd == 16'h0) ? 16'h0001 : wd;
            left <= 16'h0;
        end else if (win_wr && win_addr == 7'd5) begin
            // STEP write replaces steps left; no step in this clock
            left <= wd;
        end else if (left != 16'h0) begin
            s    <= s_step;
            left <= left - 16'h1;      // press during burst is lost
        end else if (press) begin
            s     <= s_step;
            roll  <= roll_new;
            hist  <= {hist[11:0], 1'b0, roll_new};
            rolls <= rolls + 16'h1;
        end
        // TAPS write takes effect for the following step (applies in any non-reset clock)
        if (!rst && win_wr && win_addr == 7'd2) taps <= wd;
    end

    // ---------------- window read (data due the cycle after win_rd) ----------------
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            win_rdata <= 32'h0;
        end else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {16'h0, s};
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

    logic unused_ok;
    assign unused_ok = &{1'b0, win_wdata[31:16]};

    // ---------------- display ----------------
    logic [REFRESH_BITS+2:0] scan;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) scan <= '0;
        else     scan <= scan + 1'b1;
    end

    logic       lit;
    logic [6:0] seg;     // bit0 = a ... bit6 = g, 1 = lit
    assign lit = (scan[REFRESH_BITS+2:REFRESH_BITS] == 3'd0) && (roll != 3'd0);

    always_comb begin
        case (roll)
            3'd1:    seg = 7'b0000110;
            3'd2:    seg = 7'b1011011;
            3'd3:    seg = 7'b1001111;
            3'd4:    seg = 7'b1100110;
            3'd5:    seg = 7'b1101101;
            3'd6:    seg = 7'b1111101;
            default: seg = 7'b0000000;
        endcase
    end

    logic [6:0] seg_n;
    assign seg_n = lit ? ~seg : 7'h7F;
    assign AN = lit ? 8'hFE : 8'hFF;
    assign CA = seg_n[0];
    assign CB = seg_n[1];
    assign CC = seg_n[2];
    assign CD = seg_n[3];
    assign CE = seg_n[4];
    assign CF = seg_n[5];
    assign CG = seg_n[6];
    assign DP = 1'b1;
endmodule
