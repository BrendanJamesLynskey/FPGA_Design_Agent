// Gray-code stepper on the LEDs, with the UART test shell register window.
module t1_gray_stepper_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNU,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // ---------------- reset: async assert, 2-flop synchronised release, active high inside
    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_sync (
        .dest_arst(rst), .dest_clk(CLK100MHZ), .src_arst(~CPU_RESETN));

    // ---------------- input synchronisers
    logic btn_s, dir_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_btn_sync (
        .dest_out(btn_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(BTNU));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_dir_sync (
        .dest_out(dir_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(SW[15]));

    // ---------------- shell
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata;
    logic [31:0] win_rdata;
    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                 .DESIGN_ID(32'h47524159), .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---------------- debounce: level must differ from the stable value for DEBOUNCE_CYCLES clocks
    logic        stable;
    logic [31:0] dcnt;
    logic        press;
    always_comb press = (btn_s != stable) && btn_s && (dcnt + 32'd1 >= 32'(DEBOUNCE_CYCLES));
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            stable <= 1'b0;
            dcnt   <= 32'd0;
        end else if (btn_s != stable) begin
            if (dcnt + 32'd1 >= 32'(DEBOUNCE_CYCLES)) begin
                stable <= btn_s;
                dcnt   <= 32'd0;
            end else begin
                dcnt <= dcnt + 32'd1;
            end
        end else begin
            dcnt <= 32'd0;
        end
    end

    // ---------------- registers and automatic timer
    logic [9:0]  bin_q;
    logic        auto_q;
    logic [15:0] rate_q, steps_q;
    logic [31:0] tick_cnt;
    logic [15:0] rate_cnt;
    logic        auto_step;
    logic [1:0]  pend;

    logic wr_bin, wr_ctrl, wr_rate;
    always_comb begin
        wr_bin  = win_wr && (win_addr == 7'd1);
        wr_ctrl = win_wr && (win_addr == 7'd2);
        wr_rate = win_wr && (win_addr == 7'd3);
    end

    // auto step on the TICK_CYCLES wrap of the RATE-th tick; restarted by a CTRL or RATE write only
    always_comb auto_step = auto_q && (rate_q != 16'd0) && !wr_ctrl && !wr_rate
                            && (tick_cnt + 32'd1 >= 32'(TICK_CYCLES))
                            && ({16'd0, rate_cnt} + 32'd1 >= {16'd0, rate_q});

    always_ff @(posedge CLK100MHZ) begin
        if (rst || wr_ctrl || wr_rate) begin
            tick_cnt <= 32'd0;
            rate_cnt <= 16'd0;
        end else if (!auto_q || rate_q == 16'd0) begin
            tick_cnt <= 32'd0;
            rate_cnt <= 16'd0;
        end else if (tick_cnt + 32'd1 >= 32'(TICK_CYCLES)) begin
            tick_cnt <= 32'd0;
            rate_cnt <= auto_step ? 16'd0 : rate_cnt + 16'd1;
        end else begin
            tick_cnt <= tick_cnt + 32'd1;
        end
    end

    // step requests: a press, an auto step and queued ones; one step per clock, rest queued.
    // Reading chosen: a press and an auto step on one clock are two successive steps (second one a clock later).
    logic [2:0] nreq;
    logic       do_step;
    always_comb begin
        nreq    = {2'b00, auto_step} + {2'b00, press} + {1'b0, pend};
        do_step = (nreq != 3'd0);
    end

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            bin_q   <= 10'd0;
            steps_q <= 16'd0;
            auto_q  <= 1'b0;
            rate_q  <= 16'd250;
            pend    <= 2'd0;
        end else begin
            if (do_step) begin
                bin_q   <= dir_s ? bin_q - 10'd1 : bin_q + 10'd1;
                steps_q <= steps_q + 16'd1;
                pend    <= (nreq > 3'd3) ? 2'd3 : 2'(nreq - 3'd1);
            end
            // A shell write to BIN wins over a step on the same clock (STEPS is unchanged by the write).
            if (wr_bin) bin_q <= win_wdata[9:0];
            if (wr_ctrl) auto_q <= win_wdata[0];
            if (wr_rate) rate_q <= win_wdata[15:0];
        end
    end

    // ---------------- read data, valid one cycle after win_rd
    logic [9:0] gray;
    always_comb gray = bin_q ^ {1'b0, bin_q[9:1]};
    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {22'd0, gray};
                7'd1:    win_rdata <= {22'd0, bin_q};
                7'd2:    win_rdata <= {23'd0, dir_s, 7'd0, auto_q};
                7'd3:    win_rdata <= {16'd0, rate_q};
                7'd4:    win_rdata <= {16'd0, steps_q};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    // ---------------- LEDs; unused switches are folded into the constant-0 bits.
    // The synchroniser's reset output asserts with no clock edge, so masking the LEDs with it
    // makes them 0 at once when CPU_RESETN falls (REQ-21); the registers clear on the next clock.
    logic unused_sw;
    logic [15:0] led_int;
    always_comb unused_sw = |SW[14:0] || (|win_wdata[31:16]);
    always_comb led_int = {auto_q, 4'd0, unused_sw & 1'b0, gray};
    always_comb LED = rst ? 16'd0 : led_int;
endmodule
