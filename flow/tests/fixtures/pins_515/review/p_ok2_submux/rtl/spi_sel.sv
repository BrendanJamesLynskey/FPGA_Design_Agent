`default_nettype none
module spi_sel (
    input  wire logic clk,
    input  wire logic rst,
    input  wire logic start,
    input  wire logic dev_i,
    output logic cs0_n,
    output logic cs1_n,
    output logic sclk,
    output logic busy
);
    logic active_q, dev_q;
    logic [6:0] n;
    always_ff @(posedge clk) begin
        if (rst) begin
            active_q <= 1'b0; dev_q <= 1'b0; n <= '0;
        end else begin
            dev_q <= dev_i;
            if (start) begin active_q <= 1'b1; n <= '0; end
            else if (active_q) begin
                n <= n + 7'd1;
                if (n == 7'd127) active_q <= 1'b0;
            end
        end
    end
    always_ff @(posedge clk) sclk <= rst ? 1'b0 : active_q & n[2];
    assign cs0_n = ~(active_q & ~dev_q);
    assign cs1_n = ~(active_q & dev_q);
    assign busy = active_q;
endmodule
`default_nettype wire
