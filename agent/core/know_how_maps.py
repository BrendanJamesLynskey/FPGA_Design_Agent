"""Two small deterministic maps from facts the flow already has to the know-how skills (brief 318). Not wired into the flow.

- **M1, feature map** (``maps/m1_features.yaml`` in the knowledge bank): a design feature found in a spec (asynchronous FIFO, clock mux, GTH lane, AXI4-Lite,
  DMA, ...) to skills. A feature names the ``SECTIONS.yaml`` ids it belongs to and the terms a skill's name or description uses for it; a skill is on the
  edge when it is filed under one of the sections (or lists one in ``also``) or its name or description holds a term. Every edge carries its reasons.
- **M2, failure map** (``maps/m2_failure_codes.yaml``): a gate code (``EXC-IGNORED``, ``TIMING-24``, ``RPT-LL-02``, ...) or gate name
  (``exceptions_clean``) to the skills whose text names it, and the stage that owns the failure. The codes come from this repository's own documentation and
  flow code; the gate-to-codes table is ``docs/debug_playbook.md``'s; a skill is on an edge when its text names the code (``TIMING-6/7/8`` counts each).

Both are derived by ``python -m agent.core.know_how_maps build`` from the bank's skill text and front matter and this repository's documentation, never
from a run record or a labelled failure (the leakage rule of brief 318). They are derived data outside every hashed unit, like ``indexes/``. A map is a
lookup read by code: it returns ordered skill names for a text, and says nothing about a text it has no key for.

``validate`` fails on an unknown skill, an unknown code or gate, an unknown section, a missing source, and a code the repository's documentation and flow
code never mention.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Iterable

import yaml

M1_FILE = "maps/m1_features.yaml"
M2_FILE = "maps/m2_failure_codes.yaml"
SCHEMA_M1 = "fda/know_how_map/m1/v1"
SCHEMA_M2 = "fda/know_how_map/m2/v1"

#: the code families the flow and Vivado use; the vocabulary is what the repository's own docs and flow code mention of these
_PREFIX = (r"RPT-[A-Z]+|STD-[A-Z]+|HDL-[A-Z]+|FDA-CON|CONST-[A-Z]+|TIMING|CDC|NSTD|UCIO|REQP|LUTAR|DPIP|AVAL|SYNTH|XDC|CLKMUX|DSPREG|DSPRAM|"
           r"PORT|INFER|ASSIGN|RESET|CLOCK")
CODE_RE = re.compile(rf"(?<![A-Za-z0-9-])((?:{_PREFIX})-\d+|EXC-[A-Z]+(?:-[A-Z]+)*|CLKMUX-[A-Z]+(?:-[A-Z]+)*|REQ-STYLE)(?![A-Za-z0-9-])")
_RANGE_RE = re.compile(rf"(?<![A-Za-z0-9-])((?:{_PREFIX})-)(\d+(?:/\d+)+)(?![A-Za-z0-9-])")
GATE_RE = re.compile(r"(?<![a-z0-9])post_(?:synth|place|route)_([a-z][a-z0-9_]+[a-z0-9])")
_FAMILY_RE = re.compile(rf"^((?:{_PREFIX})-)n$")

#: who owns a failure of this family: the cause :func:`agent.graph.stages.route_failure` takes. Sources: the "Loops back to" column of
#: docs/methodology.md (stage 3: constraints; stage 4 and 8: constraint-shaped rules go to 3, structure rules to 2) and docs/design_standards.md.
OWNER = {
    "EXC-": ("constraints", "docs/methodology.md stage 3 and docs/debug_playbook.md: the exception gates are the XDC's"),
    "TIMING-": ("constraints", "docs/methodology.md stage 3 row: methodology TIMING/XDC clean"),
    "CLKMUX-": ("constraints", "docs/methodology.md stage 3; docs/design_standards.md STD-CLK rules"),
    "FDA-CON-": ("constraints", "docs/methodology.md stage 3 row"),
    "CONST-": ("rtl", "docs/methodology.md stage 2: constants the RTL binds against the spec"),
    "STD-": ("rtl", "docs/design_standards.md: the standards run on the RTL at stage 2 (constraint-shaped after synthesis, stage 4)"),
    "HDL-": ("rtl", "docs/hdl_coding_standard.md"),
    "RPT-": ("rtl", "docs/methodology.md stage 6 and agent/graph/stages.py report_gate_cause: the RTL's unless the XDC fixes it"),
    "NSTD-": ("constraints", "docs/methodology.md stage 8 row: constraint-shaped DRC rules go to 3"),
    "UCIO-": ("constraints", "docs/methodology.md stage 8 row: constraint-shaped DRC rules go to 3"),
    "CDC-": ("constraints", "docs/methodology.md stage 8 row: CDC rules go to 3, structure rules to 2"),
    "REQ-STYLE": ("spec", "docs/methodology.md stage 0: requirements are written at clarify"),
}
OWNERS = {"spec", "arch", "rtl", "constraints", "impl", "timing", "bringup"}

#: M1 features: id, a detector over the spec text (case-insensitive), SECTIONS.yaml ids, terms a skill's name or description uses, the family-matrix area
#: (``family_matrix/areas/<area>.yaml``) that names the same topic, if any. Chosen from the brief's feature list and the SECTIONS vocabulary; a detector fragment
#: that could only have come from the wording of a labelled spec was taken out (the count is in results/318_know_how_maps/README.md).
FEATURES: list[dict] = [
    {"id": "async_fifo", "detect": r"async(?:hronous)?\s+fifo|fifo[^.\n]{0,80}(?:unrelated|two|different)\s+clocks|(?:unrelated|two|different)\s+clocks[^.\n]{0,80}fifo|clock-crossing fifo",
     "sections": ["fifo", "cdc"], "terms": ["async fifo", "asynchronous fifo", "gray"], "area": "cdc"},
    {"id": "clock_domain_crossing", "detect": r"clock[- ]domain|unrelated clocks?|asynchronous (?:clocks?|inputs?)|cross(?:es|ing)? between (?:two )?clocks?|different clocks?|\btwo clocks\b",
     "sections": ["cdc"], "terms": ["clock-domain crossing", "synchroniser", "synchronizer", "metastab"], "area": "cdc"},
    {"id": "clock_mux", "detect": r"clock (?:multiplex|mux)|bufgctrl|bufgmux|switch(?:es|ing)? a clock|glitch-?free clock",
     "sections": ["clocking", "timing-methodology"], "terms": ["clock mux", "bufgctrl", "bufgmux", "switch clocks"], "area": "clocking"},
    {"id": "generated_clock", "detect": r"\bmmcm\b|\bpll\b|clk_wiz|clocking wizard|(?:generate|derive) a clock|divided clock|clock divid|generated clock",
     "sections": ["clocking", "clocking-ip"], "terms": ["mmcm", "pll", "generated clock", "clock divider", "divided clock"], "area": "clocking"},
    {"id": "gt_transceiver", "detect": r"\bgth\b|\bgty\b|transceiver|mgtrefclk|gt reference|sfp\+|serdes",
     "sections": ["high-speed-serial"], "terms": ["gth", "transceiver", "mgtrefclk"], "area": "io"},
    {"id": "axi4_lite_registers", "detect": r"axi4?-lite|register map",
     "sections": ["buses-axi", "amba"], "terms": ["axi4-lite", "register map", "csr"], "area": "amba"},
    {"id": "axi4_stream", "detect": r"axi4?-stream|\btvalid\b|\btkeep\b|\btlast\b",
     "sections": ["amba", "pipelining-handshakes"], "terms": ["axi4-stream", "tvalid", "valid/ready"], "area": "amba"},
    {"id": "dma", "detect": r"\bdma\b|scatter[- ]gather|descriptor ring|bus master",
     "sections": ["caches-and-dma", "hw-sw-codesign"], "terms": ["dma", "scatter-gather"], "area": "amba"},
    {"id": "fir_dsp_datapath", "detect": r"\bfir\b|dsp slices?|dsp48|multiply[- ]accumulate|\bmac\b|fixed[- ]point|saturat",
     "sections": ["dsp", "arithmetic"], "terms": ["fir", "dsp48", "mac", "fixed-point", "saturation"], "area": "dsp"},
    {"id": "block_ram_rom", "detect": r"block ram|\bbram\b|\brom\b|\bram\b|\$readmemh",
     "sections": ["on-chip-memory", "synthesis-attributes"], "terms": ["block ram", "bram", "rom", "readmemh", "ram inference"], "area": "memory"},
    {"id": "crc_prbs_lfsr", "detect": r"\bcrc\b|\bprbs\b|\blfsr\b|scrambl",
     "sections": ["crc-and-line-codes"], "terms": ["crc", "prbs", "lfsr"], "area": None},
    {"id": "serial_buses", "detect": r"\buart\b|\bspi\b|\bi2c\b|\bqspi\b",
     "sections": ["serial-buses"], "terms": ["uart", "spi", "i2c"], "area": None},
    {"id": "ethernet_packets", "detect": r"ethernet|\bmac\b address|\brmii\b|\budp\b|\bipv4\b|packet",
     "sections": ["ethernet", "packet-processing"], "terms": ["ethernet", "rmii", "packet"], "area": "io"},
    {"id": "counters_timers", "detect": r"\bcounter\b|\btimer\b|prescal|\bpwm\b|debounce|blink",
     "sections": ["counters-and-timers"], "terms": ["counter", "timer", "prescaler", "pwm"], "area": None},
    {"id": "reset_design", "detect": r"\breset\b|synchronous reset|asynchronous reset|reset synchron",
     "sections": ["reset"], "terms": ["reset"], "area": None},
    {"id": "power_goal", "detect": r"power budget|milliwatt|\bmw\b|idle power|energy per|low[- ]power",
     "sections": ["low-power", "power-analysis"], "terms": ["power", "energy"], "area": "power"},
    {"id": "state_machine", "detect": r"state machine|\bfsm\b",
     "sections": ["fsm"], "terms": ["fsm", "state machine"], "area": "fsm"},
    {"id": "debug_instrument", "detect": r"\bila\b|\bvio\b|debug core|logic analy[sz]er|measurement instrument",
     "sections": ["debug-ila-vio", "hardware-in-the-loop"], "terms": ["ila", "vio", "debug core"], "area": "hil"},
    {"id": "fifo_single_clock", "detect": r"\bfifo\b|\bqueue\b",
     "sections": ["fifo"], "terms": ["fifo"], "area": "memory"},
]


# --- the vocabulary -------------------------------------------------------------------------------------------------------------------------------

def expand_codes(text: str) -> list[str]:
    """Every code named in ``text``, ranges like ``TIMING-6/7/8`` expanded one by one, in order of first appearance."""
    out: list[str] = []
    for m in _RANGE_RE.finditer(text):
        out += [m.group(1) + n for n in m.group(2).split("/")]
    out += CODE_RE.findall(text)
    return list(dict.fromkeys(out))


def _texts(repo: Path, patterns: Iterable[str]) -> Iterable[tuple[Path, str]]:
    for pat in patterns:
        for p in sorted(Path(repo).glob(pat)):
            if p.is_file():
                try:
                    yield p, p.read_text(errors="replace")
                except OSError:
                    continue


def code_vocabulary(repo: Path) -> dict[str, str]:
    """Code -> the first file of this repository (docs, then flow code) that names it."""
    vocab: dict[str, str] = {}
    for p, t in _texts(repo, ["docs/*.md", "flow/*.py", "flow/*.yaml", "flow/checks/*.py"]):
        for c in expand_codes(t):
            vocab.setdefault(c, str(p.relative_to(repo)))
    return vocab


def gate_vocabulary(repo: Path) -> dict[str, str]:
    """Gate base name (``exceptions_clean``) -> the first file that names it as ``post_<stage>_<name>`` or in the playbook's gate table."""
    out: dict[str, str] = {}
    for p, t in _texts(repo, ["docs/*.md", "flow/*.py"]):
        for m in GATE_RE.finditer(t):
            if "_" in m.group(1):                          # a single word (hold, setup, report) is a stage or a section, not a gate identifier
                out.setdefault(m.group(1), str(p.relative_to(repo)))
    for name in playbook_gates(repo):
        out.setdefault(name, "docs/debug_playbook.md")
    return out


