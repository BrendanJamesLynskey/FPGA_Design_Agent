# Quartus report fixtures (brief 351): SYNTHETIC

Every file here is **hand-written and synthetic**. The layout imitates the reports Quartus Prime Lite writes (`.map.rpt`, `.fit.summary`,
`.fit.rpt`, `.sta.summary`, `.sta.rpt`, `.asm.rpt`), but the numbers, names and messages were typed by hand for the tests of
`flow/quartus/reports.py` and `flow/quartus/gates.py`; none is copied from a real compile and none is a measurement.

Why synthetic: the Quartus Prime licence (section 2.2.8) does not allow publishing the results of testing the software without Intel's
written permission, so no real Quartus output is committed to this public repository. The parsers were checked against real reports
locally; that check is recorded outside the repository.

`pass/` is a build directory whose gates all pass. The tests make each failing case by editing a copy of it.
