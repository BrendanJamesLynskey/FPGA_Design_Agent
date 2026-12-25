// Power-on reset: active-high rst for 16 clk cycles after configuration (reset model reprogram).
module por_reset (
    input  logic clk,
    output logic rst
);
    logic [4:0] cnt = 5'd0;
    always_ff @(posedge clk) if (!cnt[4]) cnt <= cnt + 5'd1;
    assign rst = ~cnt[4];
endmodule
