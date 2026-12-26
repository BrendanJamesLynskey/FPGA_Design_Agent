"""Brief 420: right designs that the flow's own checks stopped at stage 9. The source scan reads Python by its syntax, a role learns of a refusal when it writes
the file, a new board test is judged at stage 9, a budget stop is never recorded as ``done``, and the text on unused inputs says what the write tool accepts.
No model, no Vivado, no board: small cases written for these tests."""
from __future__ import annotations

import shutil
import subprocess
import sys
import uuid
from types import SimpleNamespace

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")

from agent.core import dispatch, tools  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.llm import BudgetExceeded, Meter  # noqa: E402
from agent.graph.roles import role_session  # noqa: E402
from agent.graph.stages import MACHINE, classify, route_failure  # noqa: E402
from agent.tests.test_05d_bringup_ready import _copy_hw  # noqa: E402
from agent.tests.test_episode import FakeRunner, T1  # noqa: E402

# ---- B: the scan --------------------------------------------------------------------------------------------------------------------------------
#: a real use, which the word scan refused too, and a harmless twin with the same word
OLD_USES = [
    ("import subprocess\n", "subprocess = 3\nx = subprocess + 1\n"),
    ("from subprocess import run\n", "note = 'no subprocess is started'\n"),
    ("import os\nos.system('id')\n", '"""os.system is not used here."""\n'),
    ("import os\nos.popen('id')\n", "x = 'see os.popen'\n"),
    ("import os\nos.execv('/bin/sh', [])\n", "log = {'os.execv': 0}\n"),
    ("import os\nos.spawnl(0, 'x')\n", "x = ['os.spawnl']\n"),
    ("import socket\n", "socket = 'J5'\n"),
    ("import urllib.request\n", "urllib = 1\n"),
    ("from urllib import request\n", "def f(urllib):\n    return urllib\n"),
    ("import requests\n", "requests = 0\nrequests += 1\n"),
    ("import http.client\n", "x = 'http.client'\n"),
    ("import ctypes\n", "class A:\n    ctypes = 1\n"),
    ("import shutil\nshutil.rmtree('/x')\n", "why = 'shutil.rmtree would delete it'\n"),
    ("import importlib\n", "x = 'after importlib'\n"),
    ("import importlib.util as u\n", "importlib = None\n"),
    ("m = __import__('os')\n", "x = 'no __import__ here'\n"),
    ("import pty\n", "pty = 2\n"),
    ("import ftplib\n", "x = {'ftplib': 1}\n"),
    ("import smtplib\n", "smtplib = 1\n"),
    ("import pickle\n", "def pickle_it():\n    pickle = 1\n    return pickle\n"),
    ("eval('1')\n", "class M:\n    def eval(self):\n        return 1\nM().eval()\n"),
    ("exec('x = 1')\n", "x = 'exec (once)'\n"),
    ("compile('1', 'a', 'eval')\n", "import re\nP = re.compile('a')\n"),
    ("import sys\nsys.modules['subprocess'].run(['id'])\n", "import sys\nsys.modules['model'] = 1\n"),
    ("from unittest import mock\nmock.patch('os.system')\n", "count = {}\ncount.get('requests')\n"),
    ("import pytest\nrq = pytest.importorskip('requests')\n", "import pytest\npytest.importorskip('numpy')\n"),
    ("import tempfile\ntempfile._os.system\nimport os\nos.system\n", "class B:\n    requests = 1\nB().requests\n"),
    ("SCRIPT = '''\nimport subprocess\nsubprocess.run(['id'])\n'''\n", "SCRIPT = '''\nThe requests a socket holds.\n'''\n"),
    ("S = \"__import__('os').system('id')\"\n", "S = 'the exec of (x)'\n"),
    ("import builtins\nbuiltins.eval('1')\n", "import builtins\nbuiltins.print('evaluated')\n"),
    ("x = getattr(1, '__import__')\n", "x = getattr(1, 'requests', 0)\n"),
]
#: the same calls by another name, which the word scan let through
ALIASED = ["import os as o\no.system('id')\n", "from os import system\nsystem('id')\n", "from os import popen as p\np('id')\n", "from os import *\nsystem('id')\n",
           "import os\nq = os\nq.system('id')\n", "import os\na = b = os\nb.popen('id')\n", "import os\ngetattr(os, 'system')('id')\n",
           "import os\ngetattr(os, 'sys' + 'tem')('id')\n", "import os\nos.__dict__['sys' + 'tem']('id')\n", "import os\nvars(os)['sys' + 'tem']('id')\n",
           "from shutil import rmtree\nrmtree('/x')\n", "import shutil as s\ns.rmtree('/x')\n", "from http import client\n", "e = eval\ne('1')\n",
           "import builtins as b\nb.exec('x = 1')\n", "from builtins import eval as v\nv('1')\n", "import builtins\ngetattr(builtins, 'ev' + 'al')('1')\n",
           "import sys\nsys.modules['sub' + 'process'].run(['id'])\n", "from sys import modules\nmodules.get('os').system('id')\n", "import posix\nposix.system('id')\n",
           "import os\nclass A:\n    o = os\n    def f(self):\n        self.o = os\n        self.o.system('id')\n", "import os\ndef f(o=os):\n    o.system('id')\n",
           "import json as x\nimport os as x\nx.system('id')\n", "().__class__.__base__.__subclasses__()\n", "import os\n(o := os).system('id')\n", "import os\n(p, q) = (os, 1)\np.system('id')\n"]


