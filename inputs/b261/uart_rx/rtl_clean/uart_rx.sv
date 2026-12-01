// 8N1 UART receiver. See spec.md for the behaviour.
module uart_rx #(
    parameter int CLKS_PER_BIT = 16
) (
    input  logic       clk,
    input  logic       rst,
    input  logic       rx,
    output logic [7:0] data,
    output logic       valid,
    output logic       frame_err
);
    localparam int HALF = CLKS_PER_BIT / 2;
    typedef enum logic [1:0] {IDLE, START, DATA, STOP} state_t;

    state_t                           state;
    logic                             rx_m, rx_s;
    logic [$clog2(CLKS_PER_BIT)-1:0]  cnt;
    logic [2:0]                       bit_idx;
    logic [7:0]                       shreg;

    always_ff @(posedge clk) begin
        if (rst) begin
            rx_m      <= 1'b1;
            rx_s      <= 1'b1;
            state     <= IDLE;
            cnt       <= '0;
            bit_idx   <= '0;
            shreg     <= '0;
            data      <= 8'h00;
            valid     <= 1'b0;
            frame_err <= 1'b0;
        end else begin
            rx_m      <= rx;
            rx_s      <= rx_m;
            valid     <= 1'b0;
            frame_err <= 1'b0;
            case (state)
                IDLE: begin
                    cnt     <= '0;
                    bit_idx <= '0;
                    if (!rx_s) state <= START;
                end
                START: begin
                    if (cnt == HALF - 1) begin
                        cnt <= '0;
                        if (rx_s) state <= IDLE;  // glitch: the line is high again at the centre of the start bit
                        else      state <= DATA;
                    end else cnt <= cnt + 1'b1;
                end
                DATA: begin
                    if (cnt == CLKS_PER_BIT - 1) begin
                        cnt     <= '0;
                        shreg   <= {rx_s, shreg[7:1]};
                        bit_idx <= bit_idx + 1'b1;
                        if (bit_idx == 3'd7) state <= STOP;
                    end else cnt <= cnt + 1'b1;
                end
                STOP: begin
                    if (cnt == CLKS_PER_BIT - 1) begin
                        cnt   <= '0;
                        state <= IDLE;
                        if (rx_s) begin
                            data  <= shreg;
                            valid <= 1'b1;
                        end else begin
                            frame_err <= 1'b1;
                        end
                    end else cnt <= cnt + 1'b1;
                end
            endcase
        end
    end
endmodule
