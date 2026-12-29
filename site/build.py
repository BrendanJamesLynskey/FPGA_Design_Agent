#!/usr/bin/env python3
"""Build the static site: site/src/*.html (fragments with {{data.path}} tokens) -> site/public/*.html.

    python3 site/export.py        # results -> site/data/*.json
    python3 site/build.py         # write site/public/
    python3 site/build.py --check # exit 1 if public/ is stale, or if any number shown is not in site/data/*.json
    python3 site/build.py --fixture site/tests/fixtures/eval1_synthetic.json --out /tmp/x   # preview the eval-1 section
    python3 site/build.py --showcase-fixture site/tests/fixtures/showcase --out /tmp/x      # preview the showcase template

Number assertion: every numeric token in the visible text of the built pages must occur in the data files (or in
site/numbers_allow.txt, each entry with a reason). The synthetic eval-1 fixture is only ever used with --fixture and
is never copied into site/data/. eval-1 results appear when site/data/eval1.json exists (schema: tests/fixtures).
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import logo  # noqa: E402  (the FPGA Force mark, brief 237)
ROOT = HERE.parent
DATA = HERE / "data"
SRC = HERE / "src"
SITE_URL = "https://fpgaforce.vercel.app"    # where the site is served; Open Graph image links must be absolute
REPO = "https://github.com/BrendanJamesLynskey/FPGA_Design_Agent"

PAGES = [  # file, nav label, title, description, data keys inlined
    ("index.html", "Home", "FPGA Force", "An agentic FPGA design environment: from a plain-English request to a checked bitstream. Language-model agents write the spec, tests and RTL; checks run by code judge them, and a person approves anything that touches a board.", []),
    ("why.html", "Why", "Why FPGA Force", "The one-page summary: what makes this agent different; each claim opens to what it means, an example from this project with its numbers, what it does not do yet, and where to read more.", []),
    ("agent.html", "The agent", "The agent", "The agent itself: a LangGraph controller over Deep Agents or Claude Code role agents, drawn from its code, with a recorded run replayed through the diagrams.", ["agent_graph"]),
    ("navigator.html", "The Navigator", "The Navigator", "The page an engineer uses to work with the agent: start a design, answer its questions, ask for changes while it works, or ask for only a part. Pictures of the real page, and what it cannot do yet.", []),
    ("changes.html", "What's new", "What changed in the agent since 23 November", "Every merged change to the agent since 23 November 2026, in plain words: what it does, what a committed record shows and with which model, what it does not show, and the evidence, each linked to its pull request.", []),
    ("story.html", "How it was built", "How the agent was built", "How the agent was designed, measured and corrected: a timeline, an experiment card for every test including the nulls and the stopped evaluation, the method, the improvement loop and the lessons, with every number read from a committed result file.", ["dev"]),
    ("worked-example.html", "Worked example", "Worked example: a 10G trading path on the KR260", "One design end to end, seen as who did what: what the human specified, what the agent built, what verified it, what the board measured, and where human judgement mattered, each linked to its committed record.", ["kr260"]),
    ("inspect.html", "Inspect it", "Inspect the implementation", "Everything the agent writes is open to inspection but need not be read: where the RTL, generated documents, reports, checkpoints and run records are, and how to open them.", []),
    ("how.html", "How it works", "How it works", "The stages, the verification stages, mutation testing, the knowledge bank and the tools, with a stage walk-through replayed from a real run record.", ["replay", "loop"]),
    ("verification.html", "Verification", "How the designs are verified", "Each verification technique the agent and the flow use, simulation, hidden tests, coverage, mutation testing, protocol checkers, formal proofs, clock-crossing checks, static checks, the board and traceability: what it finds and cannot find, where it runs, and the measured evidence, with every number read from a committed result file.", []),
    ("traceability.html", "Traceability", "What is specified, and what checks it", "Every requirement of a design against the checks that name it, by method: simulation, formal, timing, the board. Naming is not yet proof of testing. Each status is computed from the evidence files; gaps, stale evidence and requirements that only hardware can close are shown plainly.", []),
    ("verified.html", "Verified", "What verified has to mean here", "What the verified label means: a generated, hash-pinned record of what is verified ships with every design, arithmetic function and IP-library entry, and the label is earned only when every criterion is met; otherwise it names what is missing.", []),
    ("flow-notes.html", "Beyond the flow", "Beyond the standard flow", "Where the agent's flow goes further than the standard Vivado flow: missing CDC constraints, crossings report_cdc cannot see, timing exceptions that hide failures, and more, each with its evidence and status.", ["flow_notes"]),
    ("expertise.html", "Expertise", "Areas of expertise", "What the agent knows, what its flow checks and what has been measured, area by area, in drawers; each area states how far its evidence goes.", []),
    ("run.html", "One complete run", "One complete run", "One run of FPGA Force laid out whole: the request, the questions and answers, the design, the checks, the reports, the board log, and what was not checked.", []),
    ("examples.html", "Examples", "Examples", "Development tasks end to end: spec, clarify, gates, timing and area, and the reference design on the board.", ["board"]),
    ("showcase.html", "Showcase", "Showcase", "Larger projects built by a general coding agent alongside FPGA Force, each to be measured on the board; each published page will replay its recorded data and give the story, the evidence and its limits. Projects in progress are listed without numbers.", []),
    ("problems.html", "Problems", "Problems", "Every benchmark task: development tasks in full with spec, hidden tests, reference RTL, mutants and the golden model running; held-out tasks by id and tier only.", ["catalogue_index"]),
    ("evaluation.html", "Evaluation", "How it is evaluated", "The held-out evaluation in plain words: split, hidden grader, repeated runs of each task, and an interval over tasks.", []),
    ("questions.html", "Have you tried?", "Have you tried ...?", "The ideas someone who builds agents would raise first, better models, a plain coding agent, best of several runs, fine-tuning and more, and whether each has been tried on this project.", []),
    ("ideas.html", "Ideas not yet tested", "Ideas not yet tested", "Where FPGA Force could go next: each idea, why an engineer would want it, how it would be tested, and what result would keep it or end it.", []),
    ("results.html", "Results", "Results", "How often the agent succeeds on a fixed set of tasks, run by run, and what is not known yet: there is no held-out score.", ["dev", "eval1"]),
]


# the pager at the foot of each page follows the menu
_ORDER = ["index", "why", "agent", "navigator", "story", "changes", "ideas", "how", "verification", "verified", "flow-notes", "expertise", "inspect", "results", "evaluation", "questions",
          "traceability", "problems", "run", "worked-example", "examples", "showcase"]
PAGES.sort(key=lambda p: _ORDER.index(p[0].removesuffix(".html")))

NAV_SUB = [("agent.html", "agent.html#harness", "Harness")]     # brief 47: a section linked from the nav, after its page


def load_data(fixture: Path | None):
    d = {p.stem: json.loads(p.read_text()) for p in DATA.glob("*.json")}
    d["tasks"] = {p.stem: json.loads(p.read_text()) for p in sorted((DATA / "tasks").glob("*.json"))}
    if fixture:
        d["eval1"] = json.loads(fixture.read_text())
    return d


def lookup(d, path):
    cur = d
    for part in path.split("."):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def fmt(v):
    if v is None:                       # every page: blank for none, yes/no for a boolean, never a Python repr
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, int) and abs(v) >= 1000:
        return f"{v:,}"
    return str(v)


def hid(r):
    """Hidden-test cell: a bench that never started has no count to show (0 of 0 reads as no tests ran, not as a failure)."""
    return "bench did not start (counts as failed)" if not r["tests_total"] else f'{r["tests_passed"]} of {r["tests_total"]}'


def wh(v):
    return f"{v:.2f}" if isinstance(v, (int, float)) else "not recorded"


def exc(v):
    """report_cdc's exception column: Vivado prints the word None when no exception applies; say so in words."""
    return "none (no exception)" if v in (None, "None") else v


