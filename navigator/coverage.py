"""What of the command line the Navigator offers (brief 388): every subcommand and option of the tools below, each either offered in a page, a command
to copy, left out with its reason, or not built yet. The table in ``navigator/README.md`` is made from this file and from the tools' own argument
parsers (``python -m navigator.coverage --write``); a test fails when a parser gains an option that is not listed here.

``EXTRA`` is the controls in the "More choices" drawer of the request page: the browser sends a name and one of the listed values, never free text.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path
from typing import Any

OFFERED, COPY, OUT, NOT_BUILT = "offered", "command", "left out", "not built yet"

_UNPROVEN = "Not yet proven by a live run."
#: flag -> (group, label, choices (the first is the default and passes nothing), plain help)
EXTRA: dict[str, tuple[str, str, tuple[str, ...], str]] = {
    "--hdl": ("The design", "Language", ("sv", "vhdl"), "SystemVerilog, or VHDL-2008."),
    "--design-plan": ("The design", "Plan the datapaths before writing", ("off", "on"), "Maps each operation to DSP, RAM, carry chain or LUTs first. For arithmetic-heavy designs."),
    "--hier": ("The design", "Build it block by block", ("off", "on"), "Interface contracts first, then a bench per block. SystemVerilog only. " + _UNPROVEN),
    "--soc": ("The design", "Use the supplied soft processor", ("off", "on"), "Nexys A7 only. " + _UNPROVEN),
    "--requirements": ("Checking", "Unanswered questions", ("", "loose", "standard", "strict"), "loose: defaulted and listed; standard: a high-risk one must be answered; strict: every one."),
    "--req-sva": ("Checking", "An assertion for each requirement", ("off", "on"), "Writes and proves or bounded-checks one property per checkable requirement."),
    "--coverage-loop": ("Checking", "Chase coverage holes", ("off", "on"), "Extra rounds of directed stimulus when only coverage checks fail."),
    "--closure": ("The build", "Loop on timing, area and power", ("off", "on"), "Keeps changing the design until all hold or the loop stalls. Tested with stand-ins only. " + _UNPROVEN),
    "--concurrency": ("The build", "Work on design and tests at once", ("off", "on"), "Faster; not combined with block by block."),
}


def extra_args(values: Any, board: str, summary: dict[str, Any]) -> list[str]:
    """The command-line words for the drawer's choices. Raises ValueError with the reason the command line would give."""
    if values in (None, {}):
        return []
    if not isinstance(values, dict) or any(k not in EXTRA or v not in EXTRA[k][2] for k, v in values.items()):
        raise ValueError("a choice must be one of the listed values")
    args: list[str] = []
    for flag, (_, _, choices, _) in EXTRA.items():
        v = values.get(flag, choices[0])
        if v != choices[0]:
            args += [flag] if flag == "--design-plan" else [flag, v]
    if values.get("--soc") == "on" and board != "nexys_a7_100t":
        raise ValueError("the supplied soft processor is for the Nexys A7 only")
    from agent.graph import hier                                 # the command line's own refusals, with its own words
    why = hier.refusals(argparse.Namespace(hier=values.get("--hier", "off"), services=("req", "design", "verif"), hdl=values.get("--hdl", "sv"),
                                           concurrency=values.get("--concurrency", "off")))
    if why:
        raise ValueError("; ".join(why))
    if args:
        summary["choices"] = {k: v for k, v in values.items() if v != EXTRA[k][2][0]}
    return args