def playbook_gates(repo: Path) -> dict[str, list[str]]:
    """The gate table of ``docs/debug_playbook.md`` (| gate(s) | report | IDs |): gate base name -> the ID tokens its row lists."""
    p = Path(repo) / "docs/debug_playbook.md"
    out: dict[str, list[str]] = {}
    if not p.is_file():
        return out
    for ln in p.read_text().splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) != 3 or not ln.lstrip().startswith("|") or "`" not in cells[0]:
            continue
        toks = re.findall(r"`([a-z0-9_]+)`", cells[0])
        ids = [t.strip().strip("`") for t in re.split(r",|;", cells[2]) if t.strip()]
        for g in toks:
            out.setdefault(re.sub(r"^post_(?:synth|place|route)_", "", g), ids)
    return out


# --- building -------------------------------------------------------------------------------------------------------------------------------------

def _word(token: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(token) + r"(?![A-Za-z0-9_-])", re.I if token.islower() else 0)


def _owner(code: str) -> tuple[str | None, str | None]:
    for pre, (o, src) in OWNER.items():
        if code.startswith(pre):
            return o, src
    return None, None


def build_m2(entries, repo: Path) -> dict:
    """``entries``: skill_index.Entry-like objects (name, path, text). Returns the M2 document."""
    vocab = code_vocabulary(repo)
    texts = {e.name: (e.path, e.text) for e in entries}
    mentions: dict[str, dict[str, int]] = {}
    for name, (path, t) in texts.items():
        counts: dict[str, int] = {}
        for c in expand_codes(t):
            n = len(_word(c).findall(t)) + sum(1 for m in _RANGE_RE.finditer(t) if c.startswith(m.group(1)) and c[len(m.group(1)):] in m.group(2).split("/"))
            counts[c] = max(n, 1)
        for c, n in counts.items():
            mentions.setdefault(c, {})[name] = n
    codes: dict[str, Any] = {}
    for c in sorted(vocab):
        sk = mentions.get(c)
        if not sk:
            continue
        owner, osrc = _owner(c)
        row = {"doc_source": vocab[c],
               "skills": [{"name": n, "mentions": k, "source": texts[n][0]} for n, k in sorted(sk.items(), key=lambda x: (-x[1], x[0]))]}
        if owner:
            row["owner"], row["owner_source"] = owner, osrc
        codes[c] = row
    table = playbook_gates(repo)
    gates: dict[str, Any] = {}
    for g, src in sorted(gate_vocabulary(repo).items()):
        ids = table.get(g, [])
        keys: list[str] = []
        terms: list[str] = []
        for i in ids:
            fam = _FAMILY_RE.match(i)
            if fam:
                keys += [c for c in codes if c.startswith(fam.group(1))]
            elif i.endswith("*"):
                keys += [c for c in codes if c.startswith(i[:-1])]
            else:
                found = expand_codes(i)
                keys += found if found else []
                if not found and re.fullmatch(r"[a-z][a-z0-9_]+", i):
                    terms.append(i)
        keys = [k for k in dict.fromkeys(keys) if k in codes]
        score: dict[str, int] = {}
        why: dict[str, list[str]] = {}
        for k in keys:
            for s in codes[k]["skills"]:
                score[s["name"]] = score.get(s["name"], 0) + 1
                why.setdefault(s["name"], []).append(k)
        for tk in terms + ([g] if "_" in g else []):
            w = _word(tk)
            for name, (path, t) in texts.items():
                if w.search(t):
                    score[name] = score.get(name, 0) + 1
                    why.setdefault(name, []).append("term:" + tk)
        row = {"doc_source": src, "codes": keys, "terms": terms,
               "skills": [{"name": n, "evidence": k, "via": why[n][:6], "source": texts[n][0]} for n, k in sorted(score.items(), key=lambda x: (-x[1], x[0]))]}
        owner = None
        for k in keys:
            owner = owner or _owner(k)[0]
        if owner:
            row["owner"] = owner
        if row["skills"]:
            gates[g] = row
    return {"schema": SCHEMA_M2, "derived_by": "python -m agent.core.know_how_maps build", "codes": codes, "gates": gates}


