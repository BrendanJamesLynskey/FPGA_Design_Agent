// One symmetric tap pair: pre-add of two samples, then a multiply by a fixed coefficient (DSP slice).
module p4_fir_dsp_tap #(
    parameter logic signed [15:0] COEF = 16'sd0
) (
    input  logic                clk,
    input  logic signed [15:0]  a,
    input  logic signed [15:0]  b,
    output logic signed [32:0]  m
);
    logic signed [16:0] pa;

    always_ff @(posedge clk) begin
        pa <= {a[15], a} + {b[15], b};
    end

    (* use_dsp = "yes" *) logic signed [32:0] prod;
    always_ff @(posedge clk) begin
        prod <= pa * COEF;
    end

    assign m = prod;
endmodule