# -- the classification -----------------------------------------------------------------------------------------------------------
_SCORING = "for scoring and experiments, not for building your design"
_CLI_ONLY = "the Navigator has no page for it; run it from a terminal"
_REPLAY = "replay and reproducibility tooling"
_ROUTING = "model-routing experiment; the Navigator sends one model"
#: command -> [(state, reason, "option option ...")]. A command with no option of its own is written "(command)".
TABLE: dict[str, list[tuple[str, str, str]]] = {
    "agent run": [
        (OFFERED, "Your request page", "spec --name --board --max-usd --verif-profile --cc-model --cc-effort --target"),
        (OFFERED, "Your request page, More choices", " ".join(EXTRA)),
        (OFFERED, "set by the Navigator: questions on, stops before the board, documents off", "--interview --stop-after --docs"),
        (OFFERED, "Start page", "--harness --harness-arm --set --services --given-spec --given-rtl --given-tests"),
        (OFFERED, "Your request page and Start page; on there for a new design", "--ask-form"),
        (OFFERED, "Permissions page", "--permissions --allow --ask --deny --ask-above-usd"),
        (COPY, "it pauses after every stage for a decision the Live page cannot give yet", "--review"),
        (COPY, "needs a settings file that `agent propose` writes", "--settings"),
        (COPY, "special goals that need files the page does not take", "--no-shell --block-for-shell --data-dir"),
        (COPY, "a gap report can stop the run for a change of requirements, which the page does not handle yet", "--spec-return --spec-return-cap --spec-return-calls"),
        (COPY, "a longer stage 0 with its own model budget; not tried from the page", "--readiness --readiness-rounds --readiness-calls"),
        (COPY, "writes an extra board test at stage 9, which a Navigator run does not reach", "--soak"),
        (OUT, "the checking profile sets it", "--verif-level"),
        (OUT, _SCORING, "--hidden-spec --oracle --oracle-cc-model --graded-path --spec-tests --spectest-model --spectest-max-loops --budget-scale --kway"),
        (OUT, "on by default; taking one off is for experiments", "--skill-compiler --required-facts"),
        (OUT, _ROUTING, "--profile --roles --routing --skill-routing --router-model --router-k --model --model-config --models-file"),
        (OUT, _REPLAY, "--replies --reply --replay --record --deterministic --tape --record-tape --replay-tape"),
        (OUT, "the owner's own flag; the Navigator never passes it", "--allow-fable"),
        (OUT, "turns a safety stop off", "--allow-mcp-pending"),
        (OUT, "takes one of the checks of the independent check out; the Navigator leaves them all on", "--switch-off"),
        (OUT, "needs prompts that are not pinned yet; no live run", "--judge --reuse"),
        (OUT, "needs prompts that are not pinned yet, and it pauses for a signature the Live page cannot take yet; no live run", "--customer-pages --customer-pages-limit"),
        (OUT, "needs prompts that are not pinned yet, and works only with --customer-pages; no live run", "--claims"),
        (OUT, "changes how the simulated customer of a scored run answers; a person's interview never uses it", "--customer"),
        (OUT, "off by default: changes what the Modeller and the Verifier are given; no live run", "--answers-note"),
        (OUT, "off by default: ends stage 2 at simulation, or adds a stop on tokens; used by experiments", "--sim-only --max-tokens"),
        (OUT, "off by default: only for an experiment about how the library is used, with a stand-in customer", "--library-trial"),
    ],
}
# commands the parsers have besides ``run``: filled from the parsers in NOTES below, one reason per command
NOTES: dict[str, tuple[str, str]] = {
    "agent resume": (OFFERED, "Start page: change a finished design (the plan is `--dry-run`, the chosen start is `--from-stage`) or a managed project (`--scope`). "
                              "Live page: answering a question or a permission. The rest (attach, rewind, kind, name, replay) are commands"),
    "agent status": (OFFERED, "Live page"),
    "agent ask": (OFFERED, "Live page"),
    "agent request": (OFFERED, "Live page (a pause cannot yet be resumed from the page)"),
    "agent models": (OFFERED, "Models page (show) and Health page (check)"),
    "agent revise": (COPY, "changes a finished design's goals or part; " + _CLI_ONLY),
    "agent latency": (OUT, _SCORING),
    "agent improve": (COPY, "analyses a design and offers ways to improve it; " + _CLI_ONLY),
    "agent example list": (OFFERED, "Examples page"), "agent example run": (OFFERED, "Examples page"), "agent example compare": (OFFERED, "Examples page"),
    "agent example finish": (COPY, _CLI_ONLY), "agent example record": (OUT, "keeps a new reference run: a maintainer's step"),
    "agent example tools": (COPY, _CLI_ONLY),
    "agent propose": (COPY, "reads an input folder and proposes settings; " + _CLI_ONLY),
    "agent records": (COPY, "writes the record set of a results folder; " + _CLI_ONLY),
    "agent document": (COPY, "writes the documents of a finished run; " + _CLI_ONLY),
    "agent review": (COPY, "reviews an existing design; " + _CLI_ONLY),
    "agent doctor": (COPY, "checks the installation; the Health page shows the tools and the key's presence"),
    "agent ip search": (COPY, _CLI_ONLY), "agent ip rank": (COPY, _CLI_ONLY), "agent ip show": (COPY, _CLI_ONLY),
    "agent ip use": (COPY, "copies an entry into a managed design; an owner's command"),
    "agent project check": (COPY, _CLI_ONLY), "agent project status": (OFFERED, "Project page"), "agent project hash": (COPY, _CLI_ONLY),
    "agent project gen-tests": (COPY, _CLI_ONLY), "agent project spec": (COPY, _CLI_ONLY),
    "flow inspect": (COPY, "opens a finished build in Vivado; " + _CLI_ONLY),
    "debug_core plan": (COPY, "logic analyser; " + _CLI_ONLY), "debug_core build": (COPY, "logic analyser build; " + _CLI_ONLY),
    "debug_core capture": (OUT, "programs a board: needs your yes to the file"), "debug_core run": (OUT, "programs a board: needs your yes to the file"),
    "debug_core answer": (COPY, _CLI_ONLY), "debug_core view": (COPY, _CLI_ONLY), "debug_core query": (COPY, _CLI_ONLY), "debug_core schema": (COPY, _CLI_ONLY),
    "flow.eyescan run": (OUT, "drives the board and the laser: a gated board tool"), "flow.eyescan laser-off": (OUT, "drives the laser: run it at the bench"),
    "flow.eyescan probe": (COPY, "reads the board; " + _CLI_ONLY), "flow.eyescan summary": (COPY, _CLI_ONLY), "flow.eyescan plot": (COPY, _CLI_ONLY),
    "flow.eyescan page": (OFFERED, "Measurements page"), "flow.eyescan compare": (OFFERED, "Measurements page"), "flow.eyescan api": (OFFERED, "Measurements page"),
    "flow.eyescan serve": (OFFERED, "Measurements page"),
    "lab instruments": (COPY, "`python -m hil.lab` shows the lab a design would see; driving an instrument is done at the bench"),
    "agent self-improvement": (NOT_BUILT, "planned work; there is nothing to offer yet"),
}
#: The options each command in NOTES had when its line was written: a new one fails the test until someone has looked at the line.
SEEN: dict[str, str] = {
    "agent resume": "--replies --reply --replay --record --deterministic --tape --record-tape --replay-tape --permissions --allow --ask --deny --ask-above-usd run_id --name change --rewind --max-usd --kind --from-stage --dry-run --scope --strategy-file --stop-after --board --model --harness --cc-model --cc-effort --profile --roles --verif-level --docs --models-file --model-config --budget-scale --skill-compiler --required-facts --skill-routing --router-model --router-k --no-shell --attach --allow-fable --allow-model-change",
    "agent revise": "design --goal --retarget --dry-run --source --max-usd --stop-after --board --model --harness --cc-model --cc-effort --profile --roles --verif-level --docs --models-file --model-config --budget-scale --allow-fable --allow-model-change --replies --reply --replay --record --deterministic --tape --record-tape --replay-tape",
    "agent propose": "folder --board --out",
    "agent records": "run_dir --out --file --files-from",
    "agent document": "run_dir --board --cc-model --cc-effort --verif-level --replay",
    "agent review": "design --out --intent --improvements --no-judge --model --effort --claude-bin",
    "agent models": "action --models-file --model-config --allow-fable --json --probe",
    "agent status": "run_dir --follow --console --step --json",
    "agent ask": "run_dir question",
    "agent request": "run_dir --control --design",
    "agent latency": "checkout --arm --design --model --max-iter --max-turns --max-usd --out --goal --replay",
    "agent improve": "design request --analyse-only --more --edit --choose --dry-run --build-dir --blind --latency-path --out --json --models-file --model-config --replay --record --board --verif-level --stop-after --max-usd",
    "agent example list": "--json",
    "agent example run": "name --max-usd --no-slot --allow-unpinned --dry-run",
    "agent example compare": "run_dir --json",
    "agent example finish": "name run_dir --allow-unpinned",
    "agent example record": "name run_dir --allow-unpinned",
    "agent example tools": "name --ref --vivado --other-path --no-slot",
    "agent ip search": "words --part --clock-ns --budget --need-ii --objective --language --params -k --json",
    "agent ip rank": "entry --params --part --clock-ns --budget --need-ii --objective",
    "agent ip show": "entry --params --variant --part --language",
    "agent ip use": "entry design --params --variant --dry-run",
    "agent project check": "dir --json",
    "agent project status": "dir --json --html",
    "agent project hash": "dir --module --json",
    "agent project gen-tests": "dir --module",
    "agent project spec": "dir --interview --hidden-spec --model --board --usd-cap --record --replay",
    "flow inspect": "design --variant --stage --open --verify --rtl --no-project --no-views --schematic --out",
    "flow.eyescan run": "--out --name --label --fake --seed --serial --lock-text --eq --target-ber --min-errors --hstep --vstep --vmax --vs-range --tx-diff --tx-pre --tx-post --no-laser --partial",
    "flow.eyescan laser-off": "--serial",
    "flow.eyescan probe": "--serial",
    "flow.eyescan summary": "dir",
    "flow.eyescan plot": "capture --out --ber",
    "flow.eyescan page": "captures --output --label",
    "flow.eyescan compare": "a b --ber",
    "flow.eyescan api": "capture --what --ber --axis --min-width-ui --min-height-mv",
    "flow.eyescan serve": "source --port",
    "debug_core plan": "design request --intent --model --out",
    "debug_core build": "plan",
    "debug_core capture": "plan --board --no-program --out",
    "debug_core run": "design request --intent --model --build --yes --board --out",
    "debug_core answer": "capture",
    "debug_core view": "capture --out",
    "debug_core query": "capture query --other",
    "debug_core schema": "name",
}
#: Rows with no argument parser to read.
NO_PARSER = ("lab instruments", "agent self-improvement")