def build_m1(entries, sections: dict, repo_bank: Path | None = None) -> dict:
    feats: dict[str, Any] = {}
    for f in FEATURES:
        sec = set(f["sections"])
        terms = [t.lower() for t in f["terms"]]
        rows = []
        for e in entries:
            reasons = []
            if e.section in sec:
                reasons.append(f"section:{e.section}")
            for a in e.also:
                if a in sec:
                    reasons.append(f"also:{a}")
            hay = (e.name.replace("-", " ") + " " + str(e.description)).lower()
            reasons += [f"term:{t}" for t in terms if t in hay]
            if reasons:
                rows.append({"name": e.name, "evidence": len(reasons), "via": reasons, "source": e.path})
        rows.sort(key=lambda r: (-r["evidence"], r["name"]))
        src = "SECTIONS.yaml:" + ",".join(f["sections"]) + (f"; family_matrix/areas/{f['area']}.yaml" if f.get("area") else "")
        feats[f["id"]] = {"detect": f["detect"], "sections": f["sections"], "terms": f["terms"], "source": src, "skills": rows}
    return {"schema": SCHEMA_M1, "derived_by": "python -m agent.core.know_how_maps build", "features": feats}


def build(bank_root: Path, repo: Path) -> dict:
    from agent.core.skill_index import all_entries
    bank_root = Path(bank_root)
    entries = all_entries(bank_root)
    sections = yaml.safe_load((bank_root / "SECTIONS.yaml").read_text())["sections"]
    m1, m2 = build_m1(entries, sections), build_m2(entries, Path(repo))
    out = bank_root / "maps"
    out.mkdir(exist_ok=True)
    (bank_root / M1_FILE).write_text("# Derived by `python -m agent.core.know_how_maps build` (FPGA_Design_Agent, brief 318). Do not edit by hand.\n" + yaml.safe_dump(m1, sort_keys=False, width=160))
    (bank_root / M2_FILE).write_text("# Derived by `python -m agent.core.know_how_maps build` (FPGA_Design_Agent, brief 318). Do not edit by hand.\n" + yaml.safe_dump(m2, sort_keys=False, width=160))
    return {"skills": len(entries), "m1_features": len(m1["features"]), "m2_codes": len(m2["codes"]), "m2_gates": len(m2["gates"])}