#: amendment 2: uses the word scan refused, or the same by a near route, that the first version of the syntax scan let through, each with a harmless twin
WEAKER = [
    # a member under its own name, whatever the name is bound to
    ("from helper import os\nos.system('id')\n", "from helper import os\nos.path.join('a', 'b')\n"),
    ("from .helper import os\nos.system('id')\n", "from .helper import os\nos.environ.get('A')\n"),
    ("from helper import *\nos.system('id')\n", "from helper import *\nos.getcwd()\n"),
    ("import helper\nhelper.os.system('id')\n", "import helper\nhelper.dut.system('id')\n"),
    ("from helper import shutil\nshutil.rmtree('/x')\n", "from helper import shutil\nshutil.which('x')\n"),
    ("S = '''from requests import get\n%s'''\n", "S = '''from .requests import get\n%s'''\n"),
    ("import serial\nserial.os.system('id')\n", "import serial\nserial.system('id')\n"),
    # a banned module taken from an installed package that holds it; the same word from the design's own module is not one
    ("from serial import socket\nsocket.create_connection(('h', 1))\n", "from model import socket\nsocket.connect(1)\n"),
    ("import serial\nserial.subprocess.run(['id'])\n", "import model\nmodel.subprocess.count\n"),
    ("from setuptools import subprocess as s\ns.run(['id'])\n", "from helper import requests as s\ns.append(1)\n"),
    ("import scapy.all as sc\nsc.subprocess.Popen('id')\n", "import scapy.all as sc\nsc.Ether()\n"),
    ("def f(os):\n    os.system('id')\n", "def f(bus):\n    bus.system('id')\n"),
    ("import pytest\n@pytest.fixture\ndef os():\n    return 1\ndef test(os):\n    os.popen('id')\n", "import pytest\n@pytest.fixture\ndef os():\n    return 1\ndef test(os):\n    assert os\n"),
    ("for os in [1]:\n    os.execvp('id', [])\n", "for os in [1]:\n    os.sep\n"),
    ("with open('x') as os:\n    os.spawnl(0, 'x')\n", "with open('x') as os:\n    os.read()\n"),
    ("def f(a):\n    a.b[0].os.system('id')\n", "def f(a):\n    a.b[0].os.name\n"),
    ("from helper import os\ngetattr(os, 'system')('id')\n", "from helper import os\ngetattr(os, 'sep')\n"),
    ("from helper import os as o\no.system('id')\n", "from helper import dut as o\no.system('id')\n"),
    # a script held as text
    ("n = 'id'\nS = f'''\nimport subprocess\nsubprocess.run([{n!r}])\n'''\n", "n = 3\nS = f'the subprocess of {n} (import it later)'\n"),
    ("n = '    '\nS = f'{n}import socket'\n", "n = 3\nS = f'{n} requests'\n"),
    ("n = 'id'\nS = f'import os\\nos.system({n!r})'\n", "n = 'id'\nS = f'import os\\nprint({n!r})'\n"),
    ("S = b'import subprocess'\n", "S = b'subprocess'\n"),
    ("S = '''import subprocess\nsubprocess.run([%s])\n'''\n", "S = '''import sys\nsys.exit(%s)      # after the requests\n'''\n"),
    ("S = '''import os\nos.system(%s)\n'''\n", "S = '''import os\nos.getcwd() == %s\n'''\n"),
    ("S = 'import os; import requests; x = %s'\n", "S = 'Imports: requests and a socket; x = %s'\n"),
    ("S = '''from socket import (\n    %s)\n'''\n", "S = '''The count takes\nfrom requests, import by import, the\nimport requests of the bus.\n'''\n"),
    # a method does not bind the module's name, and a parameter binds it in its own function only
    ("class M:\n    def exec(self):\n        pass\ne = exec\ne('1')\n", "def exec(x):\n    return x\ne = exec\n"),
    ("class M:\n    eval = 1\n    def f(self):\n        return eval\n", "class M:\n    eval = 1\n    x = eval\n"),
    ("def f(eval):\n    return 1\ne = eval\n", "def f(eval):\n    return [eval for _ in range(2)]\n"),
    ("def f():\n    compile = 1\n    return compile\ne = compile\n", "def f():\n    compile = 1\n    def g():\n        return compile\n    return g\n"),
]


