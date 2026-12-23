#!/usr/bin/env python3
"""Turn a design's build.yaml (and probes.yaml) into Tcl that flow/build.tcl sources.

    python3 flow/prepare.py designs/t1_dimmer_counter --variant base|ila --out <build dir>

Writes ``<out>/inputs.tcl`` (top, part, sources, constraints, generics, out
dir, ILA switch, the board's thermal environment for report_power, and the implementation-only timing margin) and, for the ``ila`` variant, ``<out>/probes.tcl``. Prints a
JSON line with the build stamp: the first 8 hex digits of the SHA-256 over
every source and constraint file (path and content), so the same sources give
the same stamp in any clone and the shell's BUILD_STAMP register identifies them.
"""

from __future__ import annotations

import argparse
import re
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

try:
    from flow import srcorder
except ImportError:                     # run as a script: flow/ itself is on sys.path
    import srcorder                     # type: ignore[no-redef]
try:
    from flow import vhdl
except ImportError:
    import vhdl                         # type: ignore[no-redef]
try:
    from flow import ip_tcl_allow
except ImportError:
    import ip_tcl_allow                 # type: ignore[no-redef]
try:
    from flow import xdc_sites
except ImportError:
    import xdc_sites                    # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parents[1]


def tcl_list(items: list[str]) -> str:
    return "[list " + " ".join("{" + i + "}" for i in items) + "]"


def expand(patterns: list[str]) -> list[Path]:
    out: list[Path] = []
    for pat in patterns:
        hits = sorted(ROOT.glob(pat))
        if not hits:
            raise SystemExit(f"prepare: no files match {pat}")
        out += hits
    return out


