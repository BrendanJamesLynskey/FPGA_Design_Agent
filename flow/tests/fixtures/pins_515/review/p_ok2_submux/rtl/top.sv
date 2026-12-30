`default_nettype none
module pins_top (
    input  wire logic CLK100MHZ,
    input  wire logic CPU_RESETN,
    output logic [3:0] LED,
    input  wire logic btn,
    output logic cs0_n,
    output logic cs1_n,
    output logic spi_sclk
);
    logic rst;
    reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
    logic go;
    sync2 u_btn (.clk(CLK100MHZ), .rst(rst), .d(btn), .q(go));
    logic dev, start, busy;
    logic [2:0] wait_n;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            dev <= 1'b0; start <= 1'b0; wait_n <= '0;
        end else begin
            start <= 1'b0;
            if (wait_n != 3'd0) begin
                wait_n <= wait_n + 3'd1;
                if (wait_n == 3'd4) begin start <= 1'b1; wait_n <= '0; end
            end else if (go && !busy && !start) begin
                dev <= ~dev;
                wait_n <= 3'd1;
            end
        end
    end
    spi_sel u_sel (.clk(CLK100MHZ), .rst(rst), .start(start), .dev_i(dev), .cs0_n(cs0_n), .cs1_n(cs1_n), .sclk(spi_sclk), .busy(busy));
    assign LED = {2'b0, dev, busy};
endmodule
`default_nettype wire