def cell(c):
    """A table cell: yes/no for a boolean, blank for none, otherwise as given."""
    return "" if c is None else ("yes" if c else "no") if isinstance(c, bool) else str(c)


def table(head, rows, num=()):
    h = "".join(f'<th class="num">{html.escape(x)}</th>' if i in num else f"<th>{html.escape(x)}</th>" for i, x in enumerate(head))
    b = ""
    for r in rows:
        b += "<tr>" + "".join(f'<td class="num">{html.escape(cell(c))}</td>' if i in num else f"<td>{html.escape(cell(c))}</td>" for i, c in enumerate(r)) + "</tr>"
    return f'<div class="tablewrap" tabindex="0"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


OUT_TEXT = {"pass": "passed", "caught_and_repaired": "gate failed, repaired, passed", "escape": "escape (own checks passed, hidden failed)",
            "internal_stop_hidden_pass": "internal stop, hidden tests pass",
            "unresolved": "unresolved spec-test verdict (not a clean stop)", "fail": "failed"}


def block(name, d):
    """Server-side blocks: {{!name}}."""
    if name in ("journey_figure", "rounds_figure", "share_figure"):        # brief 414: pictures drawn from the run records
        import pictures
        return {"journey_figure": pictures.journey, "rounds_figure": pictures.rounds, "share_figure": pictures.share}[name](d["journey"])
    if name == "example_runs":
        import pictures
        names = {"c9_median3x3": "Median filter", "c10_dds_sine": "Sine-wave generator", "c14_int8_dot_requant": "Small arithmetic unit"}
        mark = {"pass": "both", "caught_and_repaired": "both", "internal_stop_hidden_pass": "own", "escape": "no", "fail": "no", "unresolved": "no"}
        return ('<figure class="tally">' + "".join(f'<div class="trow"><span class="tlab">{html.escape(names[x["task"]])}</span><div class="sqs" role="img" aria-label="'
                + "; ".join(f'run {r["run"]}: {OUT_TEXT[r["outcome"]]}' for r in x["runs"]) + '">' + "".join(f'<span class="sq3 {mark[r["outcome"]]}"></span>' for r in x["runs"]) + "</div></div>"
                for x in d["examples"]) + '<ul class="rkey"><li><span class="sq3 both"></span>passed the hidden tests and its own checks</li><li><span class="sq3 own"></span>right, but stopped by its own checks</li>'
                '<li><span class="sq3 no"></span>wrong, though its own checks passed</li></ul><figcaption>One square per run, in the order they were made. The agent was changed after each failure, so this is a record of the work and not a score.</figcaption></figure>')
    if name == "what_ran":                                        # brief 454: one table, /how and /results
        import what_ran
        return what_ran.section(d["what_ran"])
    if name == "flow_figure":
        import worked
        return worked.flow_both()
    if name == "evidence_matrix":
        import worked
        return worked.matrix(d["kr260"])
    if name == "builds_table":
        import worked
        return worked.builds_table(d["kr260"])
    if name == "showcase_index":
        import showcase
        return showcase.index_body(d["showcase"])
    if name == "c14_table":
        ex = [e for e in d["examples"] if e["task"] == "c14_int8_dot_requant"][0]
        rows = []
        for r in ex["runs"]:
            rows.append([r["run"], OUT_TEXT[r["outcome"]], hid(r), r["failure_class"] or "none"])
        return table(["Run", "Outcome", "Hidden tests", "What went wrong (from the run record)"], rows, num=(0,))
    if name == "qor_table":
        rows = []
        for e in d["examples"]:
            for r in e["runs"]:
                if r["wns_ns"] is None:
                    continue
                rows.append([e["task"], r["run"], hid(r), f'{r["wns_ns"]:+.3f}', r["lut"], r["ff"], r["dsp"], fmt(r["bram36"]), wh(r["wall_h"])])
        return table(["Task", "Run", "Hidden tests", "Worst slack (ns)", "LUT", "FF", "DSP", "BRAM36", "Wall (h)"], rows, num=(1, 3, 4, 5, 6, 7, 8))
    if name == "eval_table":
        e = d["eval"]; v = e["tool_versions"]
        return table(["Fixed before the first scored run", "Value"], [
            ["Agent under test", f'tag {e["tag"]}, model {e["model"]}, Claude Code {v["claude_code"]}'],
            ["Tools", f'Icarus Verilog {v["icarus"]}, cocotb {v["cocotb"]}, Verilator {v["verilator"]}, and the Vivado release the pre-registration pins (the next evaluation pins Vivado 2026.1)'],
            ["Tasks and runs", f'{e["tasks"]} tasks x {e["runs_per_task"]} runs = {e["runs"]} runs'],
            ["Interval", f'bootstrap over tasks, {e["resamples"]:,} resamples; planned half-width {e["planned_halfwidth"]} points'],
            ["Randomness", f'task order seed {e["seed"]}'],
        ])
    if name == "packs_table":
        us = d["packs"]["units"]
        rows = [[u["unit"], u["skills"], u["bytes"]] for u in us]
        return table(["Layer", "Skills", "Skill bytes"], rows, num=(1, 2))
    if name == "spec_c9":
        e = [x for x in d["examples"] if x["task"] == "c9_median3x3"][0]
        return f'<pre tabindex="0"><code>{html.escape(e["spec"])}</code></pre>'
    if name == "spec_c10":
        e = [x for x in d["examples"] if x["task"] == "c10_dds_sine"][0]
        return f'<pre tabindex="0"><code>{html.escape(e["spec"])}</code></pre>'
    if name == "spec_c14":
        e = [x for x in d["examples"] if x["task"] == "c14_int8_dot_requant"][0]
        return f'<pre tabindex="0"><code>{html.escape(e["spec"])}</code></pre>'
    if name == "c9_gates":
        e = [x for x in d["examples"] if x["task"] == "c9_median3x3"][0]["runs"][0]
        g = e["gates"]
        return table(["Check", "Result"], [[k, v] for k, v in g.items()])
    if name == "c10_runs":
        e = [x for x in d["examples"] if x["task"] == "c10_dds_sine"][0]
        rows = [[r["run"], OUT_TEXT[r["outcome"]], hid(r), r["failure_class"] or "none"] for r in e["runs"]]
        return table(["Run", "Outcome", "Hidden tests", "What went wrong"], rows, num=(0,))
    if name == "t1_rtl":
        return f'<pre tabindex="0"><code>{html.escape(d["board"]["rtl"])}</code></pre>'
    if name == "problems_index":
        import catalogue_pages
        return catalogue_pages.index_body(d["catalogue"])
    if name == "dev_table":
        rows = [[r["task"], r["run"], OUT_TEXT[r["outcome"]], hid(r),
                 "" if r["wns_ns"] is None else f'{r["wns_ns"]:+.3f}', "" if r["lut"] is None else r["lut"]] for r in d["dev"]["runs_list"]]
        return table(["Task", "Run", "Outcome", "Hidden tests", "Worst slack (ns)", "LUT"], rows, num=(1, 4, 5))
    if name == "repo":
        return REPO
    if name == "xpm_figure":
        return xpm_figure(d["flow_notes"]["xpm"])
    if name == "xpm_table":
        x = d["flow_notes"]["xpm"]
        return table(["Measure", "Without the fix", "With xpm_cdc.tcl"], [
            ["report_cdc, xpm_cdc_single row", exc(x["before"]["report_cdc_exception"]["single"]), exc(x["after"]["report_cdc_exception"]["single"])],
            ["report_cdc, xpm_cdc_gray row", exc(x["before"]["report_cdc_exception"]["gray"]), exc(x["after"]["report_cdc_exception"]["gray"])],
            ["clk_a to clk_b setup WNS (ns)", f'{x["before"]["wns_ns"]:+.3f}', f'{x["after"]["wns_ns"]:+.3f}'],
            ["Failing endpoints on that path", x["before"]["failing_endpoints"], x["after"].get("failing_endpoints", "not recorded")],
        ], num=())
    if name == "mutant_table":
        def yn(v):
            return "not covered" if v is None else ("yes" if v else "no")
        rows = [[m["id"], m["what"], "not re-measured" if m["report_cdc"] is None else yn(m["report_cdc"]), yn(m["rig_sim"]), yn(m["gate_sim"]), yn(m["gate"])] for m in d["flow_notes"]["mutants"]]
        return table(["Mutant", "What is wrong", "report_cdc alone flags it", "Rig simulation with injection", "Gate's own injected simulation", "New gate flags it"], rows)
    if name == "tear_table":
        rows = [[("binary counter" if s["bus"] == "binary" else "Gray counter"), "on" if s["extra_cycle"] else "off", s["cycles"], s["torn_cycles"]]
                for s in d["flow_notes"]["tear"]["stats"]]
        return table(["Bus", "Extra cycle", "Cycles simulated", "Cycles with a torn value"], rows, num=(2, 3))
    if name in ("expertise_levels", "expertise_ladder", "expertise_drawers"):
        import expertise_page
        return getattr(expertise_page, name.split("_", 1)[1])(d["expertise"])
    if name == "verification_body":
        import verification_page
        return verification_page.body(d["verification"])
    if name == "verified_body":
        import verified_page
        return verified_page.body(d["verified"])
    if name == "traceability_body":
        import traceability_page
        return traceability_page.body(d["traceability"])
    if name == "separation_summary":
        import separation_page
        return separation_page.summary(d["separation"])
    if name == "separation_section":
        import separation_page
        return separation_page.section(d["separation"])
    if name.startswith("home_"):                                 # brief 417: the home page's sections
        import home
        import pictures
        H = d["home"]
        if name == "home_job":
            return home.job(H, d["journey"], pictures.journey(d["journey"]))
        if name == "home_checking":
            return home.checking(H)
        if name == "home_aims":
            import aims
            return aims.section(d["aims"])
        if name == "home_practices":                             # brief 457
            import practices
            return practices.section(d["practices"])
        if name == "home_going":
            import ideas
            return ideas.going(d["ideas"], d["aims"]["next"])
        return {"home_about": home.about, "home_shown": home.shown, "home_status": home.status, "home_next": home.next_step, "home_team": home.team}[name](H)
    if name == "short_figures":
        import short
        return short.section(d["short"])
    if name == "run_body":
        import runfull
        return runfull.page(d["fullrun"])
    if name == "why_body":
        import why_page
        import separation_page
        import aims
        import gains
        import practices
        return why_page.body(d["why"]["content"], separation_page.summary(d["separation"]), aims.section(d["aims"], long=True) + practices.section(d["practices"], long=True) + gains.section(d["gains"], long=True))
    if name == "questions_body":
        import questions_page
        return questions_page.body(d["questions"]["content"])
    if name in ("navigator_body", "navigator_home"):              # brief 476
        import navigator_page
        return {"navigator_body": navigator_page.body, "navigator_home": navigator_page.home}[name](d["navigator"])
    if name == "ideas_body":
        import ideas
        return ideas.body(d["ideas"])
    if name == "stand_newest":
        import stand_page
        return stand_page.first_measurement(d["stand"]["content"])
    if name == "stand_view":
        import stand_page
        return stand_page.home(d["stand"]["content"])
    if name == "stand_results":
        import stand_page
        import pictures
        return stand_page.results(d["stand"]["content"], pictures.rounds(d["journey"]), pictures.share(d["journey"]))
    if name == "changes_body":
        import changes_page
        return changes_page.body(d["changes"]["content"])
    if name == "story_body":
        import story_page
        return story_page.body(d["story"])
    if name.startswith("agent_") or name.startswith("harness_"):
        return agent_block(name, d)
    if name.startswith("loop_"):
        return loop_block(name, d)
    if name == "exception_figure":
        return exception_figure()
    if name == "blockdesign_index":
        rows = []
        for g in d.get("blockdesigns", {}).get("designs", []):
            b = g.get("build")
            rows.append(f'<li><a href="blockdesign/{html.escape(g["design"])}.html"><code>{html.escape(g["design"])}</code></a>: '
                        f'{html.escape(g["summary"])}' + (f' Built for the {html.escape(g["part"])} with Vivado {html.escape(b["tool"])}.' if b else "") + "</li>")
        return "<ul>" + "".join(rows) + "</ul>" if rows else "<p>None yet.</p>"
    raise KeyError(name)