# -- the parsers --------------------------------------------------------------------------------------------------------------------
class _Got(Exception):
    def __init__(self, parser: argparse.ArgumentParser):
        self.parser = parser


def _parser_of(module: str) -> argparse.ArgumentParser:
    """The parser a tool builds in its ``main``, caught at ``parse_args`` (before it does anything)."""
    mod = importlib.import_module(module)
    real = argparse.ArgumentParser.parse_args

    def stop(self: argparse.ArgumentParser, *a: Any, **k: Any) -> Any:
        raise _Got(self)

    argparse.ArgumentParser.parse_args = stop                  # type: ignore[method-assign]
    try:
        mod.main([])
    except _Got as g:
        return g.parser
    finally:
        argparse.ArgumentParser.parse_args = real              # type: ignore[method-assign]
    raise RuntimeError(f"{module}: no parser")


def parsed() -> dict[str, list[str]]:
    """{command: its options} from the tools' parsers. A command with subcommands appears once per subcommand."""
    out: dict[str, list[str]] = {}

    def walk(p: argparse.ArgumentParser, name: str) -> None:
        subs = [a for a in p._actions if isinstance(a, argparse._SubParsersAction)]
        opts = [a.option_strings[-1] if a.option_strings else a.dest for a in p._actions if not isinstance(a, (argparse._HelpAction, argparse._SubParsersAction))]
        if subs:
            for a in subs:
                for n, s in a.choices.items():
                    walk(s, f"{name} {n}")
        else:
            out[name] = opts or ["(command)"]

    from agent.__main__ import build_parser
    walk(build_parser(), "agent")
    for module, name in (("agent.ip_cmd", "agent ip"), ("project.cli", "agent project"), ("flow.inspect_build", "flow inspect"), ("flow.eyescan.__main__", "flow.eyescan"),
                         ("debug_core.__main__", "debug_core")):
        sub = _parser_of(module)
        out.pop(name, None)                                    # the agent parser only names these; their own parsers have the detail
        walk(sub, name)
    return out


