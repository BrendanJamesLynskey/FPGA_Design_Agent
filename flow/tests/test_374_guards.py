"""Brief 374: what any run's design may name, where a run may run from, and the run's records. No tool runs."""
import json
from pathlib import Path

import pytest

pytest.importorskip("jsonschema")          # the agent's packages: some CI jobs collect flow/tests without them
pytest.importorskip("mcp")

from agent.claude_code_arm import arm
from agent.core import runner as rn
from agent.core.session import ROOT
from agent.graph import run as gr
from flow import design_guard as G


@pytest.fixture
def tree(tmp_path):
    d = tmp_path / "runs" / "r" / "x"
    for p in (d / "rtl", d / "data", d / "build", d / "verif" / "checkers", tmp_path / "shell" / "rtl", tmp_path / "flow" / "cdc_models",
              tmp_path / "pilots" / "p" / "hidden", tmp_path / "tests"):
        p.mkdir(parents=True)
    for f in (d / "data" / "rom.hex", d / "verif" / "checkers" / "v_macros.svh", tmp_path / "flow" / "cdc_models" / "m.sv",
              tmp_path / "pilots" / "p" / "hidden" / "key.svh", tmp_path / ".env", d / "build" / "planted.svh"):
        f.write_text("x\n")
    return tmp_path, d


@pytest.mark.parametrize("line", [
    '`include "v_macros.svh"', '`include "uvm_macros.svh"', '`include "flow/cdc_models/m.sv"', 'initial $readmemh(ROM_FILE, rom);',
    'initial $readmemh({"../", ROM_FILE}, rom);', 'initial $readmemh("data/rom.hex", rom);', '$display("tests %0d/%0d", a, b);', '$display(".");',
    '// `include "pilots/p/hidden/key.svh"'])
def test_what_a_design_ordinarily_says_passes(tree, line):
    root, d = tree
    assert G.hdl_refusals("rtl/a.sv", line + "\n", root, d) == []


@pytest.mark.parametrize("line", [
    '`include "pilots/p/hidden/key.svh"', '`include `WHICH', '`include "notes.txt"', 'initial $readmemh(".env", rom);',
    'localparam F = "pilots/p/hidden/key.svh";', 'initial $readmemh({"pilots/p/", "hidden/"}, rom);', '`include "build/planted.svh"',
    'localparam F = "../../../../pilots/p/hidden/key.svh";'])
def test_a_file_outside_the_design_is_refused(tree, line):
    root, d = tree
    assert G.hdl_refusals("rtl/a.sv", line + "\n", root, d), line


def test_vhdl_strings_are_read_too(tree):
    root, d = tree
    assert G.hdl_refusals("rtl/a.vhd", 'file_open(f, "pilots/p/hidden/key.svh", read_mode);\n', root, d)
    assert G.hdl_refusals("rtl/a.vhd", '-- "pilots/p/hidden/key.svh"\nfile_open(f, "data/rom.hex", read_mode);\n', root, d) == []


def test_sources_and_generics(tree):
    root, d = tree
    (d / "rtl" / "a.sv").write_text("module a; endmodule\n")
    ok = {"sources": ["runs/r/x/rtl/*.sv"], "generics": {"W": 8, "F": "rom.hex"}}
    assert G.source_refusals(ok, root, d) == []
    for bad in ({"sources": ["pilots/p/hidden/*"]}, {"sources": ["runs/r/x/build/*.svh"]}, {**ok, "generics": {"F": ".env"}}):
        assert G.source_refusals(bad, root, d), bad


def test_links(tree):
    root, d = tree
    (d / "rtl" / "own.hex").symlink_to(d / "data" / "rom.hex")
    assert G.link_refusals(root, d) == []
    (d / "rtl" / "key.svh").symlink_to(root / "pilots" / "p" / "hidden" / "key.svh")
    (d / "build" / "env").symlink_to(root / ".env")
    assert len(G.link_refusals(root, d)) == 2