# --- loading, validating, looking up --------------------------------------------------------------------------------------------------------------

def load(bank_root: Path) -> tuple[dict, dict]:
    b = Path(bank_root)
    return yaml.safe_load((b / M1_FILE).read_text()), yaml.safe_load((b / M2_FILE).read_text())


def validate(m1: dict, m2: dict, skill_names: set[str], section_ids: set[str], vocab: dict[str, str], gates: dict[str, str],
             skill_paths: set[str] | None = None) -> list[str]:
    """Problems with the two maps: an unknown skill, code, gate or section, a missing source, a bad owner, a regex that does not compile."""
    errs: list[str] = []
    if m1.get("schema") != SCHEMA_M1:
        errs.append(f"m1 schema {m1.get('schema')!r}")
    if m2.get("schema") != SCHEMA_M2:
        errs.append(f"m2 schema {m2.get('schema')!r}")
    for fid, f in (m1.get("features") or {}).items():
        try:
            re.compile(f["detect"])
        except re.error as e:
            errs.append(f"m1 {fid}: detector does not compile: {e}")
        if not f.get("source"):
            errs.append(f"m1 {fid}: no source")
        for s in f.get("sections", []):
            if s not in section_ids:
                errs.append(f"m1 {fid}: unknown section {s!r}")
        for r in f.get("skills", []):
            if r["name"] not in skill_names:
                errs.append(f"m1 {fid}: unknown skill {r['name']!r}")
            if not r.get("source") or not r.get("via"):
                errs.append(f"m1 {fid}/{r['name']}: no source or reason")
            elif skill_paths is not None and r["source"] not in skill_paths:
                errs.append(f"m1 {fid}/{r['name']}: source {r['source']!r} is not a skill path")
    for c, row in (m2.get("codes") or {}).items():
        if c not in vocab:
            errs.append(f"m2 code {c!r} is not named by the repository's documentation or flow code")
        if not row.get("doc_source"):
            errs.append(f"m2 {c}: no doc_source")
        if row.get("owner") and row["owner"] not in OWNERS:
            errs.append(f"m2 {c}: unknown owner {row['owner']!r}")
        if row.get("owner") and not row.get("owner_source"):
            errs.append(f"m2 {c}: owner without source")
        for r in row.get("skills", []):
            if r["name"] not in skill_names:
                errs.append(f"m2 {c}: unknown skill {r['name']!r}")
            if not r.get("source"):
                errs.append(f"m2 {c}/{r['name']}: no source")
    for g, row in (m2.get("gates") or {}).items():
        if g not in gates:
            errs.append(f"m2 gate {g!r} is not named by the repository's documentation or flow code")
        for k in row.get("codes", []):
            if k not in (m2.get("codes") or {}):
                errs.append(f"m2 gate {g}: unknown code {k!r}")
        for r in row.get("skills", []):
            if r["name"] not in skill_names:
                errs.append(f"m2 gate {g}: unknown skill {r['name']!r}")
            if not r.get("source"):
                errs.append(f"m2 gate {g}/{r['name']}: no source")
    return errs