def agent_block(name, d):
    """agent.html (brief 43): figures from site/agent_page.py, tables from agent_graph.json."""
    import agent_page as ap
    A = dict(d["agent_graph"], vivado=d["board"]["vivado"])
    if name == "agent_arch":
        return ap.both(ap.architecture(A, "wide"), ap.architecture(A, "narrow"))
    if name == "agent_langgraph":
        return ap.both(ap.langgraph(A["graph"], "wide"), ap.langgraph(A["graph"], "narrow"))
    if name == "agent_closure":
        return ap.both(ap.closure_loop(A, "wide"), ap.closure_loop(A, "narrow"))
    if name == "agent_pipeline":
        return ap.both(ap.pipeline(A, "wide"), ap.pipeline(A, "narrow"))
    if name == "agent_live":
        return ap.both(ap.live(A, "wide"), ap.live(A, "narrow"))
    if name == "agent_inner_da":
        return '<div class="agone">' + ap.inner(A, "deepagents") + "</div>"
    if name == "agent_inner_cc":
        return '<div class="agone">' + ap.inner(A, "claude_code") + "</div>"
    if name == "agent_roles":
        prof = A["defaults"]["profiles"]["cvdp"]
        st2 = {s["n"]: s for s in A["stages"]}[2]["tools"]
        rows = [[r["label"], r["what"], ", ".join(r["reads"]), ", ".join(r["writes"])] for r in A["roles"]]
        t = table(["Role", "Job", "May read", "May write"], rows)
        tm = table(["Role", "Default (Deep Agents)", "Claude profile"], [[r["label"], A["defaults"]["model"], prof[r["id"]]["model"]] for r in A["roles"]])
        tl = table(["Role", "Tools in stage 2"], [[r["label"], ", ".join(st2.get(r["id"], []))] for r in A["roles"] if r["id"] in st2])
        return (t + f'<p>By default every role runs on OpenAI <code>{html.escape(A["defaults"]["model"])}</code> through Deep Agents; a second profile '
                'puts each role on an Anthropic Claude model instead.</p>'
                '<details class="more"><summary>Details: the model and the stage-2 tools of each role</summary>' + tm + tl + "</details>")
    if name == "agent_checks":
        cs = A["check_suite"]
        rows = [[c["name"], c["by"], c["kind"], "/".join(c["scopes"]), c["what"], ", ".join(c["rules"])] for c in cs["checks"]]
        return table(["Check", "Decided by", "Kind", "Scopes", "What it runs", "Rules (" + html.escape(cs["standard"]) + ")"], rows)
    if name == "agent_runs":
        names = {"claude_code": "Claude Code", "deepagents": "Deep Agents", "mixed": "mixed"}
        return table(["Runs", "Harness", "Models", "Run records"], [[r["set"], names[r["harness"]], r["models"], r["records"]] for r in A["runs"]], num=(3,))
    if name == "agent_variants":
        out = ['<ul class="variants">']
        for a in A["arms"]:
            out.append(f'<li><div class="vh"><b>{html.escape(a["name"])}</b> <span class="tag run">{html.escape(a["status"])}</span></div>'
                       f'<p>Adds {html.escape(a["adds"])}.</p><div class="vfig">{ap.variant(a)}</div></li>')
        return "".join(out) + "</ul>"
    if name == "harness_layers":
        return ap.both(ap.harness_layers(A, "wide"), ap.harness_layers(A, "narrow"))
    if name == "harness_audit":
        h, s = A["harness"], A["harness"]["settings"]
        mw = "; ".join(m["name"].lstrip("_") for m in h["middleware"])
        return table(["Question", "What the code builds today"], [
            ["Libraries", f'deepagents {A["versions"]["deepagents"]}, LangGraph {A["versions"]["langgraph"]}, langchain-openai {A["versions"]["langchain-openai"]} (pinned)'],
            ["System prompt", "only the project's own: the role's prompt, with no Deep Agents base prompt" if h["system_prompt_only_ours"] else "the project's own plus the library's"],
            ["Tools offered", "the built-in file tools (" + ", ".join(A["inner"]["builtin_tools"]) + ") and the stage's own tools; "
             + ("a to-do tool" if h["todo_tool"] else "no to-do tool") + ", " + ("a sub-agent tool" if h["subagent_tool"] else "no sub-agent tool")],
            ["Middleware", mw],
            ["When old turns are summarised", f'at about {s["summarise_trigger_tokens"]:,} tokens, keeping the last {s["summarise_keep_messages"]} messages: the fixed default, as the model wrapper reports no context size'],
            ["File contents in older turns", f'once there are more than {s["truncate_args_after_messages"]} messages, anything over {s["truncate_args_over_chars"]:,} characters that the model wrote with write_file or edit_file is cut from all but the last {s["truncate_args_keep_messages"]} messages'],
            ["Large tool results", f'the tool layer clips every result at {s["registry_clip_chars"]:,} characters (the full text stays in the build folder), so the library\'s move to a file at {s["evict_tool_result_chars"]:,} characters never happens'],
            ["Prompt caching", "none in effect: the library's caching acts on Anthropic chat models only, and the role agents use OpenRouter models"],
            ["Limits", f'{s["recursion_limit"]["rtl"]} graph steps for the Designer, {s["recursion_limit"]["others"]} for the other roles; a simulation stops after four times its last passing run time plus two minutes, between {s["sim_timeout_s"]["min"]} s and {s["sim_timeout_s"]["max"]:,} s, and after {s["sim_timeout_s"]["default"]:,} s when there is no passing run yet'],
        ])
    if name == "harness_results":
        return ap.both(ap.harness_results(A, "wide"), ap.harness_results(A, "narrow"))
    if name == "harness_arms":
        done = [a for a in A["harness"]["arms"] if a.get("result")]
        todo = [a for a in A["harness"]["arms"] if not a.get("result")]
        t1 = table(["Arm", "Change", "What it does", "Result (round 1)"], [[a["id"], a["name"], a["change"], a["status"]] for a in done])
        t2 = table(["Arm", "Change", "What it does", "Evidence that motivated it"], [[a["id"], a["name"], a["change"], a["evidence"]] for a in todo])
        return t1 + f'<details class="more"><summary>The arms not yet measured</summary>{t2}</details>'

    if name == "harness_fixes":
        out = ['<ul class="fixes">']
        for f in A["harness"]["fixes"]:
            ev = " ".join(f'<a class="evsrc" href="{REPO}/blob/main/{html.escape(x)}">{html.escape(x.split("/")[-1])}</a>' for x in f["files"])
            out.append(f'<li><b>{html.escape(f["name"])}.</b> {html.escape(f["text"])} <span class="evl">Evidence: '
                       f'<a class="evsrc" href="{REPO}/pull/{f["pr"]}">the fix</a> {ev}</span></li>')
        return "".join(out) + "</ul>"
    raise KeyError(name)


