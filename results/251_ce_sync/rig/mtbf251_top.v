// mtbf251_top: one asynchronous crossing from clk_a (100 MHz) to clk_b, through either AMD's xpm_cdc_single with N stages or the block ce_sync
// (N stages, enable every M clocks), and one output register in clk_b. Brief 251's measurement design: the source toggles every 4 clk_a, the
// same for every configuration, so the tool's toggle rate and sample rate are the same too.
module mtbf251_top #(
    parameter KIND = "xpm",      // "xpm" or "ce"
    parameter N    = 2,
    parameter M    = 2
) (
    input  wire clk_a,
    input  wire clk_b,
    output wire y
);
    reg [1:0] c = 2'd0;
    reg src = 1'b0;
    always @(posedge clk_a) begin
        c <= c + 2'd1;
        if (c == 2'd3) src <= ~src;
    end
    wire s;
    generate
        if (KIND == "xpm") begin : g_xpm
            xpm_cdc_single #(.DEST_SYNC_FF(N), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync (
                .src_clk(clk_a), .src_in(src), .dest_clk(clk_b), .dest_out(s));
        end else begin : g_ce
            ce_sync #(.W(1), .STAGES(N), .M(M)) u_sync (.dst_clk(clk_b), .d(src), .q(s));
        end
    endgenerate
    reg y_r = 1'b0;
    always @(posedge clk_b) y_r <= s;
    assign y = y_r;
endmodule
