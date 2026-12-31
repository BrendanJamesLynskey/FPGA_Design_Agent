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
    logic       pin_s;
    sync2 u_d (.clk(CLK100MHZ), .rst(rst), .d(adc_sdata), .q(pin_s));
    logic [2:0]  ph, vote;
    logic [3:0]  nbit;
    logic [11:0] sh;
    logic        busy;
    wire maj = (vote[0] & vote[1]) | (vote[0] & vote[2]) | (vote[1] & vote[2]);
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            busy <= 1'b0; ph <= '0; nbit <= '0; adc_sclk <= 1'b1; adc_cs_n <= 1'b1; vote <= '0; sh <= '0;
        end else if (!busy) begin
            ph <= '0; nbit <= '0;
            if (go) begin busy <= 1'b1; adc_cs_n <= 1'b0; end
        end else begin
            ph <= ph + 3'd1;
            if (ph == 3'd7) adc_sclk <= 1'b0;
            if (ph == 3'd3) adc_sclk <= 1'b1;
            if (!adc_sclk && (ph == 3'd2 || ph == 3'd3)) vote <= {vote[1:0], pin_s};
            if (ph == 3'd4) vote <= {vote[1:0], pin_s};
            if (ph == 3'd5 && !(nbit == 4'd0 && vote == 3'bxxx)) begin
                sh <= {sh[10:0], maj};
                nbit <= nbit + 4'd1;
                if (nbit == 4'd11) begin busy <= 1'b0; adc_cs_n <= 1'b1; adc_sclk <= 1'b1; end
            end
        end
    end
    assign LED = sh[11:8];
endmodule
`default_nettype wire
