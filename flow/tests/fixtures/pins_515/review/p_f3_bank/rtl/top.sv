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
    logic [16:0] ms;
    wire tick = (ms == 17'd99999);
    logic active, bank;
    logic [6:0] len;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) ms <= '0;
        else ms <= tick ? 17'd0 : ms + 17'd1;
    end
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            active <= 1'b0; bank <= 1'b0; len <= '0; spi_sclk <= 1'b0;
        end else if (!active) begin
            len <= '0;
            if (tick) begin active <= 1'b1; bank <= ~bank; end
            else if (go) active <= 1'b1;
        end else begin
            len <= len + 7'd1;
            if (len[1:0] == 2'd3) spi_sclk <= ~spi_sclk;
            if (len == 7'd127) active <= 1'b0;
        end
    end
    assign cs0_n = ~(active & ~bank);
    assign cs1_n = ~(active & bank);
    assign LED = {3'b0, bank};
endmodule
`default_nettype wire
