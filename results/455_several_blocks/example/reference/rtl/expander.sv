// Turns one order into its stitches. Every order ends with one beat with `last`; a refused order is that beat alone, with no stitch in it.
module expander #(parameter int ROW = 24) (
  input  logic       clk, rst,
  input  logic       ord_valid,
  output logic       ord_ready,
  input  logic [1:0] ord_status,
  input  logic [2:0] ord_kind,
  input  logic [7:0] ord_count,
  output logic       st_valid,
  input  logic       st_ready,
  output logic       st_real, st_row_end, st_last,
  output logic [2:0] st_kind,
  output logic [1:0] st_status,
  output logic [7:0] st_rows
);
  logic [7:0] left, rows;
  logic [4:0] pos;
  logic       active;
  assign ord_ready  = !active;
  assign st_valid   = active;
  wire   ends_row   = pos == 5'(ROW - 1);
  assign st_real    = st_status == 0;
  assign st_row_end = st_real && ends_row;
  assign st_last    = !st_real || left == 1;
  assign st_rows    = rows + 8'(st_row_end);
  always_ff @(posedge clk) begin
    if (rst) begin
      active <= 1'b0; pos <= '0; rows <= '0; left <= '0; st_status <= '0; st_kind <= '0;
    end else if (!active) begin
      if (ord_valid) begin
        active <= 1'b1; left <= ord_count; st_kind <= ord_kind; st_status <= ord_status;
      end
    end else if (st_ready) begin
      if (st_real) begin
        pos  <= ends_row ? '0 : pos + 1'b1;
        rows <= st_rows;
        left <= left - 1'b1;
      end
      if (st_last) active <= 1'b0;
    end
  end
endmodule
