// Decimal up/down counter (0..9999) with selectable step, 7-segment display and test shell window.
module t1_bcd_updown_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 100000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          REFRESH_BITS    = 17
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNU,
    input  logic        BTND,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    output logic        CA,
    output logic        CB,
    output logic        CC,
    output logic        CD,
    output logic        CE,
    output logic        CF,
    output logic        CG,
    output logic        DP,
    output logic [7:0]  AN,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    logic clk;
    assign clk = CLK100MHZ;

    // ---------------------------------------------------------------- reset
    logic rst_n_s;   // active low, asserts asynchronously, releases synchronously
    logic rst;       // active high inside the design
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst_sync (
        .dest_arst(rst_n_s), .dest_clk(clk), .src_arst(CPU_RESETN)
    );
    assign rst = ~rst_n_s;

    // ---------------------------------------------------------------- input synchronisers
    // SRC_INPUT_REG(1): the port is captured by a register first, so the XPM's own false
    // path on the first synchroniser stage is not totally overridden by the flow's
    // port-level false path (EXC-IGNORED).
    logic [3:0] in_s;   // {SW[2], SW[1], BTND, BTNU}
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1), .WIDTH(4)
    ) u_in_sync (
        .dest_out(in_s), .dest_clk(clk), .src_clk(clk), .src_in({SW[2:1], BTND, BTNU})
    );

    logic [1:0] sw_code;
    logic [3:0] step;
    assign sw_code = in_s[3:2];
    always_comb begin
        case (sw_code)
            2'd0:    step = 4'd1;
            2'd1:    step = 4'd2;
            2'd2:    step = 4'd5;
            default: step = 4'd10;
        endcase
    end

    // ---------------------------------------------------------------- debounce
    logic up_p, dn_p;
    bcd_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb_u (
        .clk(clk), .rst(rst), .din(in_s[0]), .pulse(up_p));
    bcd_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb_d (
        .clk(clk), .rst(rst), .din(in_s[1]), .pulse(dn_p));

    // ---------------------------------------------------------------- counter
    logic [13:0] count;
    logic [13:0] count_o;   // count as seen at the outputs: 0 at once while reset is asserted
    logic [7:0]  wraps;
    logic [14:0] sum;       // count + step
    logic [13:0] dif;       // count + 10000 - step (used only when count < step, so < 10000)
    logic [13:0] nxt;
    logic        nxt_wrap;
    logic        do_up, do_dn;

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    assign do_up = up_p & ~dn_p;   // simultaneous accepted presses cancel
    assign do_dn = dn_p & ~up_p;
    assign sum   = {1'b0, count} + {11'd0, step};
    assign dif   = 14'({1'b0, count} + 15'd10000 - {11'd0, step});

    always_comb begin
        nxt      = count;
        nxt_wrap = 1'b0;
        if (do_up) begin
            if (sum >= 15'd10000) begin
                nxt      = 14'(sum - 15'd10000);
                nxt_wrap = 1'b1;
            end else begin
                nxt = sum[13:0];
            end
        end else if (do_dn) begin
            if ({1'b0, count} >= {11'd0, step}) begin
                nxt = 14'({1'b0, count} - {11'd0, step});
            end else begin
                nxt      = dif;
                nxt_wrap = 1'b1;
            end
        end
    end

    logic wr_count, wr_wraps;
    assign wr_count = win_wr && (win_addr == 7'd0) && (win_wdata < 32'd10000);  // >= 10000 ignored
    assign wr_wraps = win_wr && (win_addr == 7'd2);

    // A shell write in the same clock as an accepted press wins (reading chosen: shell write has priority).
    always_ff @(posedge clk) begin
        if (rst) begin
            count <= '0;
            wraps <= '0;
        end else begin
            if (wr_count) begin
                count <= win_wdata[13:0];
            end else begin
                count <= nxt;
            end
            if (wr_wraps)                   wraps <= '0;
            else if (nxt_wrap && !wr_count) wraps <= wraps + 8'd1;
        end
    end

    // rst asserts asynchronously (xpm_cdc_async_rst), so the outputs go to 0 with no clock edge.
    assign count_o = rst ? 14'd0 : count;

    // ---------------------------------------------------------------- display
    logic [15:0] bcd;
    logic [6:0]  seg_n;
    logic [3:0]  an_n;
    bcd_display #(.REFRESH_BITS(REFRESH_BITS)) u_disp (
        .clk(clk), .count(count_o), .bcd(bcd), .seg_n(seg_n), .an_n(an_n));

    assign LED = {2'b00, count_o};
    assign {CA, CB, CC, CD, CE, CF, CG} = seg_n;
    assign DP = 1'b1;
    assign AN = {4'hF, an_n};

    // ---------------------------------------------------------------- shell window
    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= '0;
        end else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {18'd0, count};
                7'd1:    win_rdata <= {16'd0, bcd};
                7'd2:    win_rdata <= {24'd0, wraps};
                7'd3:    win_rdata <= {28'd0, step};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h42434455), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(clk), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic unused_ok;
    assign unused_ok = &{1'b0, SW[15:3], SW[0]};
endmodule
