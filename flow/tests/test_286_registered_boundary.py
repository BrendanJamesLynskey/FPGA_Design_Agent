"""Brief 286: the IP library's registered-boundary variants. The lookup (flow/ipvariants.py, `agent ip`) recommends one when the asked
clock needs it, each variant declares one clock more latency than its base, and every registered row sits in the char file beside the
row it is compared with. No simulator and no Vivado: the numbers come from the committed char files."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from flow import ipvariants as iv

ROOT = Path(__file__).resolve().parents[2]
A7, K26 = "xc7a100tcsg324-1", "xck26-sfvc784-2LV-c"
# registered variant -> the existing variant it adds one registered boundary to
PAIRS = {"crc32_step": {"word_reg": "word", "byte_reg": "byte"}, "arp_responder": {"reg_in": "base"}, "mdio_master": {"reg_in": "base"},
         "fir": {"dsp_bram_reg": "dsp_bram", "dist_ram_reg": "dist_ram", "serial_reg": "serial"},
         "dds_awg": {"bram_reg": "bram", "lut_reg": "lut"}, "igmp_join": {"reg_in": "base"}, "ipv4_udp_rx": {"reg_cfg": "base"},
         "icmp_echo": {"bram_reg": "bram", "lutram_reg": "lutram"}}
# entries whose declared latency is a figure inside the block (a pick to a frame, a frame to a reply) that registering the inputs does not change
SAME_LATENCY = {"igmp_join", "ipv4_udp_rx", "icmp_echo"}


def _fits(rows):
    return [r["variant"] for r in rows if r["fits"]]


def test_lookup_recommends_the_registered_variant_when_the_clock_needs_it():
    """arp_responder with 16 cache entries at 8 ns (125 MHz) on the Artix-7: base is measured below 125 MHz with its boundary timed, reg_in above."""
    rows = iv.choose("arp_responder", {"CACHE_N": 16, "HOLDOFF": 1000}, A7, clock_ns=8.0)
    assert _fits(rows) == ["reg_in"], [(r["variant"], r["reasons"]) for r in rows]
    base = next(r for r in rows if r["variant"] == "base")
    assert any("MHz" in why for why in base["reasons"])


def test_lookup_orders_the_crc_variants_for_a_fast_clock():
    """crc32_step at 3.6 ns (277.8 MHz): only the two registered variants reach it; for throughput the word variant (II 1) comes first."""
    rows = iv.choose("crc32_step", {}, A7, clock_ns=3.6, objective="throughput")
    assert _fits(rows) == ["word_reg", "byte_reg"], [(r["variant"], r["reasons"]) for r in rows]


def test_lookup_does_not_recommend_a_registered_variant_that_did_not_help():
    """arp_responder on the K26 at 5 ns (200 MHz) with 16 entries: the registered row is measured slower than the base row there (the worst path
    is the reset port), so neither fits and nothing is recommended."""
    rows = iv.choose("arp_responder", {"CACHE_N": 16, "HOLDOFF": 1000}, K26, clock_ns=5.0)
    assert _fits(rows) == []


@pytest.mark.parametrize("block", sorted(PAIRS))
def test_each_registered_variant_declares_its_latency_against_its_base(block):
    for reg, base in PAIRS[block].items():
        for pt in iv._yaml(block)["characterisation"]["points"]:
            a, b = iv.predict(block, base, pt), iv.predict(block, reg, pt)
            assert b["latency"] == a["latency"] + (0 if block in SAME_LATENCY else 1), (block, reg, pt, a["latency"], b["latency"])
            assert b["ii"] >= a["ii"] and b["uses"].get("dsp") == a["uses"].get("dsp")


@pytest.mark.parametrize("block", sorted(PAIRS))
def test_every_registered_row_has_its_base_row_and_validates(block):
    assert iv.validate(block) == []
    for f in (ROOT / "ip_lib" / block / "char").glob("*.json"):
        d = json.loads(f.read_text())
        rows = {(r["variant"], json.dumps(r["params"], sort_keys=True)): r for r in d["results"]}
        for (v, pk), r in rows.items():
            if v in PAIRS[block]:
                assert (PAIRS[block][v], pk) in rows, (f.name, v, pk)
                assert r["worst_path_port"] in ("none", "input", "output", "input and output")
                assert "before_boundary" not in r      # a registered row was never measured with the ports unconstrained
