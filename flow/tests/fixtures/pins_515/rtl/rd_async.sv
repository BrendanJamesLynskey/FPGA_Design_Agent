// A 12-bit converter read: chip select, 16 clocks, one data line back. The converter sends each bit on the falling edge of the clock, at most 40 ns after it.
// FAULT: the clock is 25 MHz, so the bit is taken 20 ns after the edge that sends it, less two clocks in the synchroniser. Twin: 5 MHz.
module adc_read #(parameter int HALF = 10) (input logic clk, rst, input logic sd, output logic cs_n, sclk, output logic [11:0] sample);
  typedef enum logic [1:0] {IDLE, LOW, HIGH, QUIET} st_t;
  st_t st; logic [7:0] div; logic [4:0] n; logic [15:0] sh; logic [9:0] wait_n;
  wire tick = div == 8'(HALF - 1);
  always_ff @(posedge clk)
    if (rst) begin st <= IDLE; div <= '0; n <= '0; sh <= '0; wait_n <= '0; cs_n <= 1'b1; sclk <= 1'b1; sample <= '0; end
    else begin
      div <= tick ? '0 : div + 8'd1;
      case (st)
        IDLE: begin
          wait_n <= wait_n + 10'd1;
          if (&wait_n[5:0] && tick) begin st <= HIGH; cs_n <= 1'b0; n <= '0; end
        end
        HIGH: if (tick) begin
          if (n == 5'd16) begin st <= QUIET; cs_n <= 1'b1; sample <= sh[11:0]; end
          else begin st <= LOW; sclk <= 1'b0; end
        end
        LOW: if (tick) begin st <= HIGH; sclk <= 1'b1; sh <= {sh[14:0], sd}; n <= n + 5'd1; end
        default: if (tick) st <= IDLE;
      endcase
    end
endmodule

module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic adc_cs_n, output logic adc_sclk, input logic adc_sdata);
  logic rst, sd; logic [11:0] sample;
`ifdef FAULT
  localparam int HALF = 2;
`else
  localparam int HALF = 10;
`endif
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  sync2 u_sd (.clk(CLK100MHZ), .rst(rst), .d(adc_sdata), .q(sd));
  adc_read #(.HALF(HALF)) u_adc (.clk(CLK100MHZ), .rst(rst), .sd(sd), .cs_n(adc_cs_n), .sclk(adc_sclk), .sample(sample));
  always_ff @(posedge CLK100MHZ) LED <= sample[11:8];
endmodule