def loop_block(name, d):
    """index.html (brief 47): the feedback loop on the bench, the legs and where each label comes from."""
    import loop_page as lp
    L = d["loop"]
    if name == "loop_hero":
        import agent_page as ap
        return ap.both(lp.hero(L, "wide"), lp.hero(L, "narrow"))
    if name == "loop_legs":
        return lp.legs_table(L, REPO)
    if name == "loop_sources":
        return table(["Station", "Label", "Read from"], lp.sources_table(L))
    raise KeyError(name)


def xpm_figure(x):
    """Two-clock probe and the setup slack on the crossing, before and after; all numbers from the data."""
    b, a = x["before"]["wns_ns"], x["after"]["wns_ns"]
    zero, k = 120, 17.0
    xb, xa = zero + b * k, zero + a * k
    return f"""<div class="fig"><svg viewBox="0 0 400 190" role="img" aria-labelledby="xp1t xp1d">
<title id="xp1t">The probe design: two clock domains joined by two XPM crossings</title>
<desc id="xp1d">A clk_a domain with a {x["clk_a_period_ns"]} ns period feeds clk_b, with a {x["clk_b_period_ns"]} ns period, through one xpm_cdc_single and one xpm_cdc_gray.</desc>
<rect class="box" x="6" y="6" width="120" height="178"/><text x="14" y="24">clk_a, {x["clk_a_period_ns"]} ns</text>
<rect class="box" x="274" y="6" width="120" height="178"/><text x="282" y="24">clk_b, {x["clk_b_period_ns"]} ns</text>
<rect class="boxink" x="18" y="52" width="86" height="30"/><text x="26" y="71">source flop</text>
<rect class="boxink" x="18" y="122" width="86" height="30"/><text x="28" y="141">source bus</text>
<rect class="boxink" x="296" y="52" width="76" height="30"/><text x="304" y="71">stage 1, 2</text>
<rect class="boxink" x="296" y="122" width="76" height="30"/><text x="304" y="141">Gray stage</text>
<line class="ink" x1="104" y1="67" x2="296" y2="67"/><path class="ink" d="M290 62 L296 67 L290 72"/>
<line class="ink" x1="104" y1="137" x2="296" y2="137"/><path class="ink" d="M290 132 L296 137 L290 142"/>
<text x="134" y="58">xpm_cdc_single</text><text x="140" y="128">xpm_cdc_gray</text>
</svg></div>
<div class="fig"><svg viewBox="0 0 400 130" role="img" aria-labelledby="xp2t xp2d">
<title id="xp2t">Setup slack on the clk_a to clk_b path, before and after</title>
<desc id="xp2d">Before the fix the worst setup slack is {b:+.3f} ns. After it is {a:+.3f} ns.</desc>
<defs><pattern id="hatchwarn" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="5" stroke="var(--warn)" stroke-width="2"/></pattern></defs>
<line class="rule" x1="{zero}" y1="22" x2="{zero}" y2="118"/>
<text x="6" y="14">worst setup slack, clk_a to clk_b (ns)</text>
<rect class="barneg" x="{xb:.1f}" y="32" width="{zero - xb:.1f}" height="26"/>
<text x="6" y="75">before: {b:+.3f}</text>
<rect class="barpos" x="{zero}" y="82" width="{xa - zero:.1f}" height="26"/>
<text x="{zero + 8}" y="99" class="inv">after: {a:+.3f}</text>
</svg></div>"""


