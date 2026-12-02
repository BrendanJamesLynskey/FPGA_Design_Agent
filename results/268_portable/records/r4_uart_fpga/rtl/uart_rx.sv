// UART receiver 8N1. Single clock, synchronous active-high reset.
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
  localparam int CW   = $clog2(CLKS_PER_BIT) + 1;
  localparam int HALF = CLKS_PER_BIT / 2;

  typedef enum logic [1:0] {S_IDLE, S_START, S_DATA, S_STOP} state_t;

  logic rx_s;

  xpm_cdc_single #(
    .DEST_SYNC_FF  (2),
    .INIT_SYNC_FF  (1),
    .SIM_ASSERT_CHK(1),
    .SRC_INPUT_REG (0)
  ) u_rx_sync (
    .src_clk (clk),
    .src_in  (rx),
    .dest_clk(clk),
    .dest_out(rx_s)
  );

  state_t       state;
  logic [CW-1:0] cnt;
  logic [CW-1:0] cnt_n;
  logic [2:0]   idx;
  logic [7:0]   shift;
  logic         armed;

  assign cnt_n = cnt + CW'(1);

  always_ff @(posedge clk) begin
    if (rst) begin
      state     <= S_IDLE;
      cnt       <= '0;
      idx       <= 3'd0;
      armed     <= 1'b0;
      data      <= 8'h00;
      valid     <= 1'b0;
      frame_err <= 1'b0;
    end else begin
      valid     <= 1'b0;
      frame_err <= 1'b0;
      case (state)
        S_IDLE: begin
          if (rx_s) armed <= 1'b1;
          else if (armed) begin
            state <= S_START;
            cnt   <= '0;
          end
        end
        S_START: begin
          cnt <= cnt_n;
          if (cnt_n == CW'(HALF)) begin
            if (rx_s) state <= S_IDLE;
            else begin
              state <= S_DATA;
              cnt   <= '0;
              idx   <= 3'd0;
            end
          end
        end
        S_DATA: begin
          cnt <= cnt_n;
          if (cnt_n == CW'(CLKS_PER_BIT)) begin
            cnt <= '0;
            idx <= idx + 3'd1;
            if (idx == 3'd7) state <= S_STOP;
          end
        end
        default: begin // S_STOP
          cnt <= cnt_n;
          if (cnt_n == CW'(CLKS_PER_BIT)) begin
            cnt   <= '0;
            state <= S_IDLE;
            armed <= rx_s;
            if (rx_s) begin
              data  <= shift;
              valid <= 1'b1;
            end else frame_err <= 1'b1;
          end
        end
      endcase
    end
  end

  // Shift register: datapath, not reset. Bit sampled when a data bit period ends.
  always_ff @(posedge clk) begin
    if (state == S_DATA && cnt_n == CW'(CLKS_PER_BIT))
      shift <= {rx_s, shift[7:1]};
  end
endmodule
