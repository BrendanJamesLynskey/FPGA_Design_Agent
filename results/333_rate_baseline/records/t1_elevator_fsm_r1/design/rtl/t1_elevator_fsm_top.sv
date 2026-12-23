// Four-floor lift controller with the UART test shell.
// Readings chosen where the spec leaves two (all match model.py):
//  * a clear (door opens / door open at that floor) wins over a same-clock set of the same call;
//  * a shell PENDING write and a switch edge in one clock both set (OR);
//  * a call is looked at only on the next arrival or idle decision (latched at any time).
module t1_elevator_fsm_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 1000000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          FLOOR_CYCLES   = 150000000,
    parameter int          DOOR_CYCLES    = 200000000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    localparam logic [1:0]  S_IDLE = 2'd0, S_MOVING = 2'd1, S_DOOR = 2'd2;
    localparam logic [27:0] F_M1 = 28'(FLOOR_CYCLES - 1);
    localparam logic [27:0] D_M1 = 28'(DOOR_CYCLES - 1);

    wire clk = CLK100MHZ;

    // ---------------- reset: asynchronous assert, synchronous release, active high inside
    logic rst_n_s;
    logic rst;
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst_sync (
        .dest_arst(rst_n_s), .dest_clk(clk), .src_arst(CPU_RESETN)
    );
    assign rst = ~rst_n_s;

    // ---------------- input synchronisers
    logic [3:0] sw_s;
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(4)
    ) u_sw_sync (
        .dest_out(sw_s), .dest_clk(clk), .src_clk(1'b0), .src_in(SW[4:1])
    );
    logic rx_s;
    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)
    ) u_rx_sync (
        .dest_out(rx_s), .dest_clk(clk), .src_clk(1'b0), .src_in(UART_TXD_IN)
    );

    logic [3:0] sw_prev;
    logic [3:0] edge_pulse;
    assign edge_pulse = sw_s & ~sw_prev;

    // ---------------- shell
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h454C4556), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(clk), .rst(rst), .uart_rx(rx_s), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata)
    );

    // ---------------- lift state
    logic [1:0]  floor, state;
    logic        dir;            // 0 up, 1 down
    logic [3:0]  pending;
    logic [15:0] moves;
    logic [27:0] cnt;

    logic [3:0] shell_set;
    assign shell_set = (win_wr && win_addr == 7'd2) ? win_wdata[3:0] : 4'h0;

    logic [3:0] above, below, cur_bit, bit_n, above_n, below_n, clr;
    logic [1:0] floor_n;
    logic       further, opposite, further_n, opposite_n;

    always_comb begin
        above   = 4'hE << floor;
        below   = ~(4'hF << floor);
        cur_bit = 4'h1 << floor;
        floor_n = dir ? floor - 2'd1 : floor + 2'd1;
        bit_n   = 4'h1 << floor_n;
        above_n = 4'hE << floor_n;
        below_n = ~(4'hF << floor_n);
        further    = dir ? |(pending & below)   : |(pending & above);
        opposite   = dir ? |(pending & above)   : |(pending & below);
        further_n  = dir ? |(pending & below_n) : |(pending & above_n);
        opposite_n = dir ? |(pending & above_n) : |(pending & below_n);
        clr = 4'h0;
        case (state)
            S_IDLE:   clr = cur_bit & pending;
            S_MOVING: clr = (cnt == F_M1) ? (bit_n & pending) : 4'h0;
            S_DOOR:   clr = cur_bit;
            default:  clr = 4'h0;
        endcase
    end

    always_ff @(posedge clk) begin
        sw_prev <= sw_s;
        if (rst) begin
            sw_prev <= 4'h0;
            floor   <= 2'd0;
            dir     <= 1'b0;
            pending <= 4'h0;
            state   <= S_IDLE;
            moves   <= 16'h0;
            cnt     <= 28'h0;
        end else begin
            pending <= (pending | edge_pulse | shell_set) & ~clr;
            case (state)
                S_IDLE: begin
                    cnt <= 28'h0;
                    if ((pending & cur_bit) != 4'h0) begin
                        state <= S_DOOR;
                    end else if (further) begin
                        state <= S_MOVING;
                    end else if (opposite) begin
                        dir   <= ~dir;
                        state <= S_MOVING;
                    end
                end
                S_MOVING: begin
                    if (cnt == F_M1) begin
                        cnt   <= 28'h0;
                        floor <= floor_n;
                        moves <= moves + 16'h1;
                        if ((pending & bit_n) != 4'h0) begin
                            state <= S_DOOR;
                        end else if (further_n) begin
                            state <= S_MOVING;
                        end else if (opposite_n) begin
                            dir   <= ~dir;
                            state <= S_MOVING;
                        end else begin
                            state <= S_IDLE;
                        end
                    end else begin
                        cnt <= cnt + 28'h1;
                    end
                end
                S_DOOR: begin
                    if (cnt == D_M1) begin
                        cnt   <= 28'h0;
                        state <= S_IDLE;
                    end else begin
                        cnt <= cnt + 28'h1;
                    end
                end
                default: state <= S_IDLE;
            endcase
        end
    end

    // ---------------- shell window read (data due one cycle after win_rd)
    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= 32'h0;
        end else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {30'h0, floor};
                7'd1:    win_rdata <= {31'h0, dir};
                7'd2:    win_rdata <= {28'h0, pending};
                7'd3:    win_rdata <= {30'h0, state};
                7'd4:    win_rdata <= {16'h0, moves};
                default: win_rdata <= 32'h0;
            endcase
        end
    end

    // ---------------- LEDs; held at the reset picture (floor 0) the moment reset asserts
    logic [15:0] led_run;
    always_comb begin
        led_run        = 16'h0;
        led_run[3:0]   = 4'h1 << floor;
        led_run[7:4]   = pending;
        led_run[14]    = (state == S_MOVING);
        led_run[15]    = (state == S_DOOR);
        LED            = rst ? 16'h0001 : led_run;
    end

    wire unused_ok = &{1'b0, SW[0], SW[15:5], win_wdata[31:4]};
endmodule
