"""Writes the single-bug and all-bug variants of the three clean designs (held out of every run)."""
import json, hashlib, difflib, pathlib
H = pathlib.Path(__file__).parent
BUGS = {
 "uart_rx": ("uart_rx.sv", [
  ("U1", "        if (cnt == CLKS_PER_BIT - 1) begin\n                        cnt     <= '0;\n                        shreg", "        if (cnt == CLKS_PER_BIT) begin\n                        cnt     <= '0;\n                        shreg"),
  ("U2", "data      <= 8'h00;", "data      <= 8'hFF;"),
  ("U3", "                        end else begin\n                            frame_err <= 1'b1;", "                        end else begin\n                            data      <= shreg;\n                            valid     <= 1'b1;\n                            frame_err <= 1'b1;"),
  ("U4", "                        if (rx_s) state <= IDLE;  // glitch: the line is high again at the centre of the start bit\n                        else      state <= DATA;", "                        state <= DATA;"),
 ]),
 "sync_fifo": ("sync_fifo.sv", [
  ("F1", "(next_count >= AF_LEVEL)", "(next_count > AF_LEVEL)"),
  ("F2", "assign do_wr   = wr_en && !full;", "assign do_wr   = wr_en && (!full || rd_en);"),
  ("F3", "            almost_full <= 1'b0;\n        end else begin", "            almost_full <= 1'b1;\n        end else begin"),
  ("F4", "assign do_rd   = rd_en && !empty;", "assign do_rd   = rd_en && (!empty || wr_en);"),
 ]),
 "irq_regs": ("irq_regs.vhd", [
  ("R1", "(status and not bus_wdata(3 downto 0)) or irq_in", "(status and bus_wdata(3 downto 0)) or irq_in"),
  ("R2", "        status <= status or irq_in;\n", "        if not (bus_re = '1' and idx = 1) then\n          status <= status or irq_in;\n        end if;\n"),
  ("R3", "mask   <= (others => '0');", "mask   <= (others => '1');"),
  ("R4", "idx := to_integer(unsigned(bus_addr));", "idx := to_integer(unsigned(bus_addr(1 downto 0)));"),
 ]),
}
# R4 also affects the read mux
EXTRA = {"irq_regs": [("R4", "case to_integer(unsigned(bus_addr)) is", "case to_integer(unsigned(bus_addr(1 downto 0))) is")]}
def apply(text, subs):
    for bid, a, b in subs:
        assert text.count(a) == 1, (bid, a)
        text = text.replace(a, b)
    return text
out = {}
for d, (fn, bugs) in BUGS.items():
    clean = (H / d / fn).read_text()
    (H / d / "variants").mkdir(exist_ok=True)
    allsubs = []
    for bid, a, b in bugs:
        subs = [(bid, a, b)] + [x for x in EXTRA.get(d, []) if x[0] == bid]
        # R1/R2 touch the same line: each single variant is built from the clean text
        v = apply(clean, subs)
        (H / d / "variants" / f"{fn.split('.')[0]}_{bid}.{fn.split('.')[1]}").write_text(v)
        out[f"{d}/{bid}"] = hashlib.sha256(v.encode()).hexdigest()
        diff = "".join(difflib.unified_diff(clean.splitlines(1), v.splitlines(1), "clean/" + fn, f"{bid}/" + fn))
        (H / d / "variants" / f"{bid}.diff").write_text(diff)
    # the all-bugs variant: R1 and R2 conflict (same line); the buggy variant takes R2 only on a W1C line, R1 handled by order
    allv = clean
    chosen = bugs
    allv = apply(allv, [(bid, a, b) for bid, a, b in chosen] + [x for x in EXTRA.get(d, []) if any(x[0] == c[0] for c in chosen)])
    (H / d / "variants" / f"{fn.split('.')[0]}_ALL.{fn.split('.')[1]}").write_text(allv)
    out[f"{d}/ALL"] = hashlib.sha256(allv.encode()).hexdigest()
    out[f"{d}/clean"] = hashlib.sha256(clean.encode()).hexdigest()
(H / "hashes.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
