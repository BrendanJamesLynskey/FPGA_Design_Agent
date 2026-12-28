// Orders over a serial line to one stitch at a time for a knitting machine. Top: reset synchroniser and wiring only.
module knit_feeder (
  input  logic       clk, rst_n, rx,
  output logic       tx, wait_out, stitch_req,
  output logic [2:0] stitch_kind,
  output logic       row_end,
  input  logic       stitch_ack
);
  (* ASYNC_REG = "TRUE" *) logic [1:0] rst_q;
  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) rst_q <= 2'b11; else rst_q <= {rst_q[0], 1'b0};
  wire rst = rst_q[1];

  logic ord_valid, ord_ready, st_valid, st_ready, st_real, st_row_end, st_last, done_valid, done_ready;
  logic [1:0] ord_status, st_status, done_status;
  logic [2:0] ord_kind, st_kind;
  logic [7:0] ord_count, st_rows, done_rows;
  order_rx u_rx  (.clk, .rst, .rx, .wait_out, .ord_valid, .ord_ready, .ord_status, .ord_kind, .ord_count);
  expander u_exp (.clk, .rst, .ord_valid, .ord_ready, .ord_status, .ord_kind, .ord_count,
                  .st_valid, .st_ready, .st_real, .st_row_end, .st_last, .st_kind, .st_status, .st_rows);
  needle   u_ndl (.clk, .rst, .st_valid, .st_ready, .st_real, .st_row_end, .st_last, .st_kind, .st_status, .st_rows,
                  .stitch_req, .row_end, .stitch_kind, .stitch_ack, .done_valid, .done_ready, .done_status, .done_rows);
  reporter u_rep (.clk, .rst, .done_valid, .done_ready, .done_status, .done_rows, .tx);
endmodule
