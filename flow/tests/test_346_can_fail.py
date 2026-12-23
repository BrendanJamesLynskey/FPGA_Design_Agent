"""Brief 346: the parts of the "can this test fail" check that need no simulator: the dropped-action mutant, the names a requirement's text stands for, which mutants
count for it, and the conditions around a line."""
from __future__ import annotations

from flow import can_fail as cf
from flow import mutation_blind

RTL = """module m (input logic clk);
    assign do_init = sel_ctrl && h_wdata[0];
    assign sel_ctrl = h_we && (h_addr == A_CTRL);
    always_ff @(posedge clk) begin
        if (rst) begin
            crc_q <= CRC_INIT;
        end else begin
            if (do_init) begin
                crc_q <= 32'hFFFFFFFF;
            end else if (push_n <= 3'd2) crc_q <= step(crc_q);
            for (int i = 0; i <= 3; i++) x[i] <= 1'b0;
        end
    end
endmodule
"""


def drops(tmp_path):
    f = tmp_path / "m.sv"
    f.write_text(RTL)
    return f, mutation_blind.drop_candidates([f])


def test_dropped_action_holds_the_register_and_leaves_comparisons_alone(tmp_path):
    f, found = drops(tmp_path)
    assert [(m["line"], m["new_line"]) for m in found] == [(6, "crc_q <= crc_q;"), (9, "crc_q <= crc_q;"), (10, "end else if (push_n <= 3'd2) crc_q <= crc_q;")]
    assert "crc_q <= crc_q;" in mutation_blind.apply(found[1], RTL)
    assert not any(m["class"] == "dropped_action" for m in mutation_blind.candidates([f])), "opt-in: seeded samples of older records must not move"


def test_guards_are_the_enclosing_conditions_not_the_sibling_branches(tmp_path):
    _, found = drops(tmp_path)
    g = cf.guards(RTL.splitlines(), found[1]["line"], found[1]["col"])
    assert "do_init" in g and "rst" not in g and "push_n" not in g


def test_terms_and_names():
    assert cf.terms("CRC reads 0x00000000 after INIT with no bytes pushed.") == ["crc", "init", "byte", "pushed"]
    assert cf.matching("crc", {"crc_q", "rdata"}) == {"crc_q"}
    assert cf.matching("busy_cycles", {"busy_cnt", "other"}) == {"busy_cnt"}
    assert cf.matching("march_errs", {"march_errs", "march_state"}) == {"march_errs"}
    assert cf.matching("point", {"seg_lo", "count"}) == set()
    assert "CTRL" in cf.aliases([RTL])["do_init"]


def test_focus_needs_one_term_on_the_target_and_another_on_the_condition(tmp_path):
    f, found = drops(tmp_path)
    info = {m["name"]: {"line": cf.idents(m["old_line"]), "guard": cf.idents(cf.guards(RTL.splitlines(), m["line"], m["col"])), "target": {m["target"]}} for m in found}
    rel, focus = cf.relevance(["crc", "init"], found, info)
    assert len(rel) == 3 and focus == [found[1]["name"]]
    assert cf.relevance(["point", "dark"], found, info) == ([], [])


def test_files_outside_the_simulated_hierarchy_are_not_mutated(tmp_path):
    (tmp_path / "top.sv").write_text("module top; core u_core (); endmodule\n")
    (tmp_path / "core.sv").write_text("module core; leaf #(.W(1)) u_leaf (); endmodule\n")
    (tmp_path / "leaf.sv").write_text("module leaf; endmodule\n")
    files = sorted(tmp_path.glob("*.sv"))
    assert [p.name for p in cf.reachable(files, "core")] == ["core.sv", "leaf.sv"]
