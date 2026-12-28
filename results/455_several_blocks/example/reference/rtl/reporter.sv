// Queues finished orders and sends one four-byte reply for each.
module reporter #(parameter int CLKS_PER_BIT = 100, parameter int DEPTH = 4) (
  input  logic       clk, rst,
  input  logic       done_valid,
  output logic       done_ready,
  input  logic [1:0] done_status,
  input  logic [7:0] done_rows,
  output logic       tx
);
  localparam int AW = $clog2(DEPTH);
  logic [9:0]  mem [DEPTH];
  logic [AW:0] wp, rp;
  wire [1:0]   status = mem[rp[AW-1:0]][9:8];
  wire [7:0]   rows   = mem[rp[AW-1:0]][7:0];
  assign done_ready = (wp - rp) != (AW+1)'(DEPTH);
  logic [1:0] idx;
  logic [9:0] sh;
  logic [3:0] nbit;
  logic [7:0] div, data;
  assign tx = sh[0];
  always_comb
    case (idx)
      2'd0: data = 8'h3E;
      2'd1: data = {6'd0, status};
      2'd2: data = rows;
      default: data = {6'd0, status} ^ rows;
    endcase
  always_ff @(posedge clk) begin
    if (done_valid && done_ready) mem[wp[AW-1:0]] <= {done_status, done_rows};
    if (rst) begin
      wp <= '0; rp <= '0; idx <= '0; sh <= '1; nbit <= '0; div <= '0;
    end else begin
      if (done_valid && done_ready) wp <= wp + 1'b1;
      if (nbit != 0) begin
        if (div != 0) div <= div - 1'b1;
        else begin div <= 8'(CLKS_PER_BIT - 1); sh <= {1'b1, sh[9:1]}; nbit <= nbit - 1'b1; end
      end else if (wp != rp) begin
        sh <= {1'b1, data, 1'b0}; nbit <= 4'd10; div <= 8'(CLKS_PER_BIT - 1);
        idx <= idx + 1'b1;
        if (idx == 2'd3) rp <= rp + 1'b1;
      end
    end
  end
endmodule
