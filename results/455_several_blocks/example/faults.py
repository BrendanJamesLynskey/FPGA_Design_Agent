#!/usr/bin/env python3
"""Plants one fault at a time in the reference and scores it with the hidden tests; also the reference and an empty stub. faults.py <out.json> <work folder>"""
import json, shutil, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "hidden"))
from score import score  # noqa: E402
# name -> (in one block or between blocks, file, old text, new text)
F = {
    "in_check_byte_not_tested": ("block", "order_rx.sv", "(head != (kind ^ count)) ? 2'd2 : ", ""),
    "in_count_200_refused": ("block", "order_rx.sv", "count > 200", "count >= 200"),
    "in_reply_check_byte_is_or": ("block", "reporter.sv", "{6'd0, status} ^ rows", "{6'd0, status} | rows"),
    "in_row_of_25": ("block", "expander.sv", "pos == 5'(ROW - 1)", "pos == 5'(ROW)"),
    "in_place_in_row_kept_over_reset": ("block", "expander.sv", "active <= 1'b0; pos <= '0; rows", "active <= 1'b0; rows"),
    "in_start_byte_inside_an_order_restarts_it": ("block", "order_rx.sv", "        case (idx)\n", "        if (head == 8'h3C) idx <= 2'd1; else case (idx)\n"),
    "in_offered_again_before_ack_falls": ("block", "needle.sv", "default: if (!ack_q[1]) state <= IDLE;", "default: state <= IDLE;"),
    "between_computer_never_told_to_wait": ("between", "knit_feeder.sv", ".rx, .wait_out,", ".rx, .wait_out(),"),
    "between_row_count_read_when_the_reply_is_sent": ("between", "knit_feeder.sv", ".done_valid, .done_ready, .done_status, .done_rows, .tx", ".done_valid, .done_ready, .done_status, .done_rows(st_rows), .tx"),
    "between_done_reports_dropped_when_reporter_is_full": ("between", "knit_feeder.sv", ".done_valid, .done_ready, .done_status, .done_rows);", ".done_valid, .done_ready(1'b1), .done_status, .done_rows);"),
    "between_done_when_last_stitch_is_offered": ("between", "needle.sv", "row_end <= st_row_end; state <= REQ;", "row_end <= st_row_end; state <= REQ; done_valid <= st_last;"),
    "between_stitch_taken_while_the_needle_is_busy": ("between", "knit_feeder.sv", ".st_valid, .st_ready, .st_real, .st_row_end, .st_last, .st_kind, .st_status, .st_rows);\n  needle", ".st_valid, .st_ready(st_ready || (stitch_req && st_real && !st_last)), .st_real, .st_row_end, .st_last, .st_kind, .st_status, .st_rows);\n  needle"),
}
STUB = "module knit_feeder(input logic clk, rst_n, rx, output logic tx, wait_out, stitch_req, output logic [2:0] stitch_kind, output logic row_end, input logic stitch_ack);\n  assign tx=1; assign wait_out=0; assign stitch_req=0; assign stitch_kind=0; assign row_end=0;\nendmodule\n"
out, work = Path(sys.argv[1]), Path(sys.argv[2])
only = sys.argv[3:]
got = json.loads(out.read_text()) if out.is_file() else {}
for name in ["reference", "stub", *F]:
    if (only and name not in only) or name in got:
        continue
    d = work / name
    shutil.rmtree(d, ignore_errors=True)
    if name == "stub":
        d.mkdir(parents=True); (d / "knit_feeder.sv").write_text(STUB)
    else:
        shutil.copytree(HERE / "reference" / "rtl", d)
        if name in F:
            _, f, old, new = F[name]
            t = (d / f).read_text(); assert t.count(old) == 1, (name, t.count(old))
            t = t.replace(old, new)
            if name == "between_done_when_last_stitch_is_offered":
                t = t.replace("          if (last) done_valid <= 1'b1;\n", "")
            if name == "in_offered_again_before_ack_falls":          # the reference holds off in two places; one alone changes nothing a user can see
                assert t.count("state == IDLE && !ack_q[1] && !done_valid") == 1
                t = t.replace("state == IDLE && !ack_q[1] && !done_valid", "state == IDLE && !done_valid")
            if name == "between_computer_never_told_to_wait":
                t = t.replace("  wire rst = rst_q[1];", "  wire rst = rst_q[1];\n  assign wait_out = 1'b0;")
            if name == "in_place_in_row_kept_over_reset":
                t = t.replace("  logic [4:0] pos;", "  logic [4:0] pos = '0;")
            (d / f).write_text(t)
    t0 = time.time()
    r = score(d, name)
    got[name] = {**r, "where": F[name][0] if name in F else "-", "seconds": round(time.time() - t0)}
    out.write_text(json.dumps(got, indent=1) + "\n")
    line = f"{name}: passes {sum(r['tests'].values())} of {len(r['tests'])}"
    print(line, [k for k, v in r['tests'].items() if not v], flush=True)
