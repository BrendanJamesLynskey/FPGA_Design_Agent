// t1_bcd_updown_top: decimal up/down counter 0..9999, selectable step, display, shell.
module t1_bcd_updown_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 0,     // shell link only; 0 = no limit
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
    output logic [7:0]  AN,
    output logic        CA,
    output logic        CB,
    output logic        CC,
    output logic        CD,
    output logic        CE,
    output logic        CF,
    output logic        CG,
    output logic        DP,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // ---- reset: async assert, sync release; active high inside ----
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst (.dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_s;

    // ---- input synchronisers (SW[15:3], SW[0] are ignored) ----
    logic [3:0] in_s;
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(4)
    ) u_in (.src_clk(1'b0), .src_in({BTNU, BTND, SW[2:1]}), .dest_clk(CLK100MHZ), .dest_out(in_s));

    logic       up_s, dn_s;
    logic [1:0] sw_s;
    assign up_s = in_s[3];
    assign dn_s = in_s[2];
    assign sw_s = in_s[1:0];

    logic up_p, dn_p;
    debounce_press #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb_up (
        .clk(CLK100MHZ), .rst(rst), .d(up_s), .press(up_p));
    debounce_press #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb_dn (
        .clk(CLK100MHZ), .rst(rst), .d(dn_s), .press(dn_p));

    // ---- step ----
    logic [3:0] step;
    always_comb begin
        case (sw_s)
            2'b00:   step = 4'd1;
            2'b01:   step = 4'd2;
            2'b10:   step = 4'd5;
            default: step = 4'd10;
        endcase
    end

    // ---- shell ----
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    // TIMEOUT_CYCLES = 0 means "wait without limit"; the shell cannot take 0, so it gets
    // 2^30 clocks (about 10 s), which is no limit in practice.
    localparam int SHELL_TIMEOUT = (TIMEOUT_CYCLES == 0) ? (1 << 30) : TIMEOUT_CYCLES;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(SHELL_TIMEOUT),
        .DESIGN_ID(32'h42434455), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---- counter core ----
    logic [13:0] count;
    logic [7:0]  wraps;
    logic [15:0] bcd;
    logic [14:0] sum;
    logic [13:0] dif;
    logic        wr_count, wr_wraps;

    assign sum      = {1'b0, count} + {11'd0, step};
    assign dif      = 14'(15'd10000 + {1'b0, count} - {11'd0, step});
    assign wr_count = win_wr && (win_addr == 7'd0);
    assign wr_wraps = win_wr && (win_addr == 7'd2);

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            count <= 14'd0;
            wraps <= 8'd0;
        end else begin
            // Reading chosen: a shell write in the same clock as an accepted press wins
            // (count replaced / wraps cleared, press dropped).
            if (wr_count) begin
                if (win_wdata < 32'd10000) count <= win_wdata[13:0];
            end else if (up_p && !dn_p) begin
                if (sum >= 15'd10000) begin
                    count <= 14'(sum - 15'd10000);
                    wraps <= wraps + 8'd1;
                end else begin
                    count <= sum[13:0];
                end
            end else if (dn_p && !up_p) begin
                if ({1'b0, count} < {11'd0, step}) begin
                    count <= dif;
                    wraps <= wraps + 8'd1;
                end else begin
                    count <= count - {10'd0, step};
                end
            end
            if (wr_wraps) wraps <= 8'd0;
        end
    end

    bcd_conv u_bcd (.clk(CLK100MHZ), .rst(rst), .bin(count), .bcd(bcd));

    // ---- window read, registered (data due one cycle after win_rd) ----
    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {18'd0, count};
                7'd1:    win_rdata <= {16'd0, bcd};
                7'd2:    win_rdata <= {24'd0, wraps};
                7'd3:    win_rdata <= {28'd0, step};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    // ---- LEDs and display ----
    // The reset asserts at once (spec): rst is the output of the asynchronously cleared
    // synchroniser, so the LEDs are held at 0 from the moment the button goes down, before
    // any clock edge has cleared the count register.
    assign LED = rst ? 16'd0 : {2'b00, count};

    logic [6:0] seg_n;
    display_mux #(.REFRESH_BITS(REFRESH_BITS)) u_disp (
        .clk(CLK100MHZ), .rst(rst), .restart(wr_count), .bcd(bcd), .an(AN),
        .seg_n(seg_n), .dp_n(DP));
    assign {CG, CF, CE, CD, CC, CB, CA} = seg_n;

    // SW[15:3] and SW[0] are not used
    logic unused_sw;
    assign unused_sw = &{1'b0, SW[15:3], SW[0]};
endmodule