def exception_figure():
    """A timing path with and without an over-broad false path (schematic, no measured values)."""
    def panel(covered, ident):
        path = '<rect class="boxink" x="14" y="36" width="64" height="30"/><text x="22" y="55">launch</text>' \
               '<rect class="box" x="132" y="36" width="116" height="30"/><text x="146" y="55">logic, too slow</text>' \
               '<rect class="boxink" x="302" y="36" width="64" height="30"/><text x="308" y="55">capture</text>' \
               '<line class="ink" x1="78" y1="51" x2="132" y2="51"/><line class="ink" x1="248" y1="51" x2="302" y2="51"/>'
        if covered:
            cover = '<rect class="dash" x="6" y="26" width="368" height="50"/><text x="10" y="92">set_false_path covers this path</text>' \
                    '<text x="10" y="112">timing report: path not timed, no violation listed</text>'
        else:
            cover = '<text x="10" y="92">no exception on this path</text>' \
                    '<text x="10" y="112">timing report: negative slack, violation listed</text>'
        label = "With a blanket false path" if covered else "Without an exception"
        return f'<div class="fig"><svg viewBox="0 0 400 124" role="img" aria-label="{label}: a path that fails setup" ><text x="6" y="16" class="big">{label}</text>{path}{cover}</svg></div>'
    return '<div class="cols">' + panel(False, "a") + panel(True, "b") + "</div>"


