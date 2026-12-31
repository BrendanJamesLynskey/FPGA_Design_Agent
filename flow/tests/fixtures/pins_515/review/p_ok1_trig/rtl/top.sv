`default_nettype none
module pins_top (
    input  wire logic CLK100MHZ,
    input  wire logic CPU_RESETN,
    output logic [3:0] LED,
    input  wire logic btn,
    output logic scope_trig,
    inout  wire  i2c_scl,
    inout  wire  i2c_sda
);
    logic rst;
    reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
    logic go;
    sync2 u_btn (.clk(CLK100MHZ), .rst(rst), .d(btn), .q(go));
    logic [6:0] q;
    logic [4:0] step;
    logic run, scl_q, sda_q;
    wire tick = (q == 7'd124);
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            q <= '0; step <= '0; run <= 1'b0; scl_q <= 1'b1; sda_q <= 1'b1;
        end else begin
            q <= tick ? 7'd0 : q + 7'd1;
            if (!run) begin
                if (go) begin run <= 1'b1; step <= '0; sda_q <= 1'b0; end
            end else if (tick) begin
                step <= step + 5'd1;
                scl_q <= step[0];
                if (!step[0]) sda_q <= step[2];
                if (step == 5'd19) begin run <= 1'b0; scl_q <= 1'b1; sda_q <= 1'b1; end
            end
        end
    end
    assign i2c_sda = sda_q ? 1'bz : 1'b0;
    assign i2c_scl = scl_q ? 1'bz : 1'b0;
    assign scope_trig = run;
    assign LED = step[3:0];
endmodule
`default_nettype wire
