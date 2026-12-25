// Decimal up/down counter with selectable step: board top with the UART test shell.
module t1_bcd_updown_top #(
    parameter int          CLKS_PER_BIT    = 868,      // shell only
    parameter int          TIMEOUT_CYCLES  = 100_000,  // shell only
    parameter logic [31:0] BUILD_STAMP     = 32'h0,    // shell only
    parameter int          DEBOUNCE_CYCLES = 1000000,  // design: 10 ms
    parameter int          REFRESH_BITS    = 17        // design: 2^17 clocks a digit
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNU,
    input  logic        BTND,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    output logic [7:0]  AN,
    output logic [7:0]  seg,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // ---------------- reset: xpm_cdc_async_rst asserts asynchronously at once and releases
    // on CLK100MHZ; inside the design it is rst, active high, used synchronously. It stays
    // asserted for at least two clocks, so even a sub-clock CPU_RESETN pulse clears every
    // register. The LED outputs are also forced to 0 while rst is high, so they clear at once.
    logic rst_n_s;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    wire rst = ~rst_n_s;

    // ---------------- input synchronisers
    logic btnu_s, btnd_s;
    logic [1:0] sw_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_u (
        .src_clk(1'b0), .src_in(BTNU), .dest_clk(CLK100MHZ), .dest_out(btnu_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_d (
        .src_clk(1'b0), .src_in(BTND), .dest_clk(CLK100MHZ), .dest_out(btnd_s));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(2)) u_sync_sw (
        .src_clk(1'b0), .src_in(SW[2:1]), .dest_clk(CLK100MHZ), .dest_out(sw_s));

    logic [3:0] step;
    always_comb begin
        case (sw_s)
            2'b00:   step = 4'd1;
            2'b01:   step = 4'd2;
            2'b10:   step = 4'd5;
            default: step = 4'd10;
        endcase
    end

    // ---------------- debounce
    logic up_rise, down_rise;
    t1_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb_u (
        .clk(CLK100MHZ), .rst(rst), .synced(btnu_s), .rise(up_rise));
    t1_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb_d (
        .clk(CLK100MHZ), .rst(rst), .synced(btnd_s), .rise(down_rise));

    // ---------------- shell window
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h42434455), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---------------- counter
    logic [13:0] count;
    logic [7:0]  wraps;
    t1_counter u_counter (
        .clk(CLK100MHZ), .rst(rst), .up(up_rise), .down(down_rise), .step(step),
        .wr_count(win_wr && (win_addr == 7'd0)), .wdata(win_wdata),
        .wr_wraps(win_wr && (win_addr == 7'd2)),
        .count(count), .wraps(wraps));

    logic [15:0] bcd;
    t1_bin2bcd u_bcd (.clk(CLK100MHZ), .rst(rst), .bin(count), .bcd(bcd));

    t1_display #(.REFRESH_BITS(REFRESH_BITS)) u_disp (
        .clk(CLK100MHZ), .rst(rst), .bcd(bcd), .an(AN), .seg(seg));

    // ---------------- register read (data valid the clock after win_rd)
    always_ff @(posedge CLK100MHZ) begin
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

    assign LED = {2'b00, count & {14{rst_n_s}}};

    wire unused_ok = &{1'b0, SW[15:3], SW[0]};
endmodule