def render_template(text, d):
    import worked
    text = text.replace("{{TRACE_HREF}}", worked.TRACE_HREF)       # brief 116's page: one place to fix at merge (worked.py)
    text = text.replace('<div class="tablewrap"><table>', '<div class="tablewrap" tabindex="0"><table>')
    text = re.sub(r"\{\{!(\w+)\}\}", lambda m: block(m.group(1), d), text)
    return re.sub(r"\{\{([\w.]+)\}\}", lambda m: html.escape(fmt(lookup(d, m.group(1)))), text)


NAV_GROUPS = [   # brief 237: one header nav, the pages in four groups (file names; labels come from PAGES)
    ("What it is", ["why.html", "agent.html", "navigator.html", "story.html", "changes.html", "ideas.html"]),
    ("How it works", ["how.html", "verification.html", "verified.html", "flow-notes.html", "expertise.html", "inspect.html"]),
    ("Evidence", ["results.html", "evaluation.html", "questions.html", "traceability.html", "problems.html"]),
    ("Examples", ["run.html", "worked-example.html", "examples.html", "showcase.html"]),
]


def _trace_summary(rest):
    """A design's drawer on the traceability page shows the verdict line of its verification record under the design name."""
    m = re.search(r"<p><b>(.*?)</b>", rest, re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))) if m else ""
    lab = t.split(":")[0].rstrip(".")                         # the label; what it lists is inside (brief 414)
    return lab + (": the reasons are inside." if ":" in t else ".") if lab else ""


# brief 237: the pages whose sections become drawers (site/drawers.py): (only) which headings are drawn as drawers
DRAWERS = {      # no drawer is open on load, on any page (brief 414; site/reader_check.py)
    "agent.html": {},
    "story.html": {"keep": {"outcomes"}},
    "verification.html": {"keep": {"caught"}},
    "evaluation.html": {},
    "examples.html": {"keep": {"runs"}},
    "inspect.html": {},
    "problems.html": {"only": {"held-out", "made"}, "controls": False},
    "flow-notes.html": {"articles": True},
    "verified.html": {},
    "traceability.html": {"summary_of": _trace_summary, "keep": {"designs"}},
    "how.html": {"keep": {"a-real-run-step-by-step"}},
    "worked-example.html": {"keep": {"evidence"}},
    "index.html": {"only": {"premise", "hard", "agentic", "author"}, "teasers": False, "controls": False},
    "changes.html": {"no_teaser": {"index"}},
}


def nav_html(prefix, cur):
    label = {p[0]: p[1] for p in PAGES}
    assert sorted(f for _, g in NAV_GROUPS for f in g) == sorted(f for f in label if f != "index.html"), "every page is in one nav group"
    out = []
    for i, (name, files) in enumerate(NAV_GROUPS):
        links = "".join(f'<a href="{prefix}{f}"{" aria-current=\"page\"" if f == cur else ""}>{html.escape(label[f])}</a>' +
                        "".join(f'<a class="sub" href="{prefix}{h}">{html.escape(w)}</a>' for a, h, w in NAV_SUB if a == f) for f in files)
        here = ' class="navgroup has-current"' if cur in files else ' class="navgroup"'
        out.append(f'<details{here}><summary>{html.escape(name)}</summary><div class="navmenu">{links}</div></details>')
    return "".join(out)


def layout(fname, title, desc, body, keys, d, css, js, prefix="", current=None, pager=None):
    cur = current or fname
    nav = nav_html(prefix, cur)
    scripts = "".join(f'<script type="application/json" data-key="{k}">{json.dumps(d[k], separators=(",", ":")).replace("</", "<\\/")}</script>'
                      for k in keys if k in d)
    if pager is None:
        idx = [p[0] for p in PAGES].index(fname)
        prev = PAGES[idx - 1] if idx else None
        nxt = PAGES[idx + 1] if idx + 1 < len(PAGES) else None
        pager = '<div class="pager">' + (f'<a href="{prev[0]}">&larr; {html.escape(prev[1])}</a>' if prev else "<span></span>") + \
                (f'<a href="{nxt[0]}">{html.escape(nxt[1])} &rarr;</a>' if nxt else "<span></span>") + "</div>"
    full = title if fname == "index.html" else f"{title} | FPGA Force"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{html.escape(full)}</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="color-scheme" content="light dark">
