// Four-tap FIR. Result visible after edge k+3 for a sample accepted at edge k
// (edge k = the edge that accepts the sample; p at k, s at k+1, y at k+2, o at k+3).
module fir4 #(
    parameter int C0 = 3,
    parameter int C1 = -7,
    parameter int C2 = 7,
    parameter int C3 = -3
) (
    input  logic               clk,
    input  logic               rst,
    input  logic               in_valid,
    input  logic signed [11:0] in_data,
    output logic               out_valid,
    output logic signed [25:0] out_data
);
  // Sample history x[n-1..n-3]; shifts only on accepted samples; cleared by rst.
  logic signed [11:0] h1, h2, h3;
  // Datapath registers (not reset)
  logic signed [25:0] p0, p1, p2, p3;
  logic signed [25:0] s01, s23, y, o;
  logic v1, v2, v3, v4;

  always_ff @(posedge clk) begin
    if (rst) begin
      h1 <= '0;
      h2 <= '0;
      h3 <= '0;
      v1 <= 1'b0;
      v2 <= 1'b0;
      v3 <= 1'b0;
      v4 <= 1'b0;
    end else begin
      if (in_valid) begin
        h1 <= in_data;
        h2 <= h1;
        h3 <= h2;
      end
      v1 <= in_valid;
      v2 <= v1;
      v3 <= v2;
      v4 <= v3;
    end
  end

  always_ff @(posedge clk) begin
    p0  <= 26'(C0) * 26'(in_data);
    p1  <= 26'(C1) * 26'(h1);
    p2  <= 26'(C2) * 26'(h2);
    p3  <= 26'(C3) * 26'(h3);
    s01 <= p0 + p1;
    s23 <= p2 + p3;
    y   <= s01 + s23;
    o   <= y;
  end

  assign out_valid = v4;
  assign out_data  = o;
endmodule