def test_graded_folders_of_a_task_inside_the_tree(tree, tmp_path_factory):
    root, _ = tree
    spec = root / "pilots" / "p" / "spec.md"
    assert [Path(p).name for p in G.graded_reachable(root, G.graded_candidates(spec, None))] == ["hidden"]
    outside = tmp_path_factory.mktemp("customer") / "spec.md"
    assert G.graded_reachable(root, G.graded_candidates(outside, None)) == []
    assert G.graded_reachable(root, G.graded_candidates(outside, None, ["pilots/p/hidden"]))          # given, and relative to the tree
    link = root / "way_out"
    link.symlink_to(outside.parent, target_is_directory=True)
    assert G.graded_reachable(root, [link])                                                           # a link in the tree is inside it


def test_the_run_stops_before_it_creates_anything(tmp_path, monkeypatch):
    monkeypatch.delenv("FDA_ALLOW_GRADED_IN_TREE", raising=False)
    monkeypatch.setattr(gr, "RUNS", tmp_path / "runs")
    cfg = gr.Config(spec_md=tmp_path / "spec.md", name="x", graded_paths=("flow/tests",))
    with pytest.raises(gr.ArmBlocked, match="graded folders"):
        gr.new_runtime(cfg, lambda *a, **k: None, run_id="g")
    assert not (tmp_path / "runs").exists()


def test_the_formal_run_mounts_a_scratch_folder_and_the_suite(tmp_path, monkeypatch):
    d = tmp_path / "designs" / "x"
    d.mkdir(parents=True)
    oss = tmp_path / "oss"
    (oss / "bin").mkdir(parents=True)
    (oss / "bin" / "sby").write_text("")
    monkeypatch.setenv("FDA_OSS_CAD", str(oss))
    seen = []

    class Spy:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            seen.append(argv)
            out = d / "build" / "formal_scratch" / "formal" / "j_bmc"
            out.mkdir(parents=True)
            (out / "status").write_text("PASS\n")
            (out / "leak").symlink_to(tmp_path / "secret")
            return rn.RunResult(0, "", "", 0.0)

    (tmp_path / "secret").write_text("s")
    rn.ContainerRunner(d, tmp_path, inner=Spy()).run("formal", ["flow/formal.sh", "designs/x"], tmp_path)
    assert f"{d}/build/formal_scratch:{tmp_path}/build/verif:rw" in seen[0] and f"{oss}:{oss}:ro" in seen[0]
    got = tmp_path / "build" / "verif" / "formal" / "j_bmc"
    assert (got / "status").read_text() == "PASS\n" and not (got / "leak").exists()


def _stream(tmp_path):
    use = lambda i, name: {"type": "tool_use", "id": i, "name": f"mcp__{arm.MCP_NAME}__{name}", "input": {}}          # noqa: E731
    lines = [{"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 1, "output_tokens": 2}, "content": [use("a", "lint"), use("b", "lint")]}},
             {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": True,
                                                       "content": json.dumps({"ok": False, "refused": True, "rule": "source-scan"})}]}},
             {"type": "result", "usage": {"input_tokens": 3, "output_tokens": 5, "cache_read_input_tokens": 7, "cache_creation_input_tokens": 11}}]
    return [json.dumps(x) for x in lines]


def test_the_records_come_from_the_streams(tmp_path):
    info = arm.parse_stream(_stream(tmp_path), None, "s")
    assert info["tools"] == {"lint": 2} and info["refused"] == {"source-scan": 1}
    assert info["token_split"] == {"input": 3, "output": 5, "cache_write": 11, "cache_read": 7}
    assert sum(info["token_split"].values()) == info["tokens"]["input"] + info["tokens"]["output"]
    (tmp_path / "claude_code").mkdir()
    (tmp_path / "claude_code" / "001.jsonl").write_text("\n".join(_stream(tmp_path)) + "\n")
    (tmp_path / "claude_code_calls.jsonl").write_text(json.dumps({"tag": "001", "role": "rtl", "tokens": {"input": 1, "output": 2}}) + "\n")
    got = arm.usage_from_streams(tmp_path)
    assert got["tools_by_role"] == {"rtl": {"lint": 2}} and got["token_split"]["cache_read"] == 7


def test_context_management_is_not_applicable_on_the_claude_code_arm():
    cfg = gr.Config(spec_md=ROOT / "README.md", name="x", harness_arms="H1")
    assert gr.context_management(cfg, ["claude_code"]) == "not applicable"
    assert gr.context_management(cfg, ["deepagents"]) == "H1"
    assert gr.context_management(cfg, ["claude_code", "deepagents"]) == "H1 (Deep Agents roles only)"
