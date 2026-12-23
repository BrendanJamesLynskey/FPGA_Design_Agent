// Behavioural model of the supplied processor system fda_mbv_soc (brief 337B2), for the agent's own simulation in Icarus, Verilator or xsim.
// An RV32IM instruction-set model with the block RAM, AXI GPIO, UART Lite, timer and interrupt controller written from the public
// descriptions of those blocks. NOT the vendor's netlist: see docs/softcpu.md, "The behavioural model", for what it cannot show.
// flow/softcpu/agent.py generates the module fda_mbv_soc (the ports of config.stub_sv) around this one.
`timescale 1ns/1ps
/* verilator coverage_off */        // the model is not the design under test
/* verilator lint_off BLKSEQ */
module fda_mbv_model #(
  parameter int    MEM_BYTES = 32768,
  parameter int    BAUD = 115200,
  parameter int    CLOCK_HZ = 100000000,
  parameter int    GPIO_IN_BITS = 0,
  parameter int    HAS_TIMER = 1,
  parameter int    CPI = 3,                          // clocks per instruction: a fixed figure, not the core's
  parameter string HEX = "fw.words"
) (
  input  wire        clk,
  input  wire        ext_resetn,
  input  wire        uart_rxd,
  output reg         uart_txd,
  output reg  [31:0] gpio_o,
  output reg  [31:0] gpio2_o,
  input  wire [31:0] gpio_i
);
  localparam int WORDS = MEM_BYTES / 4;
  localparam int BIT_CLKS = 16 * ((CLOCK_HZ + 8 * BAUD) / (16 * BAUD));
  localparam int IRQ_UART = (HAS_TIMER != 0) ? 1 : 0;

  logic [31:0] mem [0:WORDS-1];
  logic [31:0] x [0:31];
  logic [31:0] pc;
  logic        mstatus_mie, mstatus_mpie, meie;
  logic [31:0] mtvec, mepc, mcause, mtval, mscratch, mcycle;
  int          wait_n;
  logic        halted;
  // interrupt controller
  logic [31:0] isr, ier;
  logic [1:0]  mer;
  // UART Lite
  logic [7:0]  rxf [0:15];
  logic [7:0]  txf [0:15];
  int          rx_n, rx_rd, rx_wr, tx_n, tx_rd, tx_wr;
  logic        rx_ie, rx_over, rx_frame;
  int          rx_cnt, rx_bit, tx_cnt, tx_bit;
  logic [9:0]  tx_sh;
  logic [7:0]  rx_sh;
  logic [2:0]  rx_sync;
  // timer
  logic [11:0] tcsr [0:1];
  logic [31:0] tlr [0:1];
  logic [31:0] tcr [0:1];
  logic        rolled [0:1];
  // GPIO
  logic [31:0] gpo1, gpo2;
  logic [31:0] gpi_q1, gpi_q2;
  // reset
  logic [1:0]  rst_sync;
  int          rst_hold;
  logic        in_reset;

  initial begin
    $readmemh(HEX, mem);
    for (int i = 0; i < 32; i++) x[i] = 32'd0;
    rst_sync = 2'b00;
    rst_hold = 32;
    in_reset = 1'b1;
    reset_state();
    uart_txd = 1'b1;
    gpio_o = 32'd0;
    gpio2_o = 32'd0;
  end

  task reset_state;
    pc = 32'd0; mstatus_mie = 1'b0; mstatus_mpie = 1'b0; meie = 1'b0; mtvec = 32'd0; mepc = 32'd0; mcause = 32'd0;
    mtval = 32'd0; mscratch = 32'd0; mcycle = 32'd0; wait_n = 0; halted = 1'b0;
    isr = 32'd0; ier = 32'd0; mer = 2'd0;
    rx_n = 0; rx_rd = 0; rx_wr = 0; tx_n = 0; tx_rd = 0; tx_wr = 0; rx_ie = 1'b0; rx_over = 1'b0; rx_frame = 1'b0;
    rx_cnt = 0; rx_bit = -1; tx_cnt = 0; tx_bit = 0; tx_sh = 10'h3ff; rx_sh = 8'd0; rx_sync = 3'b111;
    for (int i = 0; i < 2; i++) begin tcsr[i] = 12'd0; tlr[i] = 32'd0; tcr[i] = 32'd0; rolled[i] = 1'b0; end
    gpo1 = 32'd0; gpo2 = 32'd0; gpi_q1 = 32'd0; gpi_q2 = 32'd0;
  endtask

  task note(input string what, input logic [31:0] a);
    $display("fda_mbv_model: %s 0x%08x (pc 0x%08x)", what, a, pc);
  endtask

  // ---- peripheral registers -------------------------------------------------------------------------------------------
  task bus_read(input logic [31:0] a, output logic [31:0] d);
    logic [15:0] off;
    off = {a[15:2], 2'b00};
    d = 32'd0;
    case (a[31:16])
      16'h4000: begin
        if (off == 16'h0) d = gpo1;
        else if (off == 16'h8) d = gpo2;
      end
      16'h4001: if (off == 16'h0) d = gpi_q2;
      16'h4060: begin
        if (off == 16'h0) begin
          if (rx_n > 0) begin d = {24'd0, rxf[rx_rd]}; rx_rd = (rx_rd + 1) % 16; rx_n = rx_n - 1; end
        end else if (off == 16'h8) begin
          d = {25'd0, rx_frame, rx_over, rx_ie, (tx_n == 16), (tx_n == 0), (rx_n == 16), (rx_n != 0)};
          rx_over = 1'b0; rx_frame = 1'b0;
        end
      end
      16'h4120: case (off)
        16'h00: d = isr;
        16'h04: d = isr & ier;
        16'h08: d = ier;
        16'h1C: d = {30'd0, mer};
        default: d = 32'd0;
      endcase
      16'h41C0: if (HAS_TIMER != 0) case (off)
        16'h00: d = {20'd0, tcsr[0]};
        16'h04: d = tlr[0];
        16'h08: d = tcr[0];
        16'h10: d = {20'd0, tcsr[1]};
        16'h14: d = tlr[1];
        16'h18: d = tcr[1];
        default: d = 32'd0;
      endcase
      default: note("read of an unmapped address", a);
    endcase
  endtask

  task tcsr_write(input int i, input logic [31:0] d);
    logic tint;
    tint = tcsr[i][8] & ~d[8];                       // write 1 clears the interrupt flag
    tcsr[i] = d[11:0];
    tcsr[i][8] = tint;
    if (d[5]) begin tcr[i] = tlr[i]; rolled[i] = 1'b0; end
  endtask

  task bus_write(input logic [31:0] a, input logic [31:0] d);
    logic [15:0] off;
    off = {a[15:2], 2'b00};
    case (a[31:16])
      16'h4000: begin
        if (off == 16'h0) gpo1 = d;
        else if (off == 16'h8) gpo2 = d;
      end
      16'h4001: ;
      16'h4060: begin
        if (off == 16'h4) begin
          if (tx_n < 16) begin txf[tx_wr] = d[7:0]; tx_wr = (tx_wr + 1) % 16; tx_n = tx_n + 1; end
        end else if (off == 16'hC) begin
          if (d[0]) begin tx_n = 0; tx_rd = 0; tx_wr = 0; end
          if (d[1]) begin rx_n = 0; rx_rd = 0; rx_wr = 0; end
          rx_ie = d[4];
        end
      end
      16'h4120: case (off)
        16'h00: isr = isr | d;
        16'h08: ier = d;
        16'h0C: isr = isr & ~d;
        16'h10: ier = ier | d;
        16'h14: ier = ier & ~d;
        16'h1C: mer = d[1:0];
        default: ;
      endcase
      16'h41C0: if (HAS_TIMER != 0) case (off)
        16'h00: tcsr_write(0, d);
        16'h04: tlr[0] = d;
        16'h10: tcsr_write(1, d);
        16'h14: tlr[1] = d;
        default: ;
      endcase
      default: note("write to an unmapped address", a);
    endcase
  endtask

  // ---- the processor ---------------------------------------------------------------------------------------------------
  task take_trap(input logic [31:0] cause, input logic [31:0] tval);
    mepc = pc; mcause = cause; mtval = tval; mstatus_mpie = mstatus_mie; mstatus_mie = 1'b0;
    pc = {mtvec[31:2], 2'b00} + ((mtvec[0] && cause[31]) ? {cause[29:0], 2'b00} : 32'd0);
  endtask

  task csr_read(input logic [11:0] n, output logic [31:0] v);
    case (n)
      12'h300: v = {24'd0, mstatus_mpie, 3'd0, mstatus_mie, 3'd0};
      12'h301: v = 32'h40001100;
      12'h304: v = {20'd0, meie, 11'd0};
      12'h305: v = mtvec;
      12'h340: v = mscratch;
      12'h341: v = mepc;
      12'h342: v = mcause;
      12'h343: v = mtval;
      12'h344: v = {20'd0, (mer[0] && ((isr & ier) != 0)), 11'd0};
      12'hB00, 12'hC00: v = mcycle;
      default: v = 32'd0;
    endcase
  endtask

  task csr_write(input logic [11:0] n, input logic [31:0] v);
    case (n)
      12'h300: begin mstatus_mie = v[3]; mstatus_mpie = v[7]; end
      12'h304: meie = v[11];
      12'h305: mtvec = v;
      12'h340: mscratch = v;
      12'h341: mepc = {v[31:2], 2'b00};
      12'h342: mcause = v;
      12'h343: mtval = v;
      default: ;
    endcase
  endtask

  task step;
    logic [31:0] ir, a, b, r, addr, w, nx, old, src, imm_i;
    logic [6:0]  op, f7;
    logic [4:0]  rd, rs1, rs2;
    logic [2:0]  f3;
    logic signed [63:0] sa, sb, ps;
    logic        take, wr, done;
    done = 1'b0;
    if (mstatus_mie && meie && mer[0] && ((isr & ier) != 0)) begin take_trap(32'h8000000B, 32'd0); done = 1'b1; end
    else if (pc >= MEM_BYTES || pc[1:0] != 2'b00) begin take_trap(32'd1, pc); done = 1'b1; end
    if (!done) begin
      ir = mem[pc[31:2]];
      op = ir[6:0]; rd = ir[11:7]; f3 = ir[14:12]; rs1 = ir[19:15]; rs2 = ir[24:20]; f7 = ir[31:25];
      a = x[rs1]; b = x[rs2]; r = 32'd0; wr = 1'b0; nx = pc + 32'd4;
      imm_i = {{20{ir[31]}}, ir[31:20]};
      case (op)
        7'h37: begin r = {ir[31:12], 12'd0}; wr = 1'b1; end
        7'h17: begin r = pc + {ir[31:12], 12'd0}; wr = 1'b1; end
        7'h6F: begin
          r = nx; wr = 1'b1;
          nx = pc + {{12{ir[31]}}, ir[19:12], ir[20], ir[30:21], 1'b0};
        end
        7'h67: begin r = nx; wr = 1'b1; nx = (a + imm_i) & 32'hFFFFFFFE; end
        7'h63: begin
          case (f3)
            3'd0: take = (a == b);
            3'd1: take = (a != b);
            3'd4: take = ($signed(a) < $signed(b));
            3'd5: take = ($signed(a) >= $signed(b));
            3'd6: take = (a < b);
            3'd7: take = (a >= b);
            default: take = 1'b0;
          endcase
          if (take) nx = pc + {{20{ir[31]}}, ir[7], ir[30:25], ir[11:8], 1'b0};
        end
        7'h03: begin
          addr = a + imm_i;
          if ((f3[1:0] == 2'd1 && addr[0]) || (f3[1:0] == 2'd2 && addr[1:0] != 2'd0)) begin take_trap(32'd4, addr); done = 1'b1; end
          else begin
            if (addr < MEM_BYTES) w = mem[addr[31:2]];
            else bus_read(addr, w);
            w = w >> {addr[1:0], 3'd0};
            case (f3)
              3'd0: r = {{24{w[7]}}, w[7:0]};
              3'd1: r = {{16{w[15]}}, w[15:0]};
              3'd4: r = {24'd0, w[7:0]};
              3'd5: r = {16'd0, w[15:0]};
              default: r = w;
            endcase
            wr = 1'b1;
          end
        end
        7'h23: begin
          addr = a + {{20{ir[31]}}, ir[31:25], ir[11:7]};
          if ((f3 == 3'd1 && addr[0]) || (f3 == 3'd2 && addr[1:0] != 2'd0)) begin take_trap(32'd6, addr); done = 1'b1; end
          else if (addr < MEM_BYTES) begin
            w = mem[addr[31:2]];
            case (f3)
              3'd0: case (addr[1:0])
                2'd0: w[7:0] = b[7:0];
                2'd1: w[15:8] = b[7:0];
                2'd2: w[23:16] = b[7:0];
                default: w[31:24] = b[7:0];
              endcase
              3'd1: if (addr[1]) w[31:16] = b[15:0]; else w[15:0] = b[15:0];
              default: w = b;
            endcase
            mem[addr[31:2]] = w;
          end else bus_write(addr, b);
        end
        7'h13, 7'h33: begin
          src = (op == 7'h33) ? b : imm_i;
          wr = 1'b1;
          if (op == 7'h33 && f7 == 7'h01) begin
            case (f3)
              3'd0: r = a * b;
              3'd1: begin sa = {{32{a[31]}}, a}; sb = {{32{b[31]}}, b}; ps = sa * sb; r = ps[63:32]; end
              3'd2: begin sa = {{32{a[31]}}, a}; sb = {32'd0, b}; ps = sa * sb; r = ps[63:32]; end
              3'd3: begin sa = {32'd0, a}; sb = {32'd0, b}; ps = sa * sb; r = ps[63:32]; end
              3'd4: if (b == 32'd0) r = 32'hFFFFFFFF; else if (a == 32'h80000000 && b == 32'hFFFFFFFF) r = a; else r = $signed(a) / $signed(b);
              3'd5: if (b == 32'd0) r = 32'hFFFFFFFF; else r = a / b;
              3'd6: if (b == 32'd0) r = a; else if (a == 32'h80000000 && b == 32'hFFFFFFFF) r = 32'd0; else r = $signed(a) % $signed(b);
              default: if (b == 32'd0) r = a; else r = a % b;
            endcase
          end else begin
            case (f3)
              3'd0: if (op == 7'h33 && f7[5]) r = a - src; else r = a + src;
              3'd1: r = a << src[4:0];
              3'd2: r = ($signed(a) < $signed(src)) ? 32'd1 : 32'd0;
              3'd3: r = (a < src) ? 32'd1 : 32'd0;
              3'd4: r = a ^ src;
              3'd5: if (f7[5]) r = $signed(a) >>> src[4:0]; else r = a >> src[4:0];
              3'd6: r = a | src;
              default: r = a & src;
            endcase
          end
        end
        7'h0F: ;                                       // fence: nothing to order
        7'h73: begin
          if (f3 == 3'd0) begin
            if (ir[31:20] == 12'h302) begin nx = mepc; mstatus_mie = mstatus_mpie; mstatus_mpie = 1'b1; end
            else if (ir[31:20] == 12'h000) begin take_trap(32'd11, 32'd0); done = 1'b1; end
            else if (ir[31:20] == 12'h001) begin take_trap(32'd3, pc); done = 1'b1; end
            // wfi: a no-op
          end else begin
            csr_read(ir[31:20], old);
            src = f3[2] ? {27'd0, rs1} : a;
            case (f3[1:0])
              2'd1: csr_write(ir[31:20], src);
              2'd2: if (rs1 != 5'd0) csr_write(ir[31:20], old | src);
              default: if (rs1 != 5'd0) csr_write(ir[31:20], old & ~src);
            endcase
            r = old; wr = 1'b1;
          end
        end
        default: begin
          if (!halted) note("illegal instruction", ir);
          halted = 1'b1;
          take_trap(32'd2, ir);
          done = 1'b1;
        end
      endcase
      if (!done) begin
        if (wr && rd != 5'd0) x[rd] = r;
        pc = nx;
      end
    end
  endtask

  // ---- peripherals, one clock ------------------------------------------------------------------------------------------
  task tick;
    logic rx_was_empty, tx_was_busy;
    rx_was_empty = (rx_n == 0);
    // receiver: 8N1, sampled in the middle of each bit
    rx_sync = {rx_sync[1:0], uart_rxd};
    if (rx_bit < 0) begin
      if (rx_sync[2] && !rx_sync[1]) begin rx_bit = 0; rx_cnt = BIT_CLKS / 2; end
    end else if (rx_cnt > 1) rx_cnt = rx_cnt - 1;
    else begin
      rx_cnt = BIT_CLKS;
      if (rx_bit == 0) rx_bit = rx_sync[1] ? -1 : 1;
      else if (rx_bit <= 8) begin
        rx_sh = {rx_sync[1], rx_sh[7:1]};
        rx_bit = rx_bit + 1;
      end else begin
        if (!rx_sync[1]) rx_frame = 1'b1;
        else if (rx_n < 16) begin rxf[rx_wr] = rx_sh; rx_wr = (rx_wr + 1) % 16; rx_n = rx_n + 1; end
        else rx_over = 1'b1;
        rx_bit = -1;
      end
    end
    // transmitter
    tx_was_busy = (tx_n != 0);
    if (tx_cnt > 1) tx_cnt = tx_cnt - 1;
    else if (tx_bit > 1) begin tx_sh = {1'b1, tx_sh[9:1]}; tx_bit = tx_bit - 1; tx_cnt = BIT_CLKS; end
    else if (tx_n > 0) begin tx_sh = {1'b1, txf[tx_rd], 1'b0}; tx_rd = (tx_rd + 1) % 16; tx_n = tx_n - 1; tx_bit = 10; tx_cnt = BIT_CLKS; end
    else begin tx_sh = 10'h3ff; tx_bit = 0; end
    if (rx_ie && ((rx_was_empty && rx_n != 0) || (tx_was_busy && tx_n == 0))) isr[IRQ_UART] = 1'b1;     // an edge input
    // timers, generate mode: counting down the period is TLR + 2 clocks, counting up 2^32 - TLR + 2
    if (HAS_TIMER != 0) begin
      for (int i = 0; i < 2; i++) begin
        if (tcsr[i][7] && !tcsr[i][5]) begin
          if (rolled[i]) begin
            rolled[i] = 1'b0;
            tcsr[i][8] = 1'b1;
            if (tcsr[i][4]) tcr[i] = tlr[i]; else tcsr[i][7] = 1'b0;
          end else if (tcsr[i][1]) begin
            rolled[i] = (tcr[i] == 32'd0);
            tcr[i] = tcr[i] - 32'd1;
          end else begin
            rolled[i] = (tcr[i] == 32'hFFFFFFFF);
            tcr[i] = tcr[i] + 32'd1;
          end
        end
      end
      if ((tcsr[0][8] && tcsr[0][6]) || (tcsr[1][8] && tcsr[1][6])) isr[0] = 1'b1;   // a level input: set while the flag is
    end
    gpi_q2 = gpi_q1;
    gpi_q1 = (GPIO_IN_BITS == 0) ? 32'd0 : gpio_i;
  endtask

  always @(posedge clk or negedge ext_resetn) begin
    if (!ext_resetn) begin
      rst_sync = 2'b00; rst_hold = 32; in_reset = 1'b1;
      reset_state();
      uart_txd <= 1'b1; gpio_o <= 32'd0; gpio2_o <= 32'd0;
    end else if (in_reset) begin
      rst_sync = {rst_sync[0], 1'b1};
      if (rst_sync[1]) rst_hold = rst_hold - 1;
      if (rst_hold == 0) begin in_reset = 1'b0; reset_state(); end
    end else begin
      mcycle = mcycle + 32'd1;
      tick();
      if (wait_n > 1) wait_n = wait_n - 1;
      else begin wait_n = CPI; step(); end
      uart_txd <= tx_sh[0];
      gpio_o <= gpo1;
      gpio2_o <= gpo2;
    end
  end
endmodule
/* verilator lint_on BLKSEQ */
/* verilator coverage_on */