<link rel="icon" href="{prefix}favicon.svg" type="image/svg+xml" sizes="any">
<link rel="icon" href="{prefix}icons/icon-32.png" type="image/png" sizes="32x32">
<link rel="icon" href="{prefix}icons/icon-16.png" type="image/png" sizes="16x16">
<link rel="apple-touch-icon" href="{prefix}icons/apple-touch-icon.png">
<meta property="og:title" content="{html.escape(full)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="website">
<meta property="og:image" content="{SITE_URL}/icons/og-card.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<style>{css}</style>
</head>
<body>
<a class="visually-hidden" href="#main">Skip to content</a>
<header class="bar"><div class="wrap"><a class="brand" href="{prefix}index.html">{logo.inline_svg()}<span>FPGA Force</span></a><nav aria-label="Pages">{nav}</nav><button id="theme" type="button" aria-label="Switch to dark theme">Dark</button></div></header>
<main id="main" class="wrap">
{body}
{pager}
</main>
<footer><div class="wrap"><p>Designed by Brendan Lynskey. Code and results: <a href="{REPO}">{REPO.split('//')[1]}</a> (all rights reserved; source visible for review, see LICENSE). Every number on these pages is read from a committed result file; development results are labelled as such and are not the held-out score.</p></div></footer>
{scripts}
<script>{js}</script>
</body>
</html>
"""


def visible_numbers(page: str):
    t = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", page)
    t = re.sub(r"(?s)<head>.*?</head>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    return re.findall(r"(?<![\w.])[+-]?\d[\d,]*(?:\.\d+)?", t)


def data_tokens(d):
    toks = set()
    def walk(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            toks.update({fmt(v), str(v), f"{v:,}" if isinstance(v, int) else str(v), f"{v:+.3f}", f"{v:.2f}", f"{v:.1f}", f"{abs(v):g}"})
        elif isinstance(v, str):
            toks.update(re.findall(r"\d[\d,]*(?:\.\d+)?", v))
        elif isinstance(v, list):
            for x in v: walk(x)
        elif isinstance(v, dict):
            for x in v.values(): walk(x)
    walk(d)
    return toks


def allow_tokens():
    out = set()
    for line in (HERE / "numbers_allow.txt").read_text().splitlines():
        line = line.split("#")[0].strip()
        if line:
            out.update(line.split())
    return out


def task_order(d):
    C = d["catalogue"]
    doms = list(C["domains"])
    return sorted(C["tasks"], key=lambda r: (doms.index(r["domain"]), r["set"] != "v1", r["id"]))


def build(outdir: Path, d, check_numbers=True):
    """Pages {relative path: html}. Number check per page: the shared data (without the per-task files) plus, on a task
    page, that task's own data file only; so a number on one task page must come from that task's committed files."""
    import catalogue_pages
    import traceability_page
    css = (SRC / "site.css").read_text()
    js = (SRC / "app.js").read_text()
    # the showcase projects' own text never enters the number check (it would vouch for its own numbers); the showcase
    # pages are checked against the shared data plus each project's resolved values and hero data
    shared = {k: v for k, v in d.items() if k not in ("tasks", "showcase", "story", "verification", "traceability", "why", "verified", "changes", "stand", "questions", "journey", "gains", "home", "fullrun", "aims", "short", "practices", "ideas", "navigator")}
    sc_values = {P["id"]: {"values": P["values"], "hero": P["hero"]["data"]}
                 for P in d.get("showcase", {}).get("projects", []) if P["status"] == "published"}
    if "catalogue" in d:
        shared["catalogue_index"] = {"domains": d["catalogue"]["domains"]}
    pages, page_data = {}, {}
    for fname, label, title, desc, keys in PAGES:
        body = render_template((SRC / fname).read_text(), d)
        if fname in DRAWERS:
            import drawers
            cfg = dict(DRAWERS[fname])
            body = drawers.articles(body) if cfg.pop("articles", False) else drawers.sectionize(body, **cfg)
        pages[fname] = layout(fname, title, desc, body, keys, shared, css, js)
        page_data[fname] = ({"shared": shared, "showcase_values": sc_values} if fname == "showcase.html"
                            else {"shared": shared, "story": d["story"]["check"]} if fname == "story.html"
                            else {"shared": shared, "verification": d["verification"]["check"]} if fname == "verification.html"
                            else {"shared": shared, "traceability": d["traceability"]["check"], "totals": traceability_page.state_totals(d["traceability"]["content"]["designs"])} if fname == "traceability.html"
                            else {"shared": shared, "why": d["why"]["check"], "gains": d["gains"], "aims": d["aims"]} if fname == "why.html"
                            else {"shared": shared, "run": d["fullrun"]} if fname == "run.html"
                            else {"shared": shared, "ideas": d["ideas"]} if fname == "ideas.html"
                            else {"shared": shared, "questions": d["questions"]["check"]} if fname == "questions.html"
                            else {"shared": shared, "changes": d["changes"]["check"]} if fname == "changes.html"
                            else {"shared": shared, "stand": d["stand"]["check"], "held": d["stand"]["content"]["set333"]["text"]["held"], "journey": d["journey"], **({"short": [d["short"]["values"], d["short"]["built"]["values"]]} if fname == "results.html" else {})} if fname in ("index.html", "results.html", "evaluation.html") and "stand" in d
                            else {"shared": shared, "verified": d["verified"]["check"]} if fname == "verified.html" else shared)
    if "catalogue" in d:
        order = task_order(d)
        for i, r in enumerate(order):
            T = d["tasks"][r["id"]]
            prev = order[i - 1] if i else None
            nxt = order[i + 1] if i + 1 < len(order) else None
            body = catalogue_pages.task_body(T, d["catalogue"], prev, nxt)
            pd = dict(shared); pd["trace"] = T["trace"]
            desc = f'{T["heading"]}: the spec, hidden tests, reference RTL, mutants and golden model of benchmark task {T["id"]}.'
            fn = f'problems/{T["id"]}.html'
            pages[fn] = layout("problems.html", T["heading"], desc, body, ["trace"], pd, css, js, prefix="../", current="problems.html",
                               pager='<div class="pager"><a href="../problems.html">&larr; All problems</a><span></span></div>')
            page_data[fn] = {"shared": {k: v for k, v in shared.items() if k != "catalogue_index"}, "task": T}
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from flow.blockdesign import viewer as bdviewer        # one page per block design, drawn by the viewer
    for g in d.get("blockdesigns", {}).get("designs", []):
        fn = f'blockdesign/{g["design"]}.html'
        pd = dict(shared); pd["bd_graph"] = g
        body = (f'<p class="eyebrow">Block design</p><h1>{html.escape(g["design"])}</h1><p>Built by a general coding agent, not by FPGA Force\'s own agent.</p>' + bdviewer.body(g, "bd_graph"))
        desc = f'The block design {g["design"]}: {g["summary"]} Its blocks, buses, clock domains, crossings and address map, drawn from the design file.'
        pages[fn] = layout("how.html", f'Block design {g["design"]}', desc, body, ["bd_graph"], pd, css, js, prefix="../", current="how.html",
                           pager='<div class="pager"><a href="../how.html#block-designs">&larr; How it works</a><span></span></div>')
        page_data[fn] = {"shared": shared, "graph": g}
    import showcase
    for P in [p for p in d.get("showcase", {}).get("projects", []) if p["status"] == "published"]:
        fn = f'showcase/{P["id"]}.html'
        pd = dict(shared); pd["showcase_hero"] = P["hero"]["data"]
        pages[fn] = layout("showcase.html", P["title"], P["description"], showcase.page_body(P), ["showcase_hero"], pd, css, js,
                           prefix="../", current="showcase.html",
                           pager='<div class="pager"><a href="../showcase.html">&larr; All showcase projects</a><span></span></div>')
        page_data[fn] = {"shared": shared, "values": P["values"], "hero": P["hero"]["data"],   # not the project's own text (that would make the check circular)
                         "table": (P["story"].get("table") or {}).get("rows")}
    bad = []
    if check_numbers:
        allow = allow_tokens()
        cache = {}
        for fname, page in pages.items():
            key = fname if fname.startswith(("problems/", "showcase/", "blockdesign/")) or fname in ("showcase.html", "story.html", "verification.html", "traceability.html", "why.html", "verified.html", "changes.html", "questions.html", "run.html", "ideas.html") or (fname in ("index.html", "results.html", "evaluation.html") and "stand" in d) else "_shared"
            if key not in cache:
                cache[key] = data_tokens(page_data[fname]) | allow
            ok = cache[key]
            for tok in visible_numbers(page):
                t = tok.lstrip("+-") if tok[0] in "+-" else tok
                if tok not in ok and t not in ok and tok.rstrip(",") not in ok:
                    bad.append((fname, tok))
    # a {name} placeholder left in a page is a field whose placeholders were never filled (brief 50A review): always an error
    for fname, page in pages.items():
        if not (fname == "showcase.html" or fname.startswith("showcase/")):
            continue                       # only showcase text has placeholders; other pages show HDL such as {y}
        for tok in leftover_placeholders(page):
            bad.append((fname, tok))
    return pages, bad


def leftover_placeholders(page: str) -> list[str]:
    """``{name}`` tokens in a page's visible text or attributes (scripts and styles are left out)."""
    t = re.sub(r"(?s)<(script|style|pre|code)\b.*?</\1>", " ", page)
    t = re.sub(r"(?s)<head>.*?</head>", " ", t)
    # any short brace group: {name}, {runs.x}, { runs }, {{runs}} (review of brief 50A)
    return re.findall(r"\{[^{}<>\n]{1,40}\}", html.unescape(t))


