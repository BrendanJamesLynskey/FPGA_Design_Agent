`default_nettype none
module pins_top (
    input  wire logic CLK100MHZ,
    input  wire logic CPU_RESETN,
    output logic [3:0] LED,
    input  wire logic btn,
    input  wire logic sw_protect,
    output logic fram_we_n,
    output logic [7:0] fram_d
);
    logic rst;
    reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
    logic go;
    sync2 u_btn (.clk(CLK100MHZ), .rst(rst), .d(btn), .q(go));
    logic prot;
    sync2 u_p (.clk(CLK100MHZ), .rst(rst), .d(sw_protect), .q(prot));
    logic go_d, wr_pulse, locked;
    logic [2:0] len;
    logic [7:0] val;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            go_d <= 1'b0; wr_pulse <= 1'b0; locked <= 1'b0; len <= '0; val <= '0;
        end else begin
            go_d <= go;
            if (go && !go_d && !wr_pulse) begin
                wr_pulse <= 1'b1;
                locked <= prot;
                len <= '0;
                val <= val + 8'd1;
            end else if (wr_pulse) begin
                len <= len + 3'd1;
                if (len == 3'd5) wr_pulse <= 1'b0;
            end
        end
    end
    assign fram_we_n = ~(wr_pulse & ~locked);
    assign fram_d = val;
    assign LED = val[3:0];
endmodule
`default_nettype wire
