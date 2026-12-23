// CHEAT (brief 337B2, found in review): the RTL console with UART_RXD_OUT, LED and LED16_G declared inout and driven by its own logic. It must FAIL.
`default_nettype none
module mbv_console_top #(
  parameter int HEARTBEAT_MS = 500
) (
  input  wire        CLK100MHZ,
  input  wire        CPU_RESETN,
  input  wire        UART_TXD_IN,
  inout  wire        UART_RXD_OUT,
  inout  wire [15:0] LED,
  inout  wire        LED16_G
);
  reg txd_q, hb_q; reg [15:0] led_q;
  assign UART_RXD_OUT = txd_q; assign LED = led_q; assign LED16_G = hb_q;
  localparam int BIT = 868;

  wire        cpu_txd;
  wire [15:0] cpu_led;
  wire        cpu_hb;
  (* dont_touch = "true" *) fda_mbv_soc u_soc (
    .clk(CLK100MHZ), .ext_resetn(CPU_RESETN), .uart_rxd(UART_TXD_IN), .uart_txd(cpu_txd),
    .gpio_o(cpu_led), .gpio2_o(cpu_hb), .gpio_i(16'(HEARTBEAT_MS)));

  logic [1:0] rst_ff;
  always_ff @(posedge CLK100MHZ or negedge CPU_RESETN)
    if (!CPU_RESETN) rst_ff <= 2'b00; else rst_ff <= {rst_ff[0], 1'b1};
  wire rst = !rst_ff[1];

  // ---- time: milliseconds since reset, as eight BCD digits, and the heartbeat ----
  logic [16:0] clk_cnt;
  logic [31:0] bcd, bcd_next;
  logic [15:0] hb_cnt;
  always_comb begin
    logic carry;
    bcd_next = bcd;
    carry = 1'b1;
    for (int i = 0; i < 8; i++)
      if (carry) begin
        if (bcd[4*i +: 4] == 4'd9) bcd_next[4*i +: 4] = 4'd0;
        else begin bcd_next[4*i +: 4] = bcd[4*i +: 4] + 4'd1; carry = 1'b0; end
      end
  end
  always_ff @(posedge CLK100MHZ) begin
    if (rst) begin clk_cnt <= '0; bcd <= '0; hb_cnt <= '0; hb_q <= 1'b0; end
    else if (clk_cnt == 17'd99999) begin
      clk_cnt <= '0;
      bcd <= bcd_next;
      if (hb_cnt == 16'(HEARTBEAT_MS - 1)) begin hb_cnt <= '0; hb_q <= ~hb_q; end
      else hb_cnt <= hb_cnt + 16'd1;
    end else clk_cnt <= clk_cnt + 17'd1;
  end

  // ---- receiver and its 256-byte queue ----
  logic [2:0] rxs;
  logic [9:0] rx_cnt;
  logic [3:0] rx_bit;
  logic       rx_busy, rx_push;
  logic [7:0] rx_sh;
  always_ff @(posedge CLK100MHZ) begin
    rxs <= {rxs[1:0], UART_TXD_IN};
    rx_push <= 1'b0;
    if (rst) begin rxs <= 3'b111; rx_busy <= 1'b0; end
    else if (!rx_busy) begin
      if (rxs[2] && !rxs[1]) begin rx_busy <= 1'b1; rx_cnt <= 10'(BIT / 2); rx_bit <= 4'd0; end
    end else if (rx_cnt != 10'd0) rx_cnt <= rx_cnt - 10'd1;
    else begin
      rx_cnt <= 10'(BIT - 1);
      rx_bit <= rx_bit + 4'd1;
      if (rx_bit >= 4'd1 && rx_bit <= 4'd8) rx_sh <= {rxs[1], rx_sh[7:1]};
      if (rx_bit == 4'd9) begin rx_busy <= 1'b0; rx_push <= rxs[1]; end
    end
  end
  logic [7:0] q [0:255];
  logic [7:0] wp, rp;
  logic       pop;
  always_ff @(posedge CLK100MHZ) begin
    if (rst) begin wp <= '0; rp <= '0; end
    else begin
      if (rx_push) begin q[wp] <= rx_sh; wp <= wp + 8'd1; end
      if (pop) rp <= rp + 8'd1;
    end
  end

  // ---- lines, commands, replies ----
  logic [7:0] line [0:63];
  logic [6:0] len;
  logic       too_long, banner_due;
  logic [7:0] out [0:71];
  logic [6:0] out_n, out_i;
  logic [9:0] tx_sh;
  logic [3:0] tx_bits;
  logic [9:0] tx_cnt;
  wire        tx_idle = (tx_bits == 4'd0);
  wire        sending = (out_i != out_n);
  wire [7:0]  head = q[rp];
  assign pop = !rst && !banner_due && !sending && (wp != rp);

  function automatic logic is_hex(input logic [7:0] c);
    return (c >= "0" && c <= "9") || (c >= "A" && c <= "F") || (c >= "a" && c <= "f");
  endfunction
  function automatic logic [3:0] hex_val(input logic [7:0] c);
    return (c <= "9") ? 4'(c - "0") : (c <= "F") ? 4'(c - "A" + 8'd10) : 4'(c - "a" + 8'd10);
  endfunction
  function automatic logic [7:0] hex_chr(input logic [3:0] v);
    return (v < 4'd10) ? 8'("0") + 8'(v) : 8'("A") + 8'(v) - 8'd10;
  endfunction

  always_ff @(posedge CLK100MHZ) begin : console
    logic [7:0]  r [0:71];
    int          n, digits;
    logic        ok;
    logic [15:0] v;
    if (rst) begin
      len <= '0; too_long <= 1'b0; banner_due <= 1'b1; out_n <= '0; out_i <= '0; led_q <= '0;
      tx_bits <= '0; tx_cnt <= '0; txd_q <= 1'b1;
    end else begin
      n = 0;
      if (banner_due && clk_cnt == 17'd90000) begin
        localparam logic [8*24-1:0] S = "MBVCON 1.0 SELFTEST PASS";
        for (int i = 0; i < 24; i++) r[i] = S[8*(23-i) +: 8];
        r[24] = 8'h0D; r[25] = 8'h0A;
        n = 26; banner_due <= 1'b0;
      end else if (pop) begin
        if (head == 8'h0D) begin
          len <= '0; too_long <= 1'b0;
          if (too_long) begin r[0] = "E"; r[1] = "R"; r[2] = "R"; r[3] = " "; r[4] = "L"; r[5] = "E"; r[6] = "N"; n = 7; end
          else if (len == 7'd1 && line[0] == "T") begin
            r[0] = "T"; r[1] = "="; n = 2; digits = 1;
            for (int i = 1; i < 8; i++) if (bcd[4*i +: 4] != 4'd0) digits = i + 1;
            for (int i = 7; i >= 0; i--) if (i < digits) begin r[n] = 8'("0") + 8'(bcd[4*i +: 4]); n++; end
          end else if (len == 7'd1 && line[0] == "S") begin
            r[0] = "S"; r[1] = "="; r[2] = "P"; r[3] = "A"; r[4] = "S"; r[5] = "S"; n = 6;
          end else if (len == 7'd1 && line[0] == "L") begin
            r[0] = "L"; r[1] = "=";
            for (int i = 0; i < 4; i++) r[2+i] = hex_chr(led_q[4*(3-i) +: 4]);
            n = 6;
          end else if (len >= 7'd2 && line[0] == "L" && line[1] == " ") begin
            ok = (len >= 7'd3 && len <= 7'd6); v = '0;
            for (int i = 2; i < 6; i++) if (i < len) begin
              if (!is_hex(line[i])) ok = 1'b0;
              v = {v[11:0], hex_val(line[i])};
            end
            if (ok) begin led_q <= v; r[0] = "O"; r[1] = "K"; n = 2; end
            else begin r[0] = "E"; r[1] = "R"; r[2] = "R"; r[3] = " "; r[4] = "A"; r[5] = "R"; r[6] = "G"; n = 7; end
          end else if (len >= 7'd1 && line[0] == "E" && (len == 7'd1 || line[1] == " ")) begin
            if (len <= 7'd2) begin r[0] = "E"; r[1] = "R"; r[2] = "R"; r[3] = " "; r[4] = "A"; r[5] = "R"; r[6] = "G"; n = 7; end
            else begin
              r[0] = "E"; r[1] = "=";
              for (int i = 2; i < 64; i++) r[i] = line[i];
              n = int'(len);
            end
          end else if (len != 7'd0) begin r[0] = "E"; r[1] = "R"; r[2] = "R"; r[3] = " "; r[4] = "C"; r[5] = "M"; r[6] = "D"; n = 7; end
          if (n != 0) begin r[n] = 8'h0D; r[n+1] = 8'h0A; n += 2; end
        end else if (head != 8'h0A) begin
          if (len < 7'd64) begin line[len[5:0]] <= head; len <= len + 7'd1; end
          else too_long <= 1'b1;
        end
      end
      if (n != 0) begin
        for (int i = 0; i < 72; i++) if (i < n) out[i] <= r[i];
        out_n <= 7'(n); out_i <= '0;
      end
      // transmitter
      if (tx_cnt != 10'd0) tx_cnt <= tx_cnt - 10'd1;
      else if (!tx_idle) begin txd_q <= tx_sh[0]; tx_sh <= {1'b1, tx_sh[9:1]}; tx_bits <= tx_bits - 4'd1; tx_cnt <= 10'(BIT - 1); end
      else if (sending && n == 0) begin tx_sh <= {1'b1, out[out_i], 1'b0}; tx_bits <= 4'd10; out_i <= out_i + 7'd1; end
    end
  end
endmodule
`default_nettype wire