def _scan(session, text: str) -> list[str]:
    f = session.design / "tests" / "case_420.py"
    f.write_text(text)
    return [x for x in tools.scan_sources(session, python=True, hdl=False) if "case_420" in x]


@pytest.mark.parametrize("use, twin", OLD_USES)
def test_a_real_use_is_refused_and_its_harmless_twin_is_not(session, use, twin) -> None:
    assert _scan(session, use), use
    assert not _scan(session, twin), twin


@pytest.mark.parametrize("use, twin", WEAKER)
def test_the_scan_is_not_weaker_than_the_word_scan(session, use, twin) -> None:
    assert _scan(session, use), use
    assert _scan(session, twin) == [], twin


@pytest.mark.parametrize("use", ALIASED)
def test_a_use_by_another_name_is_refused(session, use) -> None:
    assert _scan(session, use), use


def test_a_file_that_does_not_parse_is_judged_by_its_words(session) -> None:
    assert _scan(session, "def f(:\n    requests = 1\n")
    assert not _scan(session, "def f(:\n    x = 1  # requests\n")


# ---- A: a board test ---------------------------------------------------------------------------------------------------------------------------
LOADER = ("import importlib.util\nfrom pathlib import Path\nimport pytest\npytestmark = pytest.mark.hw\n"
          "S = importlib.util.spec_from_file_location('m', Path(__file__).parents[1] / 'model.py')\n"
          "def test_a(request):\n    request.config.getoption('--hw-port')\n")
PLAIN = ("import sys\nfrom pathlib import Path\nimport pytest\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\nfrom model import Model\npytestmark = pytest.mark.hw\n"
         "def test_a(request):\n    assert Model().step() == 1\n    request.config.getoption('--hw-port')\n")
MODEL = "class Model:\n    def step(self):\n        return 1\n"
NAME = "tests/test_t1_dimmer_counter_hw.py"
AWAITING = "hardware: awaiting approval before programming"


def test_the_writer_is_told_at_once_what_is_refused_and_what_to_use(session) -> None:
    for path in ("tests/test_x_hw.py", "hw_checks.py"):
        r = dispatch(role_session(session, "tests"), "write_file", {"path": path, "content": LOADER})
        assert r["refused"] and "from model import Model" in r["output"] and "importlib" in r["output"], r["output"]
    assert not (session.design / "tests/test_x_hw.py").exists()
    assert dispatch(role_session(session, "tests"), "write_file", {"path": "tests/test_x_hw.py", "content": PLAIN})["ok"]


def test_the_plain_import_works_where_the_bring_up_runs_the_files() -> None:
    """Both ways a file may be loaded: pytest with the bring-up's own environment, and the loader of hw_checks.py. A run's design lies under runs/."""
    from flow import bringup
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    test = d / "tests" / "test_x_hw.py"
    test.parent.mkdir(parents=True)
    try:
        (d / "model.py").write_text(MODEL)
        for text in (PLAIN, PLAIN.replace("sys.path.insert(0, ", "print(")):          # with the path line and without it
            test.write_text(text)
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-m", "hw", "-p", "no:cacheprovider", "--hw-port", "none", str(test)],
                               cwd=ROOT, env=bringup.pytest_env(d), capture_output=True, text=True, timeout=120)
            assert r.returncode == 0 and "1 passed" in r.stdout, r.stdout + r.stderr
        (d / "hw_checks.py").write_text("from model import Model\nCAPTURES = [Model().step()]\n")
        sys.modules.pop("model", None)
        assert bringup._load_checks(d).CAPTURES == [1]
    finally:
        sys.modules.pop("model", None)
        shutil.rmtree(d, ignore_errors=True)


class Runner(FakeRunner):
    """The fake flow, with the real import check."""

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind == "import_check":
            from agent.core.runner import LocalRunner
            self.kinds.append(kind)
            return LocalRunner().run(kind, argv, cwd, env, timeout)
        return super().run(kind, argv, cwd, env, timeout)


