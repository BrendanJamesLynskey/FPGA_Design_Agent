`default_nettype none
module pins_top (
    input  wire logic CLK100MHZ,
    input  wire logic CPU_RESETN,
    output logic [3:0] LED,
    input  wire logic btn,
    input  wire logic adc_sdata,
    output logic adc_cs_n,
    output logic adc_sclk
);
    logic rst;
    reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
    logic go;
    sync2 u_btn (.clk(CLK100MHZ), .rst(rst), .d(btn), .q(go));
    logic pin_s;
    sync2 u_d (.clk(CLK100MHZ), .rst(rst), .d(adc_sdata), .q(pin_s));
    logic [1:0] ph;
    logic [3:0] falls, n;
    logic [11:0] sh;
    logic busy;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            busy <= 1'b0; ph <= '0; falls <= '0; n <= '0; sh <= '0; adc_sclk <= 1'b1; adc_cs_n <= 1'b1;
        end else if (!busy) begin
            ph <= '0; falls <= '0; n <= '0; adc_sclk <= 1'b1;
            if (go) begin busy <= 1'b1; adc_cs_n <= 1'b0; end
        end else begin
            ph <= ph + 2'd1;
            if (ph == 2'd3) begin adc_sclk <= 1'b0; falls <= falls + 4'd1; end
            if (ph == 2'd1) adc_sclk <= 1'b1;
            if (ph == 2'd0 && falls != 4'd0) begin
                sh <= {sh[10:0], pin_s};
                n <= n + 4'd1;
                if (n == 4'd11) begin busy <= 1'b0; adc_cs_n <= 1'b1; adc_sclk <= 1'b1; end
            end
        end
    end
    assign LED = sh[11:8];
endmodule
`default_nettype wire