def _rank(hits: list[tuple[str, int]], allowed: set[str] | None, k: int | None, by_evidence: bool = True) -> list[str]:
    score: dict[str, list[int]] = {}
    for name, ev in hits:
        if allowed is not None and name not in allowed:
            continue
        s = score.setdefault(name, [0, 0])
        s[0] += 1
        s[1] += ev
    order = sorted(score, key=(lambda n: (-score[n][0], -score[n][1], n)) if by_evidence else (lambda n: (-score[n][0], n)))
    return order[:k] if k else order


def keys_in(text: str, m2: dict) -> tuple[list[str], list[str]]:
    """The map keys a failure text names: (codes, gate base names). Codes by the same boundary rule as the vocabulary; a gate as ``post_<stage>_<name>`` or
    ``<name>`` with spaces read as underscores."""
    codes = [c for c in expand_codes(text) if c in (m2.get("codes") or {})]
    norm = re.sub(r"\s+", "_", text.lower())
    gates = [g for g in (m2.get("gates") or {})
             if re.search(r"(?<![a-z0-9])(?:post_(?:synth|place|route)_)?" + re.escape(g) + r"(?![a-z0-9_])", norm)]
    return codes, gates


def lookup_failure(text: str, m2: dict, allowed: set[str] | None = None, k: int | None = None, by_evidence: bool = True) -> list[str]:
    """M2: ordered skill names for a failure text. Skills ranked by how many of the text's keys name them, then (``by_evidence``, the default) by their summed
    evidence, then by name; ``by_evidence=False`` is the order brief 318's PREREG states (key count, then name)."""
    codes, gates = keys_in(text, m2)
    hits = [(s["name"], s["mentions"]) for c in codes for s in m2["codes"][c]["skills"]]
    hits += [(s["name"], s["evidence"]) for g in gates for s in m2["gates"][g]["skills"]]
    return _rank(hits, allowed, k, by_evidence)


