# Superseded: five runs stopped by a flow fault (ILA debug build), 21 Dec 2026

These five development-task runs (r1) at commit `ad5cce61e` stopped at stage 9 because the flow's ILA debug build failed
(`ERROR: [Ipptcl 7-1624] IP commands are only valid for RTL projects`: the build resumed from the base `post_synth.dcp`,
so `create_ip` had no project; three of them also met a one-item `pins` list written as its Python text). That is a flow
fault, not the agent's work. Brief 350 (PR #485) fixed both. Owner decision, 21 Dec: fix, re-pin, re-run. The five are
re-run at the new pin (PREREG amendment of 21 Dec) and those re-runs are the scored records in `../records/`. These
records are kept unchanged for reference and are not scored.
