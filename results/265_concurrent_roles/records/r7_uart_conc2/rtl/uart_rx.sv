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
  localparam int CW   = $clog2(CLKS_PER_BIT + 1);
  localparam logic [CW-1:0] CPB_C  = CW'(CLKS_PER_BIT);
  localparam logic [CW-1:0] HALF_C = CW'(HALF);

  typedef enum logic [1:0] {S_IDLE, S_START, S_DATA, S_STOP} state_t;

  logic rx_s;
  logic rx_prev = 1'b1;
  state_t state = S_IDLE;
  logic [CW-1:0] cnt;
  logic [2:0] idx;
  logic [7:0] shreg;

  xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0))
  u_rx_sync (.src_clk(1'b0), .src_in(rx), .dest_clk(clk), .dest_out(rx_s));

  always_ff @(posedge clk) begin
    rx_prev   <= rx_s;
    valid     <= 1'b0;
    frame_err <= 1'b0;
    if (rst) begin
      state     <= S_IDLE;
      cnt       <= '0;
      idx       <= '0;
      data      <= 8'h00;
      rx_prev   <= 1'b1;
    end else begin
      case (state)
        S_IDLE: begin
          // falling edge (not level): a low line held after an error does not restart
          if (rx_prev && !rx_s) begin
            state <= S_START;
            cnt   <= CW'(1);
          end
        end
        S_START: begin
          if (cnt == HALF_C) begin
            if (rx_s) state <= S_IDLE;  // glitch: abandon silently
            else begin
              state <= S_DATA;
              cnt   <= CW'(1);
              idx   <= '0;
            end
          end else cnt <= cnt + CW'(1);
        end
        S_DATA: begin
          if (cnt == CPB_C) begin
            cnt   <= CW'(1);
            shreg <= {rx_s, shreg[7:1]};
            idx   <= idx + 3'd1;
            if (idx == 3'd7) state <= S_STOP;
          end else cnt <= cnt + CW'(1);
        end
        S_STOP: begin
          if (cnt == CPB_C) begin
            state <= S_IDLE;  // idle at stop centre: back-to-back works
            if (rx_s) begin
              valid <= 1'b1;
              data  <= shreg;
            end else frame_err <= 1'b1;
          end else cnt <= cnt + CW'(1);
        end
        default: state <= S_IDLE;
      endcase
    end
    if (rst) begin
      valid     <= 1'b0;
      frame_err <= 1'b0;
    end
  end
endmodule
