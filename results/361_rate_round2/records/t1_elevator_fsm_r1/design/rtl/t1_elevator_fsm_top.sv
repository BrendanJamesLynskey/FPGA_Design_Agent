// t1_elevator_fsm_top: four-floor lift controller on the Nexys A7-100T with the UART test shell.
// TIMEOUT_CYCLES belongs to the shell only. The spec lists 0, but the shell cannot elaborate with 0
// (its counter width is derived from it), so the default is the shell's own 100000 (1 ms).
module t1_elevator_fsm_top #(
    parameter int          FLOOR_CYCLES   = 150000000,
    parameter int          DOOR_CYCLES    = 200000000,
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    localparam logic [31:0] DESIGN_ID_ELEV = 32'h454C4556;  // "ELEV"

    logic       rst_n_s, rst;
    logic [3:0] sw_s;
    logic [1:0] floor, state;
    logic       dir;
    logic [3:0] pending;
    logic [15:0] moves;

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    // CPU_RESETN: asynchronous assert, synchronous release (2 flops); active high inside.
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst_sync (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN)
    );
    assign rst = ~rst_n_s;

    // Call switches SW[4:1]: 2-flop synchroniser
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(4)
    ) u_sw_sync (
        .dest_out(sw_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(SW[4:1])
    );

    elevator_ctrl #(
        .FLOOR_CYCLES(FLOOR_CYCLES), .DOOR_CYCLES(DOOR_CYCLES)
    ) u_ctrl (
        .clk(CLK100MHZ), .rst(rst), .sw_s(sw_s),
        .wr_en(win_wr && (win_addr == 7'd2)), .wr_bits(win_wdata[3:0]),
        .floor(floor), .dir(dir), .pending(pending), .state(state), .moves(moves)
    );

    // Read data, registered: valid the clock after win_rd. Offsets 5..0x7F read 0.
    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {30'd0, floor};
                7'd1:    win_rdata <= {31'd0, dir};
                7'd2:    win_rdata <= {28'd0, pending};
                7'd3:    win_rdata <= {30'd0, state};
                7'd4:    win_rdata <= {16'd0, moves};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(DESIGN_ID_ELEV), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata)
    );

    // LEDs: reset forces the reset pattern at once (the asynchronous assert reaches rst without a clock).
    logic [3:0] floor_oh;
    always_comb begin
        floor_oh = 4'b0001 << floor;
    end
    assign LED = rst ? 16'h0001 : {(state == 2'd2), (state == 2'd1), 6'd0, pending, floor_oh};

    // Bits deliberately not used: SW[15:5] and SW[0] (not call switches), win_wdata[31:4].
    logic unused_ok;
    assign unused_ok = &{1'b0, SW[15:5], SW[0], win_wdata[31:4], dir};
endmodule
