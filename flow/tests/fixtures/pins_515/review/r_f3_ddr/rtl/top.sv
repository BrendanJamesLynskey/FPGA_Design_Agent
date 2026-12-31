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
    logic       run, ph;
    logic [4:0] n;
    logic [15:0] sh;
    logic       edge_q;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            run <= 1'b0; ph <= 1'b0; n <= '0; sh <= '0; adc_sclk <= 1'b0; adc_cs_n <= 1'b1; edge_q <= 1'b0;
        end else begin
            edge_q <= 1'b0;
            if (!run) begin
                ph <= 1'b0; n <= '0;
                if (go && !edge_q) begin run <= 1'b1; adc_cs_n <= 1'b0; end
            end else begin
                ph <= ~ph;
                if (ph && n != 5'd16) begin adc_sclk <= ~adc_sclk; edge_q <= 1'b1; end
                if (edge_q) begin
                    sh <= {sh[14:0], adc_sdata};
                    n <= n + 5'd1;
                    if (n == 5'd15) begin run <= 1'b0; adc_cs_n <= 1'b1; end
                end
            end
        end
    end
    assign LED = sh[15:12];
endmodule
`default_nettype wire
