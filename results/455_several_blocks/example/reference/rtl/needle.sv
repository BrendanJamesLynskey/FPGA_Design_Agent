// Four-step handshake with the machine; reports an order done once its last stitch has been taken.
module needle (
  input  logic       clk, rst,
  input  logic       st_valid,
  output logic       st_ready,
  input  logic       st_real, st_row_end, st_last,
  input  logic [2:0] st_kind,
  input  logic [1:0] st_status,
  input  logic [7:0] st_rows,
  output logic       stitch_req, row_end,
  output logic [2:0] stitch_kind,
  input  logic       stitch_ack,
  output logic       done_valid,
  input  logic       done_ready,
  output logic [1:0] done_status,
  output logic [7:0] done_rows
);
  (* ASYNC_REG = "TRUE" *) logic [1:0] ack_q;
  typedef enum logic [1:0] {IDLE, REQ, REL} state_t;
  state_t state;
  logic last;
  assign st_ready = state == IDLE && !ack_q[1] && !done_valid;
  always_ff @(posedge clk) begin
    ack_q <= {ack_q[0], stitch_ack};
    if (rst) begin
      state <= IDLE; stitch_req <= 1'b0; done_valid <= 1'b0; last <= 1'b0;
      stitch_kind <= '0; row_end <= 1'b0; done_status <= '0; done_rows <= '0;
    end else begin
      if (done_valid && done_ready) done_valid <= 1'b0;
      case (state)
        IDLE: if (st_valid && st_ready) begin
          done_status <= st_status; done_rows <= st_rows; last <= st_last;
          if (st_real) begin
            stitch_req <= 1'b1; stitch_kind <= st_kind; row_end <= st_row_end; state <= REQ;
          end else done_valid <= 1'b1;
        end
        REQ: if (ack_q[1]) begin
          stitch_req <= 1'b0; state <= REL;
          if (last) done_valid <= 1'b1;
        end
        default: if (!ack_q[1]) state <= IDLE;
      endcase
    end
  end
endmodule