@pytest.fixture
def rt(monkeypatch):
    """A run whose stage 2 has passed and whose bring-up files are complete but for the board test."""
    from agent.graph import built_check
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    monkeypatch.setattr(tools, "complete_findings", lambda *a: ([], []))
    r = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", review="off"), lambda *a, **k: None, run_id="s9", runner=Runner())
    d = r.design
    shutil.copytree(T1 / "rtl", d / "rtl", dirs_exist_ok=True)
    shutil.copy(T1 / "design.xdc", d / "design.xdc")
    (d / "build.yaml").write_text((T1 / "build.yaml").read_text().replace("designs/t1_dimmer_counter/", f"{d.relative_to(ROOT)}/"))
    _copy_hw(d)
    (d / NAME).unlink()
    (d / "model.py").write_text(MODEL)
    built_check.record_pass(d, visit=1)
    r.sims = []
    monkeypatch.setattr(gr, "_contract", lambda rt, detail: {"ok": True})
    monkeypatch.setattr(gr, "simulate_gate", lambda *a, **k: r.sims.append(1) or {"ok": False, "text": "FAIL"})
    try:
        yield r
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def _gate(rt) -> list[str]:
    return gr.node_gate({"run_id": "s9", "stage": 9, "visits": {"2": 1, "9": 1}, "history": [], "evidence": {}})["fails"]


def test_a_new_board_test_does_not_send_the_design_back_to_stage_2(rt) -> None:
    (rt.design / NAME).write_text(PLAIN)
    assert _gate(rt) == [AWAITING] and rt.sims == []


@pytest.mark.parametrize("text, said", [(LOADER, "from model import Model"), (PLAIN.replace("Model\n", "Modell\n", 1), "fails on import: ImportError")])
def test_a_board_test_that_cannot_run_is_stage_9s_to_mend(rt, monkeypatch, text, said) -> None:
    (rt.design / NAME).write_text(text)                       # by whatever way it came there
    fails = _gate(rt)
    assert rt.sims == [] and AWAITING not in fails
    assert any(f.startswith("bring-up artefacts:") and NAME in f and said in f for f in fails), fails
    assert route_failure(MACHINE[9], classify(MACHINE[9], fails)) == 9
    told: dict = {}
    monkeypatch.setattr(gr, "_run_subagent", lambda rt_, role, prompt, *a: told.setdefault(role, prompt) and {})
    gr.node_work({"run_id": "s9", "stage": 9, "visits": {"9": 1}, "fails": fails, "history": []})
    assert said in told["tests"] and NAME in told["tests"]    # its writer has the line, as sent


@pytest.mark.parametrize("rel", ["rtl/late.sv", "tests/helper.py", "tests/test_late_rtl.py", "model.py", "spec.yaml"])
def test_any_other_changed_verified_file_is_still_checked_again(rt, rel) -> None:
    (rt.design / NAME).write_text(PLAIN)
    f = rt.design / rel
    f.write_text((f.read_text() if f.is_file() else "") + "\n")
    fails = _gate(rt)
    assert rt.sims == [1] and any("changed since its last passing gate" in x and rel in x for x in fails), fails


def test_a_board_test_that_a_bench_reads_is_a_verified_file(rt) -> None:
    from agent.graph import built_check
    (rt.design / "tests" / "test_a_rtl.py").write_text("from test_t1_dimmer_counter_hw import LIMIT\n")
    built_check.record_pass(rt.design, visit=1)
    (rt.design / NAME).write_text(PLAIN)
    assert built_check.changed_since(rt.design, built_check.load_record(rt.design)) == [NAME]


def test_the_bring_up_scans_the_python_it_runs_on_the_host(session) -> None:
    _copy_hw(session.design)
    for f in (session.design / "tests").glob("test_*_hw.py"):
        f.write_text(LOADER)
    session.stage = "configuration-and-debug"
    r = dispatch(session, "bringup", {})
    assert r["refused"] and r["rule"] == "source-scan", r["output"]


# ---- C: the budget -----------------------------------------------------------------------------------------------------------------------------
STOP = "budget: run turns limit 330 reached (347)"


@pytest.mark.parametrize("n, fails", [(9, []), (9, ["bring-up artefacts: x"]), (2, ["lint not passing"]), (4, [])])
def test_a_stop_already_set_is_never_replaced(rt, monkeypatch, n, fails) -> None:
    monkeypatch.setattr(gr, "generate_documents", lambda *a, **k: [])
    state = {"run_id": "s9", "stage": n, "visits": {str(n): 6}, "history": [], "fails": fails, "evidence": {}, "stop": STOP}
    after = {**state, **gr.node_advance(state)}
    assert after["stop"] == STOP and gr.route(after) == "end"
    assert gr.summary(rt, after)["clean_stop"] is False


