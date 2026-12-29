"""A Navigator with one run that waits on a round of questions, for ``shoot_487.js``: ``python -m navigator.tests.demo_487 --port 8797 --workdir <tmp> [--round <json>]``.
The round is a planted one, or the ``pending.json`` a real run left. Nothing is started: the spawner is a fake, and what the page sends is printed. No model, no Vivado."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agent.graph import ask_form as af
from navigator import health as H
from navigator import server as SV
from navigator.tests import test_103s2_navigator as T
from navigator.tests import test_487_round as R
from navigator.tests.demo_stage2 import Mixed


class Told(T.FakeSpawner):
    def spawn(self, argv, cwd, env, log):
        print("SENT " + (argv[argv.index("--reply") + 1] if "--reply" in argv else " ".join(argv[3:])), flush=True)
        return super().spawn(argv, cwd, env, log)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8797)
    ap.add_argument("--workdir", type=Path, required=True)
    ap.add_argument("--round", type=Path)
    a = ap.parse_args()
    af.missing_prompts = lambda: ""
    w = a.workdir
    handoff, runs = w / "handoff", w / "runs"
    for d in (handoff, runs):
        d.mkdir(parents=True, exist_ok=True)
    (handoff / "usage_log.txt").write_text("")
    T.write_boards(w / "cfg")
    T.make_run(runs, R.RID)
    R.plant(runs)
    if a.round:
        (runs / R.RID / "pending.json").write_text(json.dumps(json.loads(a.round.read_text())))
    hl = H.Health(T.ROOT, handoff, Mixed(handoff, 46), config_dir=w / "cfg", sysfs_usb=w / "usb")
    app = SV.App(T.ROOT, handoff, runs, gate=lambda e: "demo", health=hl, state_dir=w / "state", config_dir=w / "cfg", spawner=Told(), transport=T.FakeTransport(handoff, T.SYS_OK))
    srv = SV.make_server(app, port=a.port)
    print(f"demo: http://127.0.0.1:{app.port}/?t={app.token}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
