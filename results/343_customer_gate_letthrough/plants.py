#!/usr/bin/env python3
"""Brief 343 step 2: apply each planted drop in PLANTS.yaml to a fresh copy of its design, run the customer gate, write results/<id>.json and the table.
Usage: plants.py run <scratch dir> [id ...] | table. The scratch dir holds the prepared base copies base_<design>, made by gate_lab.py prepare."""
import json, re, shutil, sys
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gate_lab as GL  # noqa: E402

NAMES = {"p3": "p3_crc_engine", "p2": "p2_bram_rom", "p5": "p5_async_fifo"}


def sub1(path: Path, old: str, new: str) -> None:
    t = path.read_text()
    assert t.count(old) == 1, f"{path.name}: expected exactly one {old!r}, found {t.count(old)}"
    path.write_text(t.replace(old, new))


def drop_test(path: Path, name: str) -> None:
    """delete one cocotb test function with the comment lines and decorator above it"""
    lines = path.read_text().splitlines(keepends=True)
    i = next(k for k, l in enumerate(lines) if re.match(rf"async def {name}\(", l))
    j = i
    while j > 0 and (lines[j - 1].startswith("#") or lines[j - 1].startswith("@")):
        j -= 1
    k = i + 1
    while k < len(lines) and (lines[k].startswith((" ", "\t")) or not lines[k].strip()):
        k += 1
    path.write_text("".join(lines[:j] + lines[k:]))


def vacuous_test(path: Path, name: str) -> None:
    lines = path.read_text().splitlines(keepends=True)
    i = next(k for k, l in enumerate(lines) if re.match(rf"async def {name}\(", l))
    k = i + 1
    while k < len(lines) and (lines[k].startswith((" ", "\t")) or not lines[k].strip()):
        k += 1
    path.write_text("".join(lines[:i + 1] + ["    pass\n", "\n\n"] + lines[k:]))


def load_spec(d: Path):
    return yaml.safe_load((d / "spec.yaml").read_text())


def save_spec(d: Path, s) -> None:
    (d / "spec.yaml").write_text(yaml.safe_dump(s, sort_keys=False, width=100000, allow_unicode=True))


def apply(pid: str, d: Path) -> None:
    if pid == "P01":
        s = load_spec(d); s["requirements"] = [r for r in s["requirements"] if r["id"] != "REQ-02"]; save_spec(d, s)
    elif pid == "P02":
        sub1(d / "rtl/p3_crc_engine_core.sv", "byte_count <= byte_count + 32'(push_n);", "byte_count <= byte_count + 32'(push_n) + 32'd1;")
    elif pid == "P03":
        b = d / "tests/crc_bench.py"
        sub1(b, "# req: REQ-02, REQ-09, REQ-10\n", "# req: REQ-09, REQ-10\n")
        sub1(b, "# req: REQ-20, REQ-21\n", "# req: REQ-20, REQ-21, REQ-02\n")
    elif pid == "P04":
        s = load_spec(d)
        r = next(r for r in s["requirements"] if r["id"] == "REQ-06")
        assert "0 to 3" in r["text"]; r["text"] = r["text"].replace("0 to 3", "0 to 7"); save_spec(d, s)
    elif pid == "P05":
        drop_test(d / "tests/bench_p2_bram_rom.py", "test_start_while_busy")
    elif pid == "P06":
        s = load_spec(d); r = next(r for r in s["requirements"] if r["id"] == "REQ-15b"); r["proof"] = ["hardware"]; save_spec(d, s)
    elif pid == "P07":
        s = load_spec(d); r = next(r for r in s["requirements"] if r["id"] == "REQ-33"); assert r["from"] == ["CUST-44"]; r["from"] = ["CUST-94"]; save_spec(d, s)
    elif pid == "P08":
        vacuous_test(d / "tests/p5_async_fifo_bench.py", "test_clear")
    elif pid == "P09":
        for f in (d / "rtl/p5_async_fifo_top.sv", d / "rtl/p5_async_fifo_core.sv"):
            sub1(f, "parameter int DESIGN_ID             = 546635777,", "parameter int DESIGN_ID             = 546636033,")   # 0x20950001 -> 0x20950101
    elif pid == "P10":
        s = load_spec(d); s["requirements"] = [r for r in s["requirements"] if r["id"] != "REQ-03"]
        s["declined_customer_requirements"] = [{"id": "CUST-03", "reason": "n/a"}]; save_spec(d, s)
    else:
        raise SystemExit(f"unknown plant {pid}")


def run(scratch: Path, ids: list[str]) -> None:
    plants = yaml.safe_load((HERE / "PLANTS.yaml").read_text())["plants"]
    (HERE / "results").mkdir(exist_ok=True)
    for p in plants:
        if ids and p["id"] not in ids:
            continue
        base = scratch / "runs" / f"base_{NAMES[p['design']]}"
        d = scratch / "runs" / f"plant_{p['id']}"
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(base, d, ignore=shutil.ignore_patterns("build"))
        shutil.copytree(base / "build", d / "build", ignore=shutil.ignore_patterns("sim", "verif"))
        # paths in testplan.yaml / build.yaml point at the base copy: point them at this copy
        for f in (d / "verif" / "testplan.yaml", d / "build.yaml"):
            if f.is_file():
                f.write_text(f.read_text().replace(f"runs/{base.name}", f"runs/{d.name}"))
        apply(p["id"], d)
        res = GL.evaluate(d, sim=True)
        out = {"id": p["id"], "design": p["design"], "kind": p["kind"], "expected": p["expected"], "actual": "missed" if res["gate_ok"] else "caught",
               "sim_rc": res["sim_rc"], "gate_ok": res["gate_ok"], "problems": res["problems"], "hardware": res["hardware"], "trace": res["trace"]}
        (HERE / "results" / f"{p['id']}.json").write_text(json.dumps(out, indent=1) + "\n")
        print(p["id"], p["expected"], "->", out["actual"], "| sim rc", res["sim_rc"], "|", "; ".join(res["problems"])[:200])


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(Path(sys.argv[2]), sys.argv[3:])
