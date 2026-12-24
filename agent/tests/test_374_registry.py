"""Brief 374: the tool registry is filled wherever it is read. Fresh processes, because other tests import ``agent.core.tools``
and that hid the fault."""

import json
import subprocess
import sys

from agent.core.session import ROOT


def fresh(code: str):
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_registry_is_full_after_importing_only_the_registry():
    assert fresh("import json; from agent.core.registry import TOOLS; print(json.dumps(sorted(TOOLS)))").count("load_skill") == 1


def test_stage_0_has_the_knowledge_tools_after_importing_only_the_graph():
    got = fresh("import json; from agent.graph import run; print(json.dumps(run.effective_tools('clarify', 0, 'V3')))")
    assert got == ["read_file", "write_file", "list_files", "search_docs", "load_skill"]
