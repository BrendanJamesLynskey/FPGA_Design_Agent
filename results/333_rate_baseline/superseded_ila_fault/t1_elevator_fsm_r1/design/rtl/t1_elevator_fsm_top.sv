// Four-floor lift controller with the test shell. Behaviour follows model.py cycle for cycle.
// Readings chosen: a call (switch edge or shell write) for the floor whose door is open is dropped;
// a call arriving in the same clock is seen by the FSM in that clock (pending | new call).
module t1_elevator_fsm_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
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
    localparam logic [1:0] S_IDLE = 2'd0, S_MOVING = 2'd1, S_DOOR = 2'd2;
    localparam logic [27:0] FLOOR_LAST = 28'(FLOOR_CYCLES - 1);
    localparam logic [27:0] DOOR_LAST  = 28'(DOOR_CYCLES - 1);

    logic clk, rst, rstn_s;
    assign clk = CLK100MHZ;

    // Board reset button is asynchronous: asynchronous assert, synchronous release.
    // Two release flops (the XPM minimum) keep the release lag inside the bench's post-reset margin.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .src_arst(CPU_RESETN), .dest_clk(clk), .dest_arst(rstn_s));
    assign rst = ~rstn_s;   // the one inversion of the reset

    // ---------------- switch synchroniser and edge detect
    // sync2 (ASYNC_REG two-flop) instead of xpm_cdc_array_single: the flow's port false path
    // (known_post.xdc) fully overrides the XPM scoped false path (EXC-IGNORED).
    // Not reset: the synchroniser only follows the pins, so no edge is lost while reset releases.
    logic [3:0] sw_s, sw_d;
    sync2 #(.WIDTH(4)) u_sw_sync (
        .clk(clk), .rst(1'b0), .d(SW[4:1]), .q(sw_s));

    logic [3:0] sw_edge;
    assign sw_edge = sw_s & ~sw_d;

    // ---------------- shell
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                 .DESIGN_ID(32'h454C4556), .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(clk), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---------------- lift state
    logic [1:0]  state, floor;
    logic        dir;
    logic [3:0]  pending;
    logic [27:0] cnt;
    logic [15:0] moves;

    function automatic logic ahead(input logic [3:0] p, input logic [1:0] f, input logic d);
        logic [3:0] up_m, dn_m;
        case (f)
            2'd0:    begin up_m = 4'b1110; dn_m = 4'b0000; end
            2'd1:    begin up_m = 4'b1100; dn_m = 4'b0001; end
            2'd2:    begin up_m = 4'b1000; dn_m = 4'b0011; end
            default: begin up_m = 4'b0000; dn_m = 4'b0111; end
        endcase
        ahead = d ? (|(p & dn_m)) : (|(p & up_m));
    endfunction

    logic [3:0]  call_mask, pend_in, n_pending;
    logic [1:0]  n_state, n_floor;
    logic        n_dir;
    logic [27:0] n_cnt;
    logic [15:0] n_moves;

    always_comb begin
        call_mask = sw_edge;
        if (win_wr && win_addr == 7'd2) call_mask = call_mask | win_wdata[3:0];
        if (state == S_DOOR) call_mask = call_mask & ~(4'b0001 << floor);
        pend_in   = pending | call_mask;

        n_pending = pend_in;
        n_state   = state;
        n_floor   = floor;
        n_dir     = dir;
        n_cnt     = cnt;
        n_moves   = moves;
        case (state)
            S_IDLE: begin
                if (pend_in[floor]) begin
                    n_pending[floor] = 1'b0;
                    n_state = S_DOOR;
                    n_cnt   = 28'd0;
                end else if (pend_in != 4'd0) begin
                    if (!ahead(pend_in, floor, dir)) n_dir = ~dir;
                    n_state = S_MOVING;
                    n_cnt   = 28'd0;
                end
            end
            S_MOVING: begin
                if (cnt == FLOOR_LAST) begin
                    n_floor = dir ? floor - 2'd1 : floor + 2'd1;
                    n_moves = moves + 16'd1;
                    n_cnt   = 28'd0;
                    if (pend_in[n_floor]) begin
                        n_pending[n_floor] = 1'b0;
                        n_state = S_DOOR;
                    end else if (ahead(pend_in, n_floor, dir)) begin
                        n_state = S_MOVING;
                    end else if (ahead(pend_in, n_floor, ~dir)) begin
                        n_dir = ~dir;
                    end else begin
                        n_state = S_IDLE;
                    end
                end else begin
                    n_cnt = cnt + 28'd1;
                end
            end
            S_DOOR: begin
                if (cnt == DOOR_LAST) begin
                    n_state = S_IDLE;
                    n_cnt   = 28'd0;
                end else begin
                    n_cnt = cnt + 28'd1;
                end
            end
            default: n_state = S_IDLE;
        endcase
    end

    always_ff @(posedge clk) begin
        sw_d    <= sw_s;
        if (rst) begin
            state   <= S_IDLE;
            floor   <= 2'd0;
            dir     <= 1'b0;
            pending <= 4'd0;
            cnt     <= 28'd0;
            moves   <= 16'd0;
        end else begin
            state   <= n_state;
            floor   <= n_floor;
            dir     <= n_dir;
            pending <= n_pending;
            cnt     <= n_cnt;
            moves   <= n_moves;
        end
    end

    // ---------------- register window (read data due the cycle after win_rd)
    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= 32'd0;
        end else if (win_rd) begin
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

    // ---------------- LEDs
    logic [3:0] floor_oh;
    always_comb begin
        floor_oh = 4'b0001 << floor;
    end
    assign LED = {(state == S_DOOR), (state == S_MOVING), 6'd0, pending, floor_oh};

    logic unused_ok;
    assign unused_ok = &{1'b0, SW[15:5], SW[0], win_wdata[31:4]};
endmodule
