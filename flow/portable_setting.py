"""The portable target setting (brief 268): ``rtl.target: fpga | portable`` and ``rtl.reset_style: sync | async_assert_sync_release``.

``fpga`` (the default) is today's behaviour: the designer writes for an FPGA and follows AMD's guidance. ``portable`` asks for synthesisable RTL
an integrator can take into another system: no vendor primitive, macro, synthesis attribute or vendor package; no initial values (``rtl.initial_values``
is ``deny`` unless the design records a reason for another value); every state register has a reset; memories and clock-domain synchronisers
behind one named wrapper module each (``<name>_mem``, ``<name>_sync``); no clock gate, no tri-state, no ``initial`` outside ``ifndef SYNTHESIS``.

Where the value comes from (first one set wins): the run's ``--set rtl.target=...``, ``rtl_settings.yaml`` (the harness writes it from ``--target`` or the
interview's answer, so a role cannot change the user's choice), ``spec.yaml`` (``rtl: {target: ...}``), the design's ``architecture.yaml`` (``rtl: {target: ...}``),
the flow default in ``flow/gates.yaml``, then ``fpga``.

A setting the portable target implies (initial values, reset style) may be overridden with a recorded reason: ``rtl.overrides`` in
``architecture.yaml`` or ``spec.yaml`` maps the setting name to a sentence, for example ``overrides: {initial_values: "the target library has no reset on the ROM"}``.
An override with no reason is a finding (``PORT-OVERRIDE``), so the choice is always written down.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("fpga", "portable")
RESET_STYLES = ("sync", "async_assert_sync_release")
DEFAULT_TARGET = "fpga"
DEFAULT_RESET_STYLE = "sync"
SETTING_TARGET = "rtl.target"
SETTING_RESET_STYLE = "rtl.reset_style"
#: what the interview and the Navigator show beside the switch
NOTE = {"fpga": "FPGA: written for an FPGA and AMD's design guidance; vendor primitives, initial values and XPM macros are allowed.",
        "portable": "Portable RTL for any system: no vendor primitives, macros or attributes; no initial values; resets on every state register; "
                    "memories and synchronisers behind swappable wrapper modules. Checked by open tools (Yosys) and simulation, not ASIC sign-off."}


def _yaml(path: Path) -> dict[str, Any]:
    try:
        d = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError):
        return {}
    return d if isinstance(d, dict) else {}


def _rtl(d: dict[str, Any]) -> dict[str, Any]:
    r = d.get("rtl")
    return r if isinstance(r, dict) else {}


SETTINGS_FILE = "rtl_settings.yaml"


def write_settings(design: Path, values: dict[str, str], source: dict[str, str] | None = None, cli: bool = False) -> Path:
    """The harness-owned settings file: ``rtl: {target, reset_style, source}``. Read first by :func:`resolve` (after ``--set``), because it holds the user's
    choice (command line or interview answer); a role never writes it."""
    path = Path(design) / SETTINGS_FILE
    cur = _rtl(_yaml(path)) if path.is_file() else {}
    cur.update({k: v for k, v in values.items() if v})
    src = dict(cur.get("source") or {}) if isinstance(cur.get("source"), dict) else {}
    for k in values:
        src[k] = "command line" if (cli and k == "target") else (source or {}).get(k, src.get(k, "interview"))
    cur["source"] = src
    path.write_text("# rtl.target and rtl.reset_style as the user chose them (command line or the interview); written by the harness (brief 268), read by flow/portable_setting.py\n"
                    + yaml.safe_dump({"rtl": cur}, sort_keys=True))
    return path


def resolve(design: Path | None, settings: dict[str, str] | None = None, root: Path = ROOT) -> dict[str, Any]:
    """``{target, target_source, reset_style, reset_style_source, overrides, errors}`` for a design folder (``design`` may be None: the default)."""
    settings = settings or {}
    design = Path(design) if design else None
    arch = _yaml(design / "architecture.yaml") if design else {}
    spec = _yaml(design / "spec.yaml") if design else {}
    chosen = _yaml(design / SETTINGS_FILE) if design else {}
    gates = _yaml(root / "flow" / "gates.yaml")
    out: dict[str, Any] = {"errors": []}
    for key, setting, modes, default in (("target", SETTING_TARGET, TARGETS, DEFAULT_TARGET),
                                          ("reset_style", SETTING_RESET_STYLE, RESET_STYLES, DEFAULT_RESET_STYLE)):
        cands = [("--set", settings.get(setting)), (SETTINGS_FILE, _rtl(chosen).get(key)), ("spec.yaml", _rtl(spec).get(key)),
                 ("architecture.yaml", _rtl(arch).get(key)), ("flow/gates.yaml", _rtl(gates).get(key))]
        val, src = default, "default"
        for s, v in cands:
            if v is not None and str(v) != "":
                val, src = str(v), s
                break
        if val not in modes:
            out["errors"].append(f"{setting} is {val!r} (from {src}); it must be one of {', '.join(modes)}")
            val = default
        out[key], out[f"{key}_source"] = val, src
    ov: dict[str, str] = {}
    for d in (spec, arch, chosen):            # later wins
        o = _rtl(d).get("overrides")
        if isinstance(o, dict):
            ov.update({str(k): str(v or "") for k, v in o.items()})
    out["overrides"] = ov
    return out


def is_portable(design: Path | None, settings: dict[str, str] | None = None, root: Path = ROOT) -> bool:
    return resolve(design, settings, root)["target"] == "portable"
