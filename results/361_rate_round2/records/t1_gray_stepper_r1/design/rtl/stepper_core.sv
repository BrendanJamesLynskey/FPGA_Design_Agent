// stepper_core.sv: BIN counter, STEPS, AUTO, RATE and the shell register decode.
// Reading chosen where the spec is silent: a shell write to BIN in the same clock as a
// step wins over the step for BIN, and STEPS still counts that step.
module stepper_core #(
    parameter int TICK_CYCLES = 100000
) (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic        press,      // accepted button step
    input  logic        dir_down,   // synchronised SW[15]
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,
    output logic [15:0] led
);
    logic [9:0]  bin;
    logic [15:0] steps, rate;
    logic        auto_en;
    logic        tick, step;
    logic [9:0]  bin_wdata;

    auto_timer #(.TICK_CYCLES(TICK_CYCLES), .RATE_RESET(250)) u_timer (
        .clk(clk), .rst(rst), .en(auto_en && (rate != 16'd0)), .rate(rate), .tick(tick));

    assign step = press | tick;

    // wdata[31:16] is not stored by any register; folded in as a constant 0 so the bus is fully referenced.
    assign bin_wdata = win_wdata[9:0] | {10{1'b0 & (|win_wdata[31:16])}};

    always_ff @(posedge clk) begin
        if (rst) begin
            bin     <= '0;
            steps   <= '0;
            auto_en <= 1'b0;
            rate    <= 16'd250;
        end else begin
            if (win_wr && win_addr == 7'd1)      bin <= bin_wdata;
            else if (step)                       bin <= dir_down ? bin - 10'd1 : bin + 10'd1;
            if (step)                            steps <= steps + 16'd1;
            if (win_wr && win_addr == 7'd2)      auto_en <= win_wdata[0];
            if (win_wr && win_addr == 7'd3)      rate <= win_wdata[15:0];
        end
    end

    always_ff @(posedge clk) begin
        if (rst) win_rdata <= '0;
        else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {22'd0, bin ^ (bin >> 1)};
                7'd1:    win_rdata <= {22'd0, bin};
                7'd2:    win_rdata <= {23'd0, dir_down, 7'd0, auto_en};
                7'd3:    win_rdata <= {16'd0, rate};
                7'd4:    win_rdata <= {16'd0, steps};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    assign led = {auto_en, 5'd0, bin ^ (bin >> 1)};
endmodule
