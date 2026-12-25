// debounce.sv: accepts the synchronised level once it has differed from the accepted
// level for DEBOUNCE_CYCLES consecutive clocks; press is high on the accepting clock
// when the accepted level rises (combinational from registers, so the step lands on that edge).
module debounce #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,
    input  logic level,
    output logic press
);
    localparam int CW = 24;
    logic          deb;
    logic [CW-1:0] cnt;
    logic          accept;

    assign accept = (level != deb) && ((cnt + CW'(1)) >= CW'(DEBOUNCE_CYCLES));
    assign press  = accept && level;

    always_ff @(posedge clk) begin
        if (rst) begin
            deb <= 1'b0;
            cnt <= '0;
        end else if (level == deb) begin
            cnt <= '0;
        end else if (accept) begin
            deb <= level;
            cnt <= '0;
        end else begin
            cnt <= cnt + CW'(1);
        end
    end
endmodule
