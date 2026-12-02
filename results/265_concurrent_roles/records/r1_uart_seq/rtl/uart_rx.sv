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

  logic       rx_s;
  logic       rx_prev;
  logic [1:0] hold;   // masks samples already in the synchroniser when rst was high
  logic [CW-1:0] cnt;
  logic [2:0] bitn;
  logic [7:0] shreg;

  xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync (
      .src_clk(1'b0), .src_in(rx), .dest_clk(clk), .dest_out(rx_s));

  // Reading chosen: a line low (or in flight) through reset starts nothing; a start
  // needs a high-to-low edge of samples taken after reset (the synchroniser contents
  // at reset are treated as low for two clocks after rst).
  always_ff @(posedge clk) begin
    if (rst) hold <= 2'b11;
    else     hold <= {1'b0, hold[1]};
    rx_prev <= rx_s & ~hold[0] & ~rst;
  end

  always_ff @(posedge clk) begin
    valid     <= 1'b0;
    frame_err <= 1'b0;
    if (rst) begin
      state <= S_IDLE;
      cnt   <= '0;
      bitn  <= 3'd0;
      data  <= 8'h00;
    end else begin
      case (state)
        S_IDLE: begin
          cnt <= '0;
          bitn <= 3'd0;
          // falling edge of synchronised rx starts a frame
          if (rx_prev && !rx_s) state <= S_START;
        end
        S_START: begin
          if (cnt == HALF_M1) begin
            cnt <= '0;
            // line high at the start centre: glitch, abandon
            state <= rx_s ? S_IDLE : S_DATA;
          end else cnt <= cnt + 1'b1;
        end
        S_DATA: begin
          if (cnt == FULL_M1) begin
            cnt   <= '0;
            shreg <= {rx_s, shreg[7:1]};  // LSB first
            bitn  <= bitn + 3'd1;
            if (bitn == 3'd7) state <= S_STOP;
          end else cnt <= cnt + 1'b1;
        end
        S_STOP: begin
          if (cnt == FULL_M1) begin
            cnt   <= '0;
            state <= S_IDLE;
            if (rx_s) begin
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