def missing(found: dict[str, list[str]] | None = None) -> list[str]:
    """What a parser has that this file does not list, and what this file lists that no parser has."""
    found = parsed() if found is None else found
    bad: list[str] = []
    for cmd, opts in found.items():
        if cmd in TABLE:
            listed = [o for _, _, names in TABLE[cmd] for o in names.split()]
            bad += [f"{cmd} {o}: not listed" for o in opts if o not in listed]
            bad += [f"{cmd} {o}: listed but no such option" for o in listed if o not in opts]
            bad += [f"{cmd} {o}: listed twice" for o in set(listed) if listed.count(o) > 1]
        elif cmd not in NOTES:
            bad.append(f"{cmd}: command not listed")
        else:
            seen = SEEN.get(cmd, "(command)").split()
            bad += [f"{cmd} {o}: not listed" for o in opts if o not in seen]
            bad += [f"{cmd} {o}: listed but no such option" for o in seen if o not in opts]
    bad += [f"{cmd}: listed but no such command" for cmd in [*TABLE, *NOTES] if cmd not in found and cmd not in NO_PARSER]
    return bad


def markdown(found: dict[str, list[str]] | None = None) -> str:
    found = parsed() if found is None else found
    lines = ["| Command | Options | In the Navigator | Why, or where |", "|---|---|---|---|"]
    for cmd in [*found, *NO_PARSER]:
        if cmd in TABLE:
            lines += [f"| `{cmd}` | {' '.join(f'`{o}`' for o in names.split())} | {state} | {why} |" for state, why, names in TABLE[cmd]]
        elif cmd in NOTES:
            opts = [o for o in found.get(cmd, []) if o != "(command)"]
            lines.append(f"| `{cmd}` | {' '.join(f'`{o}`' for o in opts) or '-'} | {NOTES[cmd][0]} | {NOTES[cmd][1]} |")
    return "\n".join(lines) + "\n"


BEGIN, END = "<!-- coverage: begin (python -m navigator.coverage --write) -->", "<!-- coverage: end -->"


def readme_with(text: str, table: str) -> str:
    a, b = text.index(BEGIN) + len(BEGIN), text.index(END)
    return text[:a] + "\n" + table + text[b:]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m navigator.coverage", description="What of the command line the Navigator offers.")
    ap.add_argument("--write", action="store_true", help="rewrite the table in navigator/README.md")
    a = ap.parse_args(argv)
    from agent.access import require_or_exit              # every entry point that reaches the agent's code passes the gate
    require_or_exit("python -m navigator.coverage")
    found = parsed()
    for m in missing(found):
        print("coverage:", m, file=sys.stderr)
    if a.write:
        p = Path(__file__).with_name("README.md")
        p.write_text(readme_with(p.read_text(), markdown(found)))
    else:
        print(markdown(found), end="")
    return 1 if missing(found) else 0


if __name__ == "__main__":
    sys.exit(main())
