// UART receiver 8N1. CLKS_PER_BIT even, >= 4.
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
  localparam int CW = (CLKS_PER_BIT > 1) ? $clog2(CLKS_PER_BIT) : 1;
  localparam logic [CW-1:0] FULL_M1 = CW'(CLKS_PER_BIT - 1);
  localparam logic [CW-1:0] HALF_M1 = CW'(CLKS_PER_BIT / 2 - 1);

  typedef enum logic [1:0] {S_IDLE, S_START, S_DATA, S_STOP} state_t;
  state_t state;

  logic       sync1, sync2, prev;  // 2-flop synchroniser + previous value for edge detect
  logic [CW-1:0] cnt;
  logic [2:0] idx;
  logic [7:0] shreg;

  always_ff @(posedge clk) begin
    if (rst) begin
      sync1     <= 1'b1;
      sync2     <= 1'b1;
      prev      <= 1'b1;
      state     <= S_IDLE;
      cnt       <= '0;
      idx       <= 3'd0;
      shreg     <= 8'h00;
      data      <= 8'h00;
      valid     <= 1'b0;
      frame_err <= 1'b0;
    end else begin
      sync1     <= rx;
      sync2     <= sync1;
      prev      <= sync2;
      valid     <= 1'b0;
      frame_err <= 1'b0;
      case (state)
        S_IDLE: begin
          cnt <= '0;
          idx <= 3'd0;
          if (prev && !sync2) state <= S_START;  // falling edge
        end
        S_START: begin
          if (cnt == HALF_M1) begin
            cnt <= '0;
            // high at start centre: glitch, back to idle with no output
            state <= sync2 ? S_IDLE : S_DATA;
          end else cnt <= cnt + 1'b1;
        end
        S_DATA: begin
          if (cnt == FULL_M1) begin
            cnt   <= '0;
            shreg <= {sync2, shreg[7:1]};  // LSB first
            idx   <= idx + 3'd1;
            if (idx == 3'd7) state <= S_STOP;
          end else cnt <= cnt + 1'b1;
        end
        S_STOP: begin
          if (cnt == FULL_M1) begin
            cnt   <= '0;
            state <= S_IDLE;  // idle after stop centre
            if (sync2) begin
              valid <= 1'b1;
              data  <= shreg;
            end else frame_err <= 1'b1;
          end else cnt <= cnt + 1'b1;
        end
        default: state <= S_IDLE;
      endcase
    end
  end
endmodule
