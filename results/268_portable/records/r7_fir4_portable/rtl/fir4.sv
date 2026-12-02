// fir4: four-tap FIR, portable behavioural RTL. Sync active-high reset rst.
// Latency: out_valid visible after edge k+3 for a sample accepted at edge k
// (4 register ranks: products, pair sums, total, output).
// Reading: a sample presented on an edge with rst high is discarded (rst wins).
module fir4 #(
    parameter int signed C0 = 3,
    parameter int signed C1 = -7,
    parameter int signed C2 = 7,
    parameter int signed C3 = -3,
    parameter int IN_WIDTH = 12,
    parameter int OUT_WIDTH = 26
) (
    input  logic                         clk,
    input  logic                         rst,
    input  logic                         in_valid,
    input  logic signed [IN_WIDTH-1:0]   in_data,
    output logic                         out_valid,
    output logic signed [OUT_WIDTH-1:0]  out_data
);
  logic signed [IN_WIDTH-1:0]  x1, x2, x3;
  logic signed [OUT_WIDTH-1:0] p0, p1, p2, p3;
  logic signed [OUT_WIDTH-1:0] s01, s23, tot;
  logic v1, v2, v3;

  // History: shifts only on accepted samples.
  always_ff @(posedge clk) begin
    if (rst) begin
      x1 <= '0;
      x2 <= '0;
      x3 <= '0;
    end else if (in_valid) begin
      x1 <= in_data;
      x2 <= x1;
      x3 <= x2;
    end
  end

  // Valid pipeline.
  always_ff @(posedge clk) begin
    if (rst) begin
      v1 <= 1'b0;
      v2 <= 1'b0;
      v3 <= 1'b0;
      out_valid <= 1'b0;
    end else begin
      v1 <= in_valid;
      v2 <= v1;
      v3 <= v2;
      out_valid <= v3;
    end
  end

  // Datapath (no reset; undefined when valid is low).
  always_ff @(posedge clk) begin
    p0 <= OUT_WIDTH'(C0) * OUT_WIDTH'(in_data);
    p1 <= OUT_WIDTH'(C1) * OUT_WIDTH'(x1);
    p2 <= OUT_WIDTH'(C2) * OUT_WIDTH'(x2);
    p3 <= OUT_WIDTH'(C3) * OUT_WIDTH'(x3);
    s01 <= p0 + p1;
    s23 <= p2 + p3;
    tot <= s01 + s23;
    out_data <= tot;
  end
endmodule