def owner_of(text: str, m2: dict) -> str | None:
    """M2: the owning stage's cause for the first key of the text that has one (None when no key does)."""
    codes, gates = keys_in(text, m2)
    for c in codes:
        if m2["codes"][c].get("owner"):
            return m2["codes"][c]["owner"]
    for g in gates:
        if m2["gates"][g].get("owner"):
            return m2["gates"][g]["owner"]
    return None


def features_in(text: str, m1: dict) -> list[str]:
    return [fid for fid, f in (m1.get("features") or {}).items() if re.search(f["detect"], text, re.I)]


def lookup_features(text: str, m1: dict, allowed: set[str] | None = None, k: int | None = None, by_evidence: bool = True) -> list[str]:
    """M1: ordered skill names for a spec text. Skills ranked by how many matched features name them, then (``by_evidence``) summed evidence, then name."""
    hits = [(r["name"], r["evidence"]) for fid in features_in(text, m1) for r in m1["features"][fid]["skills"]]
    return _rank(hits, allowed, k, by_evidence)


def main(argv: list[str] | None = None) -> int:
    from agent.access import require_or_exit
    require_or_exit('agent.core.know_how_maps')
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "validate"):
        p = sub.add_parser(name)
        p.add_argument("--bank", type=Path, required=True)
        p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(build(a.bank, a.repo))
        return 0
    from agent.core.skill_index import all_entries
    m1, m2 = load(a.bank)
    ents = all_entries(a.bank)
    sections = set(yaml.safe_load((a.bank / "SECTIONS.yaml").read_text())["sections"])
    errs = validate(m1, m2, {e.name for e in ents}, sections, code_vocabulary(a.repo), gate_vocabulary(a.repo), {e.path for e in ents})
    for e in errs:
        print("ERROR", e)
    print("ok" if not errs else f"{len(errs)} problems")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