def crawl_files(pages) -> dict:
    """robots.txt, sitemap.xml and the page for an unknown address (brief 409). Addresses are the clean ones the host serves."""
    urls = sorted(SITE_URL + "/" + ("" if p == "index.html" else p.removesuffix(".html")) for p in pages)
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + "".join(f"<url><loc>{u}</loc></url>\n" for u in urls) + "</urlset>\n")
    missing = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
               '<meta name="color-scheme" content="light dark">\n<title>Page not found | FPGA Force</title>\n'
               '<style>body{font:1rem/1.6 system-ui,sans-serif;max-width:34rem;margin:4rem auto;padding:0 1rem}</style>\n</head>\n<body>\n'
               '<main>\n<h1>Page not found</h1>\n<p>There is no page at this address.</p>\n<p><a href="/">The FPGA Force home page</a></p>\n</main>\n</body>\n</html>\n')
    return {"robots.txt": f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n".encode(), "sitemap.xml": sitemap.encode(), "404.html": missing.encode()}


def static_files(d, pages=()):
    """Binary and download files written beside the pages: the code of each development task, for its Download links."""
    out = {"favicon.svg": (SRC / "favicon.svg").read_bytes(),
           **{f"icons/{p.name}": p.read_bytes() for p in sorted((SRC / "icons").glob("*.png"))}, **{f"navigator/{p.name}": p.read_bytes() for p in sorted((SRC / "navigator").glob("*.png"))}, "t1_on_nexys_a7.jpg": (ROOT / "docs/img/t1_on_nexys_a7.jpg").read_bytes(),
           "vercel.json": b'{"cleanUrls": true, "trailingSlash": false}\n', **crawl_files(pages)}
    for tid, T in d.get("tasks", {}).items():
        for grp in T["files"].values():
            for f in grp:
                out[f"problems/{tid}/{f['name']}"] = (ROOT / f["path"]).read_bytes()
    return out


def main():
    args = sys.argv[1:]
    fixture = Path(args[args.index("--fixture") + 1]) if "--fixture" in args else None
    out = Path(args[args.index("--out") + 1]) if "--out" in args else HERE / "public"
    d = load_data(fixture)
    if "--showcase-fixture" in args:      # preview a showcase page from a fixture folder (tests only; never copied to site/data)
        import showcase
        d["showcase"] = showcase.build(Path(args[args.index("--showcase-fixture") + 1]), allow_fixtures=True)
    pages, bad = build(out, d)
    if bad:
        print("numbers not found in site/data (add to the data, or to numbers_allow.txt with a reason), or {placeholders} left unfilled:")
        for b in sorted(set(bad)):
            print("  ", b)
        sys.exit(1)
    static = static_files(d, pages)
    if "--check" in args:
        stale = [f for f, p in pages.items() if not (out / f).exists() or (out / f).read_text() != p]
        stale += [f for f, b in static.items() if not (out / f).exists() or (out / f).read_bytes() != b]
        known = set(pages) | set(static)
        extra = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and p.relative_to(out).as_posix() not in known]
        # a block design with a build record that is not on its page: the record was made for another graph
        # (flow/blockdesign/viewer.py merges a build only when graph_sha256 matches), so re-annotate after regenerating
        lost = [g["design"] for g in d.get("blockdesigns", {}).get("designs", [])
                if (ROOT / "results" / "blockdesign" / g["design"] / "build.json").is_file() and not g.get("build")]
        if lost:
            print("block designs whose build record does not match the graph (run flow.blockdesign annotate):", lost)
        if stale or extra or lost:
            print("stale:", stale, "unexpected:", extra)
            sys.exit(1)
        import reader_check                                    # brief 414: closed drawers, no counting phrases, a short home page
        unread = reader_check.problems(pages)
        if unread:
            print("reader rules (site/reader_check.py):", *unread, sep="\n  ")
            sys.exit(1)
        import credits as who                                   # brief 414: a design the agent did not build is credited where it is used
        uncredited = who.problems(pages)
        if uncredited:
            print("credits (site/credits.py):", *uncredited, sep="\n  ")
            sys.exit(1)
        print("ok:", len(pages), "pages, numbers all in data")
        return
    out.mkdir(parents=True, exist_ok=True)
    for f, p in pages.items():
        (out / f).parent.mkdir(parents=True, exist_ok=True)
        (out / f).write_text(p)
    for f, b in static.items():
        (out / f).parent.mkdir(parents=True, exist_ok=True)
        (out / f).write_bytes(b)
    print("wrote", len(pages), "pages to", out)


if __name__ == "__main__":
    main()
