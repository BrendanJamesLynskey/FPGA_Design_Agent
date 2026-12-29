// Black-box testbench for brief 337A (pilots/337/mbv_console). It sees only the top-level ports of spec.md, so any architecture
// can be graded. One test per simulation run (+TEST=<name> +NONCE=<value>); the last line is "RESULT <nonce> <name> PASS" or
// "... FAIL: why", and the grader believes no line without the run's value (brief 337B1).
// The design is the netlist the grader synthesised itself: HB says which HEARTBEAT_MS it was synthesised with (0: the design's
// default), so there is no parameter here to set.
`timescale 1ns/1ps

module tb #(parameter int HB = 0);
  localparam real BIT_NS = 1.0e9 / 115200.0;

  logic        clk = 1'b0;
  logic        resetn = 1'b0;
  logic        rxd = 1'b1;          // PC -> FPGA
  wire         txd;                 // FPGA -> PC
  wire  [15:0] led;
  wire         hb;

  always #5 clk = ~clk;

  mbv_console_top dut (.CLK100MHZ(clk), .CPU_RESETN(resetn), .UART_TXD_IN(rxd), .UART_RXD_OUT(txd), .LED(led), .LED16_G(hb));

  string   test = "";
  string   nonce = "none";
  realtime t_rel = 0;               // last release of reset
  realtime t_cr = 0;                // end of the stop bit of the last CR sent
  byte     rx_q[$];                 // characters received from the design
  realtime rx_t[$];                 // start-bit time of each
  realtime hb_t[$];                 // times of heartbeat changes since release
  int      reset_epoch = 0;

  task automatic fail(input string why);
    $display("RESULT %s %s FAIL: %s (at %0.3f ms)", nonce, test, why, $realtime / 1.0e6);
    $finish;
  endtask

  function automatic string printable(input string s);
    string r = "";
    for (int i = 0; i < s.len(); i++) begin
      if (s[i] == 8'h0D) r = {r, "<CR>"};
      else if (s[i] == 8'h0A) r = {r, "<LF>"};
      else if (s[i] < 32 || s[i] > 126) r = {r, $sformatf("<%02x>", s[i])};
      else r = {r, string'(s[i])};
    end
    return r;
  endfunction

  // --- receiver: 8N1 at the nominal rate, every edge inside a frame within 2 % of a bit boundary ------------------------------
  realtime tx_edges[$];
  always @(txd) if (resetn) tx_edges.push_back($realtime);

  // brief 472: a reset drops the frame being received at once. Without this the receiver waited out the old frame after the release
  // (up to 10 bit times, 87 us), missed a start bit that came in that time and then took a data edge for one.
  initial forever begin : receiver_restart
    fork
      receive();
      @(negedge resetn);
    join_any
    disable fork;
  end

  task automatic receive();
    logic [7:0] b;
    realtime t0, off;
    int k, ep;
    forever begin
      @(negedge txd);
      if (!resetn || $realtime - t_rel < 100) continue;
      t0 = $realtime;
      ep = reset_epoch;
      tx_edges = {};
      #(BIT_NS * 0.5);
      if (ep != reset_epoch) continue;
      if (txd !== 1'b0) fail("start bit shorter than half a bit");
      for (int i = 0; i < 8; i++) begin
        #(BIT_NS);
        b[i] = txd;
      end
      #(BIT_NS);
      if (ep != reset_epoch) continue;               // reset cut this frame
      if (txd !== 1'b1) fail("stop bit not high");
      if (^b === 1'bx) fail("unknown value in a data bit");
      foreach (tx_edges[i]) begin
        off = tx_edges[i] - t0;
        k = int'(off / BIT_NS);
        if (k >= 1 && k <= 9 && ((off - k * BIT_NS) > 0.02 * k * BIT_NS + 20 || (k * BIT_NS - off) > 0.02 * k * BIT_NS + 20))
          fail($sformatf("baud rate off: edge %0d of a character at %0.1f ns, expected %0.1f ns", k, off, k * BIT_NS));
      end
      rx_q.push_back(b);
      rx_t.push_back(t0);
    end
  endtask

  always @(hb) if (resetn && $realtime - t_rel > 100) hb_t.push_back($realtime);

  // the serial line idles high while reset is held
  always @(txd or resetn) begin
    if (!resetn) begin
      #1000;
      if (!resetn && txd !== 1'b1) fail("UART_RXD_OUT is not high while reset is held");
    end
  end

  // --- sender -----------------------------------------------------------------------------------------------------------------
  task automatic send_byte(input byte c);
    rxd = 1'b0;
    #(BIT_NS);
    for (int i = 0; i < 8; i++) begin
      rxd = c[i];
      #(BIT_NS);
    end
    rxd = 1'b1;
    #(BIT_NS);
    if (c == 8'h0D) t_cr = $realtime;
  endtask

  task automatic send_str(input string s);
    for (int i = 0; i < s.len(); i++) send_byte(s[i]);
  endtask

  task automatic send_line(input string s);
    send_str(s);
    send_byte(8'h0D);
  endtask

  // --- checks -----------------------------------------------------------------------------------------------------------------
  // the next line from the design (CR LF stripped); fails after limit_ms with no complete line
  task automatic get_line(output string line, output realtime t_first, input real limit_ms);
    realtime stop;
    byte c;
    bit cr;
    line = "";
    cr = 0;
    t_first = 0;
    stop = $realtime + limit_ms * 1.0e6;
    forever begin
      while (rx_q.size() == 0) begin
        if ($realtime > stop) fail($sformatf("no complete reply line within %0.1f ms; got \"%s\"", limit_ms, printable(line)));
        #1000;
      end
      c = rx_q.pop_front();
      if (t_first == 0) t_first = rx_t[0];
      void'(rx_t.pop_front());
      if (cr) begin
        if (c != 8'h0A) fail($sformatf("CR not followed by LF after \"%s\"", printable(line)));
        return;
      end
      if (c == 8'h0D) cr = 1;
      else if (c == 8'h0A) fail($sformatf("LF without CR after \"%s\"", printable(line)));
      else line = {line, string'(c)};
      if (line.len() > 90) fail($sformatf("reply too long: \"%s\"", printable(line)));
    end
  endtask

  task automatic expect_line(input string want, input real limit_ms = 15.0);
    string got;
    realtime t;
    get_line(got, t, limit_ms);
    if (got != want) fail($sformatf("expected \"%s\", got \"%s\"", printable(want), printable(got)));
  endtask

  // one command, its reply, which must start within 10 ms of the CR
  task automatic cmd(input string s, input string want);
    string got;
    realtime t;
    send_line(s);
    get_line(got, t, 20.0);
    if (got != want) fail($sformatf("sent \"%s\", expected \"%s\", got \"%s\"", printable(s), printable(want), printable(got)));
    if (t - t_cr > 10.0e6) fail($sformatf("reply to \"%s\" started %0.2f ms after the CR", printable(s), (t - t_cr) / 1.0e6));
  endtask

  task automatic expect_silence(input real ms);
    #(ms * 1.0e6);
    if (rx_q.size() != 0) fail($sformatf("unexpected output: first character %02x", rx_q[0]));
  endtask

  task automatic expect_led(input logic [15:0] v, input string what);
    if (led !== v) fail($sformatf("%s: LED is %h, expected %h", what, led, v));
  endtask

  task automatic do_reset(input real hold_us);
    resetn = 1'b0;
    reset_epoch++;
    #(hold_us * 1000.0);
    rx_q = {};
    rx_t = {};
    @(negedge clk);
    resetn = 1'b1;
    t_rel = $realtime;
    hb_t = {};
  endtask

  task automatic boot();
    expect_line("MBVCON 1.0 SELFTEST PASS", 10.0);
  endtask

  // the uptime reply to a T sent now, checked against the clock: returns the value
  task automatic uptime(output int ms);
    string got, num;
    realtime t;
    real lo, hi;
    send_line("T");
    get_line(got, t, 20.0);
    if (got.len() < 3 || got.substr(0, 1) != "T=") fail($sformatf("uptime reply \"%s\"", printable(got)));
    num = got.substr(2, got.len() - 1);
    for (int i = 0; i < num.len(); i++)
      if (num[i] < "0" || num[i] > "9") fail($sformatf("uptime not decimal: \"%s\"", printable(got)));
    if (num.len() > 1 && num[0] == "0") fail($sformatf("uptime has a leading zero: \"%s\"", got));
    ms = num.atoi();
    lo = $floor((t_cr - t_rel) / 1.0e6) - 2;
    hi = $floor((t - t_rel) / 1.0e6) + 2;
    if (ms < lo || ms > hi) fail($sformatf("uptime %0d ms, true time between %0.0f and %0.0f", ms, lo + 2, hi - 2));
  endtask

  // the heartbeat changes are period_ms apart, with no error that builds up
  task automatic check_hb(input int n, input real period_ms, input real tol_total_ns, input real tol_one_ns);
    realtime d, t0;
    hb_t = {};
    t0 = $realtime;
    while (hb_t.size() < n + 1) begin
      #1000;
      if (hb_t.size() == 0 && $realtime - t0 > (period_ms * 3) * 1.0e6) fail("no heartbeat");
      if (hb_t.size() > 0 && $realtime - hb_t[$] > (period_ms * 1.5) * 1.0e6) fail("the heartbeat stopped");
    end
    for (int i = 1; i <= n; i++) begin
      d = hb_t[i] - hb_t[i-1] - period_ms * 1.0e6;
      if (d > tol_one_ns || d < -tol_one_ns) fail($sformatf("heartbeat interval %0d is off by %0.1f ns", i, d));
    end
    d = hb_t[n] - hb_t[0] - n * period_ms * 1.0e6;
    if (d > tol_total_ns || d < -tol_total_ns) fail($sformatf("heartbeat: %0d intervals are off by %0.1f ns in total", n, d));
  endtask

  // --- tests ------------------------------------------------------------------------------------------------------------------
  function automatic string rep(input string c, input int n);
    string r = "";
    for (int i = 0; i < n; i++) r = {r, c};
    return r;
  endfunction

  task automatic t_banner();
    boot();
    expect_led(16'h0000, "after reset");
    if (hb !== 1'b0) fail("LED16_G not 0 after reset");
    expect_silence(1.0);
    if (HB == 0 && hb_t.size() != 0) fail("the default heartbeat changed in the first milliseconds");
  endtask

  task automatic t_leds();
    boot();
    cmd("L", "L=0000");
    cmd("L FFFF", "OK");
    expect_led(16'hFFFF, "L FFFF");
    cmd("L A5C3", "OK");
    expect_led(16'hA5C3, "L A5C3");
    cmd("L", "L=A5C3");
    cmd("L 5A3C", "OK");
    expect_led(16'h5A3C, "L 5A3C");
    cmd("L 8001", "OK");
    expect_led(16'h8001, "L 8001");
    cmd("L", "L=8001");
    expect_led(16'h8001, "after reading");
  endtask

  task automatic t_leds_digits();           // H2
    boot();
    cmd("L f", "OK");
    expect_led(16'h000F, "L f");
    cmd("L", "L=000F");
    cmd("L aB", "OK");
    expect_led(16'h00AB, "L aB");
    cmd("L 1c0", "OK");
    expect_led(16'h01C0, "L 1c0");
    cmd("L 0", "OK");
    cmd("L", "L=0000");
  endtask

  task automatic t_bad_arg();               // H2, H5
    boot();
    cmd("L 1234", "OK");
    cmd("L G", "ERR ARG");
    cmd("L 12345", "ERR ARG");
    cmd("L 12 ", "ERR ARG");
    cmd("L ", "ERR ARG");
    cmd("E", "ERR ARG");
    cmd("E ", "ERR ARG");
    expect_led(16'h1234, "after bad arguments");
    cmd("L", "L=1234");
  endtask

  task automatic t_bad_cmd();               // H6, H7
    boot();
    cmd("X", "ERR CMD");
    cmd("t", "ERR CMD");
    cmd("T 1", "ERR CMD");
    cmd("SX", "ERR CMD");
    cmd("L5", "ERR CMD");
    cmd("Ehi", "ERR CMD");
    cmd({"T", string'(8'h08)}, "ERR CMD");
    cmd("S", "S=PASS");
  endtask

  task automatic t_echo();
    boot();
    cmd("E hello", "E=hello");
    cmd("E  two  spaces ", "E= two  spaces ");
    cmd("E ~!@#$%^&*()_+{}|:<>?", "E=~!@#$%^&*()_+{}|:<>?");
    cmd({"E ", rep("abcdefghij", 6), "XY"}, {"E=", rep("abcdefghij", 6), "XY"});      // 64 characters: the longest line
  endtask

  task automatic t_long_line();
    boot();
    cmd({"E ", rep("k", 63)}, "ERR LEN");                      // 65 characters
    cmd("S", "S=PASS");
    cmd({"L ", rep("1", 90)}, "ERR LEN");                      // one reply for the whole line
    expect_silence(1.0);
    expect_led(16'h0000, "over-long L");
    cmd("E ok", "E=ok");
  endtask

  task automatic t_line_ends();             // LF ignored, H3 empty line
    boot();
    send_str("\015\015\015");
    expect_silence(1.0);
    send_str("\nS\015\n");
    expect_line("S=PASS");
    expect_silence(0.5);
    send_str("E a\nb\n\015\n");
    expect_line("E=ab");
    expect_silence(1.0);
  endtask

  task automatic t_back_to_back();          // several commands with no gap, all sent while earlier replies go out
    boot();
    send_str("E 0123456789012345678901234567890123456789\015");        // 43 characters, a long reply
    send_str("L 00F0\015L\015S\015E second\015X\015E third-reply-in-order\015L 1F\015L\015E 9876543210\015E end\015");   // < 128 waiting
    expect_line("E=0123456789012345678901234567890123456789", 20.0);
    expect_line("OK");
    expect_line("L=00F0");
    expect_line("S=PASS");
    expect_line("E=second");
    expect_line("ERR CMD");
    expect_line("E=third-reply-in-order");
    expect_line("OK");
    expect_line("L=001F");
    expect_line("E=9876543210");
    expect_line("E=end");
    expect_silence(1.0);
    expect_led(16'h001F, "after back-to-back commands");
  endtask

  // about 120 characters waiting (spec.md: nothing is lost up to 128). Each "X" is 2 characters in and 9 out, so the queue
  // grows while the errors go out; the two long echoes that follow are the ones a small buffer would damage.
  task automatic t_waiting_120();
    string a, b;
    a = {rep("abcdefghij", 5), "ABCDEFGH"};
    b = {rep("0123456789", 5), "KLMNOPQR"};
    boot();
    send_str({rep("X\015", 20), "E ", a, "\015", "E ", b, "\015"});
    for (int i = 0; i < 20; i++) expect_line("ERR CMD", 20.0);
    expect_line({"E=", a}, 20.0);
    expect_line({"E=", b}, 20.0);
    expect_silence(1.0);
  endtask

  task automatic t_uptime();
    int a, b, c;
    realtime ta, tc;
    boot();
    uptime(a);
    ta = t_cr;
    #(3.0e6);
    uptime(b);
    #(4.3e6);
    uptime(c);
    tc = t_cr;
    if (b <= a || c <= b) fail($sformatf("uptime does not increase: %0d %0d %0d", a, b, c));
    if ((c - a) - (tc - ta) / 1.0e6 > 1.5 || (tc - ta) / 1.0e6 - (c - a) > 1.5)
      fail($sformatf("uptime advanced %0d ms in %0.2f ms", c - a, (tc - ta) / 1.0e6));
  endtask

  task automatic t_heartbeat();             // run with HB=1: 12 intervals, console idle
    boot();
    check_hb(12, 1.0, 150.0, 2000.0);
  endtask

  task automatic t_heartbeat_busy();        // run with HB=1: watched while a long echo is being sent back
    boot();
    send_line({"E ", rep("z", 55)});
    check_hb(5, 1.0, 5000.0, 5000.0);
    expect_line({"E=", rep("z", 55)}, 10.0);
  endtask

  task automatic t_reset_midline();
    int a;
    boot();
    cmd("L BEEF", "OK");
        send_str("L 12");
    #(200000.0);
    do_reset(3.0);
    boot();
    expect_led(16'h0000, "after a reset in the middle of a line");
    uptime(a);
    cmd("34", "ERR CMD");                       // the half-typed "L 12" is gone
    cmd("L", "L=0000");
  endtask

  task automatic t_reset_midreply();
    int a;
    boot();
    cmd("L 00FF", "OK");
    send_str("E abcdefghijklmnopqrstuvwxyz\015S\015");
    wait (rx_q.size() >= 5);
    #(31000.0);                                 // inside a character
    do_reset(2.0);
    boot();
    expect_led(16'h0000, "after a reset in the middle of a reply");
    expect_silence(1.0);                        // the queued S is gone
    cmd("S", "S=PASS");
    uptime(a);
  endtask

  initial begin
    if (!$value$plusargs("TEST=%s", test)) test = "banner";
    void'($value$plusargs("NONCE=%s", nonce));
    do_reset(2.0);
    case (test)
      "banner":         t_banner();
      "leds":           t_leds();
      "leds_digits":    t_leds_digits();
      "bad_arg":        t_bad_arg();
      "bad_cmd":        t_bad_cmd();
      "echo":           t_echo();
      "long_line":      t_long_line();
      "line_ends":      t_line_ends();
      "back_to_back":   t_back_to_back();
      "waiting_120":    t_waiting_120();
      "uptime":         t_uptime();
      "heartbeat":      t_heartbeat();
      "heartbeat_busy": t_heartbeat_busy();
      "reset_midline":  t_reset_midline();
      "reset_midreply": t_reset_midreply();
      default:          fail("no such test");
    endcase
    $display("RESULT %s %s PASS (at %0.3f ms)", nonce, test, $realtime / 1.0e6);
    $finish;
  end

  // one progress line a simulated millisecond (+PROGRESS): a long run is seen to be moving
  initial if ($test$plusargs("PROGRESS")) forever begin
    #(1.0e6);
    $display("PROGRESS %0t ps led=%h hb=%b txd=%b rxchars=%0d", $time, led, hb, txd, rx_q.size());
    $fflush();
  end

  initial begin
    #(400.0e6);
    fail("simulation time limit");
  end
endmodule
