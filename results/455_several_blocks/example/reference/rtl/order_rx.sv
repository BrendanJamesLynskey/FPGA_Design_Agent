// Serial receiver, byte queue and order parser. One order out for each 0x3C + three bytes.
module order_rx #(parameter int CLKS_PER_BIT = 100, parameter int DEPTH = 16) (
  input  logic       clk, rst, rx,
  output logic       wait_out,
  output logic       ord_valid,
  input  logic       ord_ready,
  output logic [1:0] ord_status,
  output logic [2:0] ord_kind,
  output logic [7:0] ord_count
);
  localparam int AW = $clog2(DEPTH);
  logic [1:0] rx_q;
  logic [7:0] div;
  logic [3:0] nbit;
  logic       busy, got;
  logic [7:0] sh;
  always_ff @(posedge clk) begin
    rx_q <= {rx_q[0], rx};
    got  <= 1'b0;
    if (rst) begin
      rx_q <= 2'b11; busy <= 1'b0; div <= '0; nbit <= '0;
    end else if (!busy) begin
      if (!rx_q[1]) begin
        busy <= 1'b1; div <= 8'(CLKS_PER_BIT / 2 - 1); nbit <= '0;
      end
    end else if (div != 0) div <= div - 1'b1;
    else begin
      div <= 8'(CLKS_PER_BIT - 1);
      nbit <= nbit + 1'b1;
      if (nbit == 0 && rx_q[1]) busy <= 1'b0;
      else if (nbit == 9) begin busy <= 1'b0; got <= rx_q[1]; end
      else if (nbit != 0) sh <= {rx_q[1], sh[7:1]};
    end
  end

  logic [7:0]  mem [DEPTH];
  logic [AW:0] wp, rp;
  wire  [AW:0] level = wp - rp;
  wire         have  = level != 0;
  wire  [7:0]  head  = mem[rp[AW-1:0]];
  logic [1:0]  idx;
  logic [7:0]  kind, count;
  wire         take  = have && !ord_valid;
  always_ff @(posedge clk) begin
    if (got) mem[wp[AW-1:0]] <= sh;
    if (rst) begin
      wp <= '0; rp <= '0; idx <= '0; ord_valid <= 1'b0; wait_out <= 1'b0;
    end else begin
      wait_out <= level >= (AW+1)'(DEPTH - 6);
      if (got) wp <= wp + 1'b1;
      if (ord_valid && ord_ready) ord_valid <= 1'b0;
      if (take) begin
        rp <= rp + 1'b1;
        case (idx)
          2'd0: if (head == 8'h3C) idx <= 2'd1;
          2'd1: begin kind  <= head; idx <= 2'd2; end
          2'd2: begin count <= head; idx <= 2'd3; end
          default: begin
            idx <= 2'd0; ord_valid <= 1'b1;
            ord_kind <= kind[2:0]; ord_count <= count;
            ord_status <= (head != (kind ^ count)) ? 2'd2 : (kind > 7 || count == 0 || count > 200) ? 2'd1 : 2'd0;
          end
        endcase
      end
    end
  end
endmodule
