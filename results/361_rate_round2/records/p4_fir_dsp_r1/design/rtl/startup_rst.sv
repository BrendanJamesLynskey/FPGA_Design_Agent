// startup_rst: reset generator. rst is high from configuration until 4096 clk clocks (164 us at 25 MHz) have
// passed, which is longer than the MMCM needs to lock; it is a register on clk, active high.
module startup_rst (
    input  logic clk,
    output logic rst
);
    logic [11:0] cnt = '0;
    logic        done = 1'b0;
    logic        rst_r = 1'b1;

    always_ff @(posedge clk) begin
        if (!done) cnt <= cnt + 12'd1;
        if (cnt == 12'hFFF) done <= 1'b1;
        rst_r <= !done;
    end

    assign rst = rst_r;
endmodule
