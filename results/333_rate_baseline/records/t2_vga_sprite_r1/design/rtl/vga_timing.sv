// vga_timing: pixel enable every 4th clock, 800 x 525 counters, frame-start strobe.
module vga_timing (
    input  logic       clk,
    input  logic       rst,          // synchronous, active high
    output logic       pix_en,       // one pulse per 4 clocks
    output logic [9:0] h,            // 0..799 (value before the next pixel enable)
    output logic [9:0] v,            // 0..524
    output logic       frame_start   // with the pixel enable that makes the counters (0, 490)
);
    logic [1:0] phase;

    assign pix_en      = (phase == 2'd3);
    assign frame_start = pix_en && (h == 10'd799) && (v == 10'd489);

    always_ff @(posedge clk) begin
        if (rst) begin
            phase <= 2'd0;
            h     <= 10'd0;
            v     <= 10'd0;
        end else begin
            phase <= phase + 2'd1;
            if (pix_en) begin
                if (h == 10'd799) begin
                    h <= 10'd0;
                    v <= (v == 10'd524) ? 10'd0 : v + 10'd1;
                end else begin
                    h <= h + 10'd1;
                end
            end
        end
    end
endmodule
