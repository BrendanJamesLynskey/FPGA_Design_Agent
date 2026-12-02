// 8N1 UART receiver, portable RTL. Single clock, synchronous active-high reset.
// CLKS_PER_BIT must be even and >= 4.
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
  localparam int CW = $clog2(CLKS_PER_BIT) + 1;
  localparam logic [CW-1:0] FULL = CW'(CLKS_PER_BIT);
  localparam logic [CW-1:0] HALF = CW'(CLKS_PER_BIT / 2);

  typedef enum logic [1:0] {S_IDLE, S_START, S_DATA, S_STOP} state_t;

  state_t        state;
  logic [CW-1:0] cnt;
  logic [2:0]    nbit;
  logic [7:0]    shift;
  logic          line;   // synchroniser stage 1 (model "line")
  logic          prev;   // synchroniser stage 2

  rx_sync u_sync (.clk(clk), .rst(rst), .d(rx), .q_early(line), .q(prev));

  always_ff @(posedge clk) begin
    if (rst) begin
      state     <= S_IDLE;
      cnt       <= '0;
      nbit      <= 3'd0;
      shift     <= 8'h00;
      data      <= 8'h00;
      valid     <= 1'b0;
      frame_err <= 1'b0;
    end else begin
      valid     <= 1'b0;
      frame_err <= 1'b0;
      case (state)
        S_IDLE: begin
          if (prev && !line) begin   // held-low line is not an edge
            state <= S_START;
            cnt   <= '0;
          end
        end
        S_START: begin
          cnt <= cnt + 1'b1;
          if (cnt + 1'b1 == HALF) begin
            if (line) begin
              state <= S_IDLE;
            end else begin
              state <= S_DATA;
              cnt   <= '0;
              nbit  <= 3'd0;
              shift <= 8'h00;
            end
          end
        end
        S_DATA: begin
          cnt <= cnt + 1'b1;
          if (cnt + 1'b1 == FULL) begin
            cnt        <= '0;
            shift[nbit] <= line;
            nbit       <= nbit + 3'd1;
            if (nbit == 3'd7) state <= S_STOP;
          end
        end
        S_STOP: begin
          cnt <= cnt + 1'b1;
          if (cnt + 1'b1 == FULL) begin
            if (line) begin
              valid <= 1'b1;
              data  <= shift;
            end else begin
              frame_err <= 1'b1;
            end
            state <= S_IDLE;
          end
        end
        default: state <= S_IDLE;
      endcase
    end
  end
endmodule