def sources_sha256(files: list[Path]) -> str:
    h = hashlib.sha256()
    for f in files:
        h.update(str(f.relative_to(ROOT)).encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


PROBES_FORM = ("expected form: 'ila' a mapping {name, clock_net, depth (int)}, and a top-level 'probes' list of "
               "mappings {name, pins (a post-synthesis register output pin pattern), width (int)}")


def check_probes(data: dict[str, Any]) -> list[str]:
    """What flow/prepare.py reads from probes.yaml (a wrong shape was a KeyError traceback in the ILA build)."""
    errs = []
    ila = data.get("ila")
    if not isinstance(ila, dict) or not all(k in ila for k in ("name", "clock_net", "depth")):
        errs.append("'ila' must be a mapping with 'name', 'clock_net' and 'depth'")
    pr = data.get("probes")
    if not isinstance(pr, list) or not pr or not all(
            isinstance(p, dict) and p.get("name") and p.get("pins") and isinstance(p.get("width"), int) for p in pr):
        errs.append("'probes' must be a top-level non-empty list of mappings, each with 'name', 'pins' and an integer 'width'")
    return [*errs, PROBES_FORM] if errs else []


ILA_MAX_PORTS = 5      # brief 48: the free Basic licence tier on Vivado 2026.1 refuses an ILA with more than 5 probe ports (Chipscope 16-620)


def pack_probes(probes: list[dict[str, Any]], max_ports: int = ILA_MAX_PORTS, clock_net: str | None = None) -> list[dict[str, Any]]:
    """Pack the named probes into at most ``max_ports`` ILA probe ports (brief 48).

    A probe's ``group`` (optional) names its port; without one, a 1-bit probe goes to the ``flags`` port and a wider one to
    the ``data`` port. Ports come in order of first use; inside a port the probes follow the probes.yaml order, the first at
    bit 0. Returns ``[{"port": i, "group": g, "width": W, "slices": [{"name", "offset", "width", "index"}]}]`` where
    ``index`` is the probe's position in ``probes``. Raises ValueError when more than ``max_ports`` ports would be needed.
    """
    ports: list[dict[str, Any]] = []
    by_group: dict[str, dict[str, Any]] = {}
    for idx, pr in enumerate(probes):
        if clock_net and pr.get("clock") and str(pr["clock"]) != str(clock_net):
            raise ValueError(f"probe {pr['name']} is in clock domain {pr['clock']}, but the one ILA of the Basic licence tier "
                             f"runs on {clock_net}; probe a register in that domain (or the design's own synchronised copy), "
                             "never add a CDC path just for debug")
        w = int(pr["width"])
        g = str(pr.get("group") or ("flags" if w == 1 else "data"))
        if g not in by_group:
            by_group[g] = {"port": len(ports), "group": g, "width": 0, "slices": []}
            ports.append(by_group[g])
        port = by_group[g]
        port["slices"].append({"name": pr["name"], "offset": port["width"], "width": w, "index": idx})
        port["width"] += w
    if len(ports) > max_ports:
        raise ValueError(f"probes need {len(ports)} ILA ports ({', '.join(p['group'] for p in ports)}); the limit is {max_ports}")
    return ports


def probes_tcl(probes_yaml: Path) -> str:
    cfg = yaml.safe_load(probes_yaml.read_text())
    bad = check_probes(cfg) if isinstance(cfg, dict) else ["not a YAML mapping"]
    if bad:
        raise SystemExit(f"prepare: {probes_yaml.name} is malformed: " + "; ".join(bad))
    ila = cfg["ila"]
    # brief 350: `pins: ["bin_reg[*]/Q"]` (a one-item list, as the agent often writes it) means the same as the string; written as
    # Python text it became the pattern ['bin_reg[*]/Q'], which matched 0 pins. One probe is one pattern: a longer list is refused.
    for pr in cfg["probes"]:
        if isinstance(pr["pins"], list):
            if len(pr["pins"]) != 1 or not isinstance(pr["pins"][0], str):
                raise SystemExit(f"prepare: {probes_yaml.name}: probe {pr['name']}: 'pins' is one pin pattern (a string, or a list of one "
                                 f"string), not {pr['pins']!r}; split a probe over several registers into one probe per pattern")
            pr["pins"] = pr["pins"][0]
    lines = [f"# generated by flow/prepare.py from {probes_yaml.relative_to(ROOT)}",
             f"set ila_name {{{ila['name']}}}",
             f"set ila_clock_net {{{ila['clock_net']}}}",
             f"set ila_depth {int(ila['depth'])}",
             f"set ila_pipe {int(ila.get('input_pipe_stages', 0))}",
             "set ila_probes {}"]
    # one lappend per probe: a newline inside [list ...] would start a new Tcl command
    for pr in cfg["probes"]:
        lines.append(f"lappend ila_probes [list {{{pr['name']}}} {{{pr['pins']}}} {int(pr['width'])}]")
    # brief 48: the same probes packed into <= 5 ports for the ILA IP route (flow/debug.tcl insert_ila_ip): one entry per port,
    # {width {name pins width offset ?index?} ...}; the old one-port-per-probe list above is for the 2025.2 core route
    lines.append("set ila_ports {}")
    try:
        packed = pack_probes(cfg["probes"], clock_net=ila["clock_net"])
    except ValueError as e:
        raise SystemExit(f"prepare: {probes_yaml.name}: {e}")
    for port in packed:
        sl = " ".join(f"[list {{{cfg['probes'][x['index']]['name']}}} {{{cfg['probes'][x['index']]['pins']}}} {x['width']} {x['offset']}]"
                      for x in port["slices"])
        lines.append(f"lappend ila_ports [list {port['width']} {sl}]")
    return "\n".join(lines) + "\n"


def board_for(cfg: dict) -> str | None:
    """The board a design is built for: build.yaml's ``board``, else the one board whose part matches."""
    if cfg.get("board"):
        return str(cfg["board"])
    hits = [b.parent.name for b in sorted((ROOT / "boards").glob("*/board.yaml"))
            if (yaml.safe_load(b.read_text()) or {}).get("part") == cfg["part"]]
    if len(hits) > 1:                       # brief 95: several boards share a part; boards/catalogue.yaml names the default one
        cat = (ROOT / "boards" / "catalogue.yaml")
        boards = (yaml.safe_load(cat.read_text()) or {}).get("boards", {}) if cat.is_file() else {}
        hits = [h for h in hits if (boards.get(h) or {}).get("default_for_part")]
    return hits[0] if len(hits) == 1 else None


def power_env_tcl(board: str | None) -> str:
    """set_operating_conditions arguments from boards/<board>/board.yaml ``thermal`` (empty: Vivado's defaults).

    Vivado's defaults (250 LFM airflow, a medium heat sink, a 10x10 in 12-15 layer board) understate the
    junction temperature of a bare development board, and the power gate (flow/hw.py) refuses a report
    made with them."""
    if not board:
        return ""
    f = ROOT / "boards" / board / "board.yaml"
    th = (yaml.safe_load(f.read_text()) or {}).get("thermal") if f.is_file() else None
    if not th:
        return ""
    return (f"-airflow {int(th['airflow_lfm'])} -heatsink {th['heatsink']} -board {th['board']} "
            f"-board_layers {th['board_layers']} -ambient_temp {float(th['ambient_c'])}")


def known_xdcs(design: Path, cfg: dict, xdcs: list[Path], out: Path) -> tuple[Path | None, Path | None]:
    """Brief 230: ``<out>/known_pre.xdc`` (before the design's XDC: the clocks of BSCANE2 and USR_ACCESSE2, which Vivado cannot derive)
    and ``<out>/known_post.xdc`` (after it: placeholder delays and false paths of the board's slow ports and the spec's async ports).
    Both come from flow/known_constraints.py; ``FDA_KNOWN_XDC=0`` turns them off. A file with nothing to say is not written."""
    if os.environ.get("FDA_KNOWN_XDC", "1") == "0":
        return None, None
    try:
        from flow import known_constraints as KC
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import known_constraints as KC  # type: ignore[no-redef]
    ctx = KC.Ctx(design, ROOT, board=board_for(cfg), cfg=cfg)
    if not ctx.ports:
        return None, None
    xdc = [(x.name, x.read_text(errors="replace")) for x in xdcs]
    res: list[Path | None] = []
    plan = KC.clock_group_plan(ctx, xdc)                  # brief 242: what was written for the clock relations and what was refused, for the record
    if plan["written"] or plan["refused"] or plan["skipped"]:
        (out / "clock_groups.json").write_text(json.dumps(plan, indent=1) + "\n")
    else:
        (out / "clock_groups.json").unlink(missing_ok=True)
    for name, text in (("known_pre.xdc", KC.known_pre_xdc(ctx, xdc)), ("known_post.xdc", KC.known_post_xdc(ctx, xdc))):
        if text:
            (out / name).write_text(text)
            res.append(out / name)
        else:
            (out / name).unlink(missing_ok=True)
            res.append(None)
    return res[0], res[1]


def flow_false_ports(known_post: Path | None, xdcs: list[Path]) -> list[str]:
    """Brief 355: the ports flow/xpm_cdc.tcl may treat as already false-pathed by known_post.xdc (``known_constraints.flow_false_from``)."""
    if not known_post:
        return []
    try:
        from flow import known_constraints as KC
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import known_constraints as KC  # type: ignore[no-redef]
    return KC.flow_false_from(known_post.read_text(), [(x.name, x.read_text(errors="replace")) for x in xdcs])


def board_config_xdc(board: str | None, out: Path) -> Path | None:
    """Write ``<out>/board_config.xdc`` (CFGBVS, CONFIG_VOLTAGE) for a board with a confirmed configuration voltage; None otherwise."""
    try:
        from flow import constraint_gates as CG
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import constraint_gates as CG  # type: ignore[no-redef]
    lines = CG.xdc_lines(CG.board_config(board, ROOT))
    if not lines:
        return None
    f = out / "board_config.xdc"
    f.write_text(f"# generated by flow/prepare.py from boards/{board}/board.yaml config (brief 105A)\n" + "\n".join(lines) + "\n")
    return f


def netlist_tcl(netlists: list[dict[str, Any]], root: Path = ROOT) -> list[str]:
    """Tcl lines for ``build.tcl`` (set by prepare.py): ``set netlists {{edif <file>} {checkpoint <file> <cell>}}``. An EDIF is
    read before ``synth_design`` (RTL instantiating its module leaves a black box the netlist fills); a checkpoint fills a
    black-box cell after synthesis with ``read_checkpoint -cell`` (build.tcl)."""
    items = []
    for n in netlists:
        f = (root / n["file"]).resolve()
        if n.get("format", "edif") == "edif":
            items.append(f"{{edif {{{f}}}}}")
        elif n.get("format") == "checkpoint":
            if not re.match(r"^[A-Za-z_][\w/\[\]]*$", str(n.get("cell", ""))):
                raise SystemExit(f"netlists: checkpoint entry {n['file']} needs a plain 'cell' (the black-box instance path)")
            items.append(f"{{checkpoint {{{f}}} {{{n['cell']}}}}}")
        else:
            raise SystemExit(f"netlists: format of {n['file']} must be edif or checkpoint")
    return ["set netlists {" + " ".join(items) + "}"]




def security_tcl(cfg: dict, part: str, out: Path) -> list[str]:
    """Brief 196: the production_secure request (flow/security.py: ``FDA_SECURITY`` from the run's pin, else build.yaml ``security``) as lines of
    inputs.tcl, so the flow key and the build ID cover it, and ``<out>/security_request.json`` for the gates. No request, no lines: an ordinary
    build's inputs.tcl is unchanged."""
    try:
        from flow import security
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import security                 # type: ignore[no-redef]
    try:
        res = security.resolve(cfg)
    except security.SecurityError as e:
        raise SystemExit(f"prepare: {e}") from None
    if res["source"] == "none" or (res["source"] == "pin" and not res["request"]["production_secure"] and not res["policy_conflict"]):
        return []                       # no request, or the run's pin says off and nothing disagrees: the build is an ordinary one
    sw = res["switches"]
    props: list[tuple[str, str]] = []
    if res["request"]["production_secure"]:
        try:
            props = security.tcl_assignments(sw, security.family_of(part))
        except security.SecurityError as e:
            raise SystemExit(f"prepare: {e}") from None
    rec = {**res, "part": part, "properties": props}
    (out / "security_request.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
    flat = " ".join(f"{{{p}}} {{{v}}}" for p, v in props)
    return [f"set security_on {int(bool(res['request']['production_secure']))}",
            f"set security_props [list {flat}]",
            "set security_switches {" + " ".join(f"{k} {int(v)}" for k, v in sorted(sw.items())) + "}"]


STOP_AFTER = ("rtl", "synth", "place", "route", "bitstream")        # brief 325: "rtl" stops after the elaboration and its methodology report


def softcpu_inputs(cfg: dict, design: Path, out: Path) -> dict[str, Any] | None:
    """Brief 337B1: build.yaml ``soc:`` (the supplied processor system) and ``firmware:`` (its program). No keys, nothing: an
    ordinary build's inputs.tcl is unchanged. Otherwise writes <out>/soc/ (the black box the design instantiates, the C header
    and the interface sheet) and <out>/soc.json, which the synthesis (flow/softcpu/synth.py) and the compile
    (flow/softcpu/firmware.py) steps of flow/run_vivado.sh read. Nothing is compiled or synthesised here."""
    if "soc" not in cfg and "firmware" not in cfg:
        return None
    sys.path.insert(0, str(ROOT))
    from flow.softcpu import config as C
    try:
        from flow import version_pin
    except ImportError:                 # run as a script: flow/ itself is on sys.path
        import version_pin              # type: ignore[no-redef]
    try:
        p, fw = C.check(cfg, ROOT, cfg["part"])
    except C.ConfigError as e:
        raise SystemExit(f"prepare: {e}") from None
    vivado = os.environ.get("VIVADO") or str(version_pin.vivado_path())
    cache = Path(os.environ.get("FDA_SOC_CACHE") or design / "build" / "soc_cache").resolve()
    d = out / "soc"
    d.mkdir(parents=True, exist_ok=True)
    stub = d / f"{C.MODULE}.sv"
    stub.write_text(C.stub_sv(p))
    (d / "fda_soc.h").write_text(C.header_h(p))
    (d / "interface.md").write_text(C.sheet_md(p))
    dcp = cache / C.soc_key(p, cfg["part"], vivado) / "soc.dcp"
    fw_files = [*fw[0], *([fw[1]] if fw[1] else [])] if fw else []
    (out / "soc.json").write_text(json.dumps(
        {"params": p, "part": cfg["part"], "cache": str(cache), "dcp": str(dcp),
         "firmware": {"sources": [str(s) for s in fw[0]], "linker_script": str(fw[1]) if fw[1] else None} if fw else None},
        indent=1) + "\n")
    tcl = [f"set soc_dcp {{{dcp}}}"]
    if fw:
        tcl.append(f"set firmware_mem {{{out / 'fw' / 'fw.mem'}}}")
    comp = [C.HERE / n for n in C.COMPONENT_FILES] + ([C.HERE / "firmware.py"] if fw else [])
    return {"stub": stub, "params": p, "files": comp + fw_files, "tcl": tcl, "firmware": bool(fw)}


def timing_margin(cfg: dict, xdcs: list[Path]) -> float:
    """Brief 20 part B: build.yaml ``timing_margin_ns``, an implementation-only setup margin (UG949 v2025.2 ch. 6
    "Overconstraining the Design", which warns against more than 0.5 ns): flow/build.tcl adds it to every design clock's setup uncertainty for opt, place and
    phys_opt and takes it off before routing, so sign-off timing is without it. Refused beside an XDC
    ``set_clock_uncertainty -setup``, which the removal would overwrite."""
    m = float(cfg.get("timing_margin_ns") or 0.0)
    if m < 0 or m > 0.5:
        raise SystemExit(f"prepare.py: timing_margin_ns must be between 0 and 0.5 ns (UG949 ch. 6), not {m}")
    if m:
        for x in xdcs:
            for line in x.read_text(errors="replace").splitlines():
                code = line.split("#", 1)[0]
                if "set_clock_uncertainty" in code and "-hold" not in code:
                    raise SystemExit(f"prepare.py: timing_margin_ns and a set_clock_uncertainty setup line in {x.name} "
                                     f"cannot be used together (the flow removes its margin by setting 0)")
    return m


#: brief 299: the ``place_design -directive`` names Vivado 2026.1 accepted for xc7a100tcsg324-1 when measured (results/299_regpair_more_placements/README.md).
#: ``AggressiveExplore`` is in the tool's help but was refused for this part ("not a recognized directive"); the SSI_* directives are accepted but
#: only act on stacked-silicon parts. A name outside this list is refused here, before Vivado starts; another family may accept others, which a
#: maintainer adds here after measuring them there.
PLACE_DIRECTIVES = ("Default", "Explore", "RuntimeOptimized", "Quick", "ExtraNetDelay_high", "ExtraNetDelay_medium", "ExtraNetDelay_low",
                    "ExtraPostPlacementOpt", "ExtraTimingOpt", "EarlyBlockPlacement", "AltSpreadLogic_high", "AltSpreadLogic_medium",
                    "AltSpreadLogic_low", "WLDrivenBlockPlacement")


def place_directive(cfg: dict) -> str:
    """Brief 299: build.yaml ``place_directive``, the ``-directive`` of ``place_design`` (UG904 "Implementation", ``help place_design``).

    Absent (or empty) gives the flow's plain ``place_design``, exactly as before this key existed, and no ``set place_directive`` line in
    ``inputs.tcl``. A name in PLACE_DIRECTIVES gives ``place_design -directive <name>`` (``Default`` included: it is written, so the build
    records that it was asked for, and Vivado's own default is the result). The directive changes the placement the tool searches for, so
    it is part of the build's identity (``inputs.tcl`` is hashed by the build cache and the build ID). It is a setting for experiments and
    closure work, not a seed: Vivado 2026.1 has no placer seed (no ``place_design`` option and no parameter in ``list_param``)."""
    v = cfg.get("place_directive")
    if v is None or v == "":
        return ""
    if not isinstance(v, str) or v not in PLACE_DIRECTIVES:
        raise SystemExit(f"prepare.py: place_directive must be one of {', '.join(PLACE_DIRECTIVES)}, not {v!r}")
    return v


def stop_after() -> str:
    """The stage a stage-limited build stops after (``FDA_STOP_AFTER`` in the environment; default: run to the
    bitstream). The agent core's ``build`` tool sets it (brief 05a)."""
    v = os.environ.get("FDA_STOP_AFTER", "bitstream") or "bitstream"
    if v not in STOP_AFTER:
        raise SystemExit(f"prepare.py: FDA_STOP_AFTER must be one of {', '.join(STOP_AFTER)}, not {v!r}")
    return v


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("design", type=Path)
    ap.add_argument("--variant", choices=["base", "ila"], default="base")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    design = (ROOT / a.design).resolve() if not a.design.is_absolute() else a.design
    cfg = yaml.safe_load((design / "build.yaml").read_text())
    srcs = expand(cfg["sources"])
    noshell = srcorder.no_shell(design)                 # 07a2-prep: a UART-subject design is built without the test shell
    if noshell:
        srcs = srcorder.drop_shell(srcs)
    srcs = srcorder.order_sv(srcs)                      # 07a2-prep: packages and interfaces first, not name order
    srcs = vhdl.order_sources(srcs)                     # brief 55: VHDL after the SystemVerilog, packages first
    data = srcorder.data_files(design)                  # 07a2-prep: the task's data files, for $readmemh
    xdcs = expand(cfg["constraints"])
    # brief 219 fix 5: a LOC the part has no site for fails here, at the constraints stage, with the board's valid choice, not in Vivado
    xr = xdc_sites.check("\n".join(x.read_text(errors="replace") for x in xdcs), cfg["part"], board_for(cfg))
    if xr["problems"]:
        raise SystemExit("prepare: " + xdc_sites.message(xr["problems"]))
    # brief 59A: Tcl that creates AMD IP in the in-memory project (create_ip, global synthesis), sourced by build.tcl
    # after the sources are read; hashed with them, so a change to the IP configuration is a new build stamp
    # only Tcl listed with its SHA-256 in flow/ip_tcl_allow.yaml (maintainer-owned) may be sourced: no agent-written Tcl
    try:
        ip_tcls = ip_tcl_allow.check(cfg.get("ip_tcl", []) or [], ROOT)      # hashed into the stamp as before
    except ip_tcl_allow.IpTclRefused as e:
        raise SystemExit(f"prepare: {e}") from None
    # brief 102: netlists made outside the project (managed project components): EDIF read before synthesis, a checkpoint filling a
    # black-box cell after it; each file is hashed into the stamp, so a changed netlist is a new build
    netlists = cfg.get("netlists", []) or []
    if (design / "project.yaml").is_file():              # a managed project: the build must cover every component, whoever wrote build.yaml
        sys.path.insert(0, str(ROOT))
        from agent.core import managed
        proj = managed.load(design)
        problems = managed.build_coverage_problems(proj, cfg) if proj else []
        if problems:
            raise SystemExit("prepare: build.yaml does not build the whole managed project: " + ", ".join(problems))
    nl_files = [(ROOT / n["file"]).resolve() for n in netlists]
    for n, f in zip(netlists, nl_files):
        if not f.is_file():
            raise SystemExit(f"prepare: netlists entry {n['file']} does not exist")
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    soc = softcpu_inputs(cfg, design, out)              # brief 337B1: None for every design without soc:/firmware:
    soc_files = soc["files"] if soc else []
    stamp = sources_sha256(srcs + xdcs + data + ip_tcls + nl_files + soc_files)
    if soc:                                             # the component's parameters are sources too
        stamp = hashlib.sha256((stamp + json.dumps(soc["params"], sort_keys=True)).encode()).hexdigest()
        srcs = [soc["stub"], *srcs]
    # the build sources verified copies in the build directory, not the files in the tree (flow/ip_tcl_allow.materialise)
    try:
        ip_copies = ip_tcl_allow.materialise(cfg.get("ip_tcl", []) or [], out, ROOT)
    except ip_tcl_allow.IpTclRefused as e:
        raise SystemExit(f"prepare: {e}") from None
    for f in data:       # Vivado runs in the build directory: $readmemh("x.hex") and $readmemh("data/x.hex") both open the copy
        for dst in (out / "data" / f.relative_to(design / "data"), out / f.relative_to(design / "data")):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dst)
    generics = dict(cfg.get("generics", {}))
    if not noshell:
        generics["BUILD_STAMP"] = f"32'h{stamp[:8]}"
    ila = a.variant == "ila"
    # brief 105A: a board whose configuration voltage is confirmed in its board file gets CFGBVS and CONFIG_VOLTAGE from the file (read
    # last, so the board file wins over a design XDC); an unconfirmed board gets nothing (the DRC rows stay advisory)
    cfg_xdc = board_config_xdc(board_for(cfg), out)
    known_pre, known_post = known_xdcs(design, cfg, xdcs, out)
    tcl = [f"# generated by flow/prepare.py for {design.relative_to(ROOT)} ({a.variant})",
           f"set top {{{cfg['top']}}}",
           f"set part {{{cfg['part']}}}",
           f"set sources {tcl_list([str(s) for s in srcs])}",
           f"set constraints {tcl_list(([str(known_pre)] if known_pre else []) + [str(x) for x in xdcs] + ([str(known_post)] if known_post else []) + ([str(cfg_xdc)] if cfg_xdc else []))}",
           f"set ip_tcls {tcl_list([str(t) for t in ip_copies])}",
           *netlist_tcl(netlists, ROOT),
           f"set generics {tcl_list([f'{k}={v}' for k, v in generics.items()])}",
           f"set out {{{out}}}",
           f"set ila {int(ila)}",
           f"set power_env {{{power_env_tcl(board_for(cfg))}}}",
           f"set stop_after {{{stop_after()}}}",
           f"set timing_margin_ns {timing_margin(cfg, xdcs):g}"]
    fports = flow_false_ports(known_post, xdcs)
    if fports:                        # brief 355: only when there are any, so other builds keep the inputs.tcl they had
        tcl.append(f"set flow_false_from {tcl_list(fports)}")
    if place_directive(cfg):          # brief 299: only when asked for, so a build without the key has the inputs.tcl it always had
        tcl.append(f"set place_directive {{{place_directive(cfg)}}}")
    if soc:
        tcl += soc["tcl"]
    sec = security_tcl(cfg, cfg["part"], out)
    tcl += sec
    if ila:
        (out / "probes.tcl").write_text(probes_tcl(ROOT / cfg["probes"]))
        tcl.append(f"set probes_tcl {{{out / 'probes.tcl'}}}")
    (out / "inputs.tcl").write_text("\n".join(tcl) + "\n")
    json.dump({"design": str(design.relative_to(ROOT)), "variant": a.variant, "top": cfg["top"],
               "part": cfg["part"], "sources_sha256": stamp, "build_stamp": stamp[:8],
               "files": [str(f.relative_to(ROOT)) for f in (srcs[1:] if soc else srcs) + xdcs + data + ip_tcls + nl_files + soc_files],
               **({"soc": soc["params"], "firmware": soc["firmware"]} if soc else {}),
               "board": board_for(cfg), "timing_margin_ns": timing_margin(cfg, xdcs),
               "place_directive": place_directive(cfg) or None,
               "known_xdc": [f.name for f in (known_pre, known_post) if f]}, sys.stdout)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