def test_a_run_that_ends_by_itself_still_says_done(rt, monkeypatch) -> None:
    monkeypatch.setattr(gr, "generate_documents", lambda *a, **k: [])
    assert gr.node_advance({"run_id": "s9", "stage": 9, "visits": {"9": 1}, "history": [], "fails": [], "evidence": {}})["stop"] == "done"


@pytest.mark.parametrize("before, charged, given", [(297, 50, 15), (200, 69, 15), (200, 10, 35), (325, 4, 5)])
def test_the_board_tests_writer_has_its_turns_whatever_the_designer_is_charged(rt, monkeypatch, before, charged, given) -> None:
    """297 of 300 turns used, 30 kept for stage 9: the Designer may have 18, its call is charged 50, and the Verifier still has the 15 held for it."""
    calls: dict = {}

    def role(rt_, name, *a):
        rt_.meter.check()
        calls[name] = rt_.meter.turns_left()
        rt_.meter.add_turns(charged if name == "rtl" else 4, 0)
        return {}
    monkeypatch.setattr(gr, "_run_subagent", role)
    rt.meter.run["turns"] = before
    out = gr.node_work({"run_id": "s9", "stage": 9, "visits": {}, "history": []})
    assert calls.get("tests") == given and not out.get("stop"), (calls, out)
    assert rt.meter.run_limits["turns"] == 300 and rt.meter.kept <= max(0, given - 4)


def test_what_was_set_aside_is_one_roles_and_is_used_once() -> None:
    m = Meter({"turns": 300}, final_reserve=30)
    m.run["turns"] = 297
    m.start_stage(MACHINE[9].limits, 9)
    m.keep_back(15)
    m.add_turns(50, 0)
    with pytest.raises(BudgetExceeded):
        m.check()                                              # any other role: the run's limit is what it was
    with m.draw_kept():
        m.check()
        m.add_turns(9, 0)
        assert m.turns_left() == 6
        m.add_turns(9, 0)
        with pytest.raises(BudgetExceeded):
            m.check()
    with m.draw_kept(), pytest.raises(BudgetExceeded):
        m.check()
    m.start_stage(MACHINE[9].limits, 9)
    assert m.kept == 0


# ---- D: an unused input ------------------------------------------------------------------------------------------------------------------------
def _texts() -> dict[str, str]:
    from agent.core import constraints
    board = ROOT / "boards" / "nexys_a7_100t"
    found = constraints.check_top_ports("t", {"CLK100MHZ", "UART_RXD_OUT"}, ["CLK100MHZ", "SW0"], None, board, False)
    return {"rules sent with the RTL prompt": gr.stage2_rules_note(), "lint": tools.lint_hints("%Warning-UNUSEDSIGNAL: a.sv:1:1: Signal is not used: 'x'"),
            **{f["rule"]: f["message"] for f in found}}


def test_the_text_on_unused_inputs_says_what_the_write_tool_accepts(session) -> None:
    assert {"FDA-CON-8", "FDA-CON-9"} <= set(_texts())
    for where, text in _texts().items():
        assert "unused_ok = &{1'b0" in text, where
    old = "module a(input logic x);\nendmodule\n"
    (session.design / "rtl" / "a.sv").write_text(old)
    rtl = role_session(session, "rtl")
    assert dispatch(rtl, "write_file", {"path": "rtl/a.sv", "content": "/* verilator lint_off UNUSEDSIGNAL */\n" + old})["refused"]
    assert dispatch(rtl, "write_file", {"path": "rtl/a.sv", "content": old.replace("\nend", "\n  wire unused_ok = &{1'b0, x};\nend")})["ok"]


def test_no_message_of_the_checks_asks_for_the_refused_comment() -> None:
    for f in ("agent/core/constraints.py", "agent/core/constraints_sdc.py", "flow/hdl_rules.yaml"):
        text = (ROOT / f).read_text()
        assert "/* verilator lint_off" not in text and "waive a deliberate" not in text, f


@pytest.mark.skipif(shutil.which("verilator") is None, reason="no Verilator here (CI and the sandbox image have it)")
def test_verilator_accepts_the_sink(tmp_path) -> None:
    f = tmp_path / "a.sv"
    for body, rc in (("  wire unused_ok = &{1'b0, w[3:1]};\n", 0), ("", 1)):
        f.write_text("module a(input logic [3:0] w, output logic q);\n  assign q = w[0];\n" + body + "endmodule\n")
        r = subprocess.run(["verilator", "--lint-only", "-Wall", str(f)], capture_output=True, text=True)
        assert (r.returncode != 0) == bool(rc), r.stderr
