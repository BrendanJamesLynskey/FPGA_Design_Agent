"use strict";
(function () {
  var PAGES = [["request", "Your request"], ["result", "Result"], ["project", "Project"], ["timing", "Timing"], ["runs", "Runs"], ["live", "Live"], ["start", "Start"], ["permissions", "Permissions"], ["examples", "Examples"], ["board", "Board"], ["measure", "Measurements"], ["trace", "Traceability"], ["health", "Health"], ["models", "Models"]];
  var main = document.getElementById("main");
  var state = { theme: "dark", scope: {}, request: "", project: null, measureTab: "eye", capA: null, capB: null, session: 0, lastFocus: null };

  /* ---------- helpers ---------- */
  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "class") el.className = v;
      else if (k === "on") Object.keys(v).forEach(function (e) { el.addEventListener(e, v[e]); });
      else if (k === "text") el.textContent = v;
      else el.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) add(el, arguments[i]);
    return el;
  }
  function add(el, c) {
    if (c === null || c === undefined || c === false) return;
    if (Array.isArray(c)) c.forEach(function (x) { add(el, x); });
    else el.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c);
  }
  var NS = "http://www.w3.org/2000/svg";
  function s(tag, attrs) {
    var el = document.createElementNS(NS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { if (attrs[k] !== null && attrs[k] !== undefined) el.setAttribute(k, attrs[k]); });
    for (var i = 2; i < arguments.length; i++) { var c = arguments[i]; if (c !== null && c !== undefined && c !== false) el.appendChild(typeof c === "object" ? c : document.createTextNode(String(c))); }
    return el;
  }
  function api(path) {
    return fetch(path, { credentials: "same-origin" }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || r.statusText); return j; }, function () { throw new Error(r.status + " " + r.statusText); });
    });
  }
  var navValue = null;
  function post(path, body) {
    var tok = navValue ? Promise.resolve(navValue) : api("/api/session").then(function (j) { navValue = j.nav_value; return navValue; });
    return tok.then(function (t) {
      return fetch(path, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-Navigator-Token": t }, body: JSON.stringify(body || {}) }).then(function (r) { return r.json(); });
    });
  }
  var timers = [];
  function every(ms, fn) { var id = setInterval(fn, ms); timers.push(id); }
  function clearTimers() { timers.forEach(clearInterval); timers = []; }
  function num(x, d) { return x === null || x === undefined ? "not recorded" : (typeof x === "number" ? (d === undefined ? String(x) : x.toFixed(d)) : String(x)); }
  function short(x, n) { return x ? String(x).slice(0, n || 12) : ""; }
  function fmtBER(x) { if (x === null || x === undefined) return "-"; var e = Math.floor(Math.log10(x)); return (x / Math.pow(10, e)).toFixed(1) + "e" + e; }
  function srcLine(src, label) {
    if (!src) return h("p", { class: "src" }, (label || "source") + ": not recorded");
    return h("p", { class: "src" }, (label || "source") + ": ",
      h("button", { type: "button", on: { click: function () { openRecord(src.file); } }, "aria-label": "Show record " + src.file }, src.file),
      " ", src.date ? "(" + src.date + (src.date_from === "recorded" ? ", recorded in the file" : ", file date") + ")" : "", src.key ? " key " + src.key : "");
  }
  function loading(msg) { return h("p", { class: "mute" }, msg || "Loading"); }
  function fail(e) { return h("div", { class: "banner" }, h("strong", null, "Could not load. "), e.message || String(e)); }
  function table(head, rows, opts) {
    opts = opts || {};
    var t = h("table", { role: "table" }, h("thead", null, h("tr", { role: "row" }, head.map(function (c, i) { return h("th", { role: "columnheader", class: (opts.num || []).indexOf(i) >= 0 ? "num" : null }, c); }))),
      h("tbody", null, rows.map(function (r) {
        var cells = r.cells || r;
        var tr = h("tr", { role: "row", class: r.onclick ? "click" : null, tabindex: r.onclick ? "0" : null, on: r.onclick ? { click: r.onclick, keydown: function (e) { if (e.key === "Enter") r.onclick(); } } : null },
          cells.map(function (c, i) { return h("td", { class: (opts.num || []).indexOf(i) >= 0 ? "num" : null, "data-label": head[i] || null, role: "cell" }, c); }));
        return tr;
      })));
    return h("div", { class: "scroll" }, t);
  }
  function stat(status) { return h("span", { class: "st " + status }, /^not-/.test(status) ? status.replace("-", " ").toUpperCase() : status.toUpperCase()); }

  /* ---------- drawer ---------- */
  var drawer = document.getElementById("drawer"), scrim = document.getElementById("scrim");
  function openDrawer(title, body) {
    state.lastFocus = document.activeElement;
    document.getElementById("drawer-title").textContent = title;
    var b = document.getElementById("drawer-body"); b.textContent = ""; add(b, body);
    drawer.hidden = false; scrim.hidden = false;
    document.getElementById("drawer-close").focus();
  }
  function closeDrawer() { drawer.hidden = true; scrim.hidden = true; if (state.lastFocus && state.lastFocus.focus) state.lastFocus.focus(); }
  document.getElementById("drawer-close").addEventListener("click", closeDrawer);
  scrim.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !drawer.hidden) closeDrawer(); });
  function openRecord(file) {
    openDrawer(file, loading());
    api("/api/record?file=" + encodeURIComponent(file)).then(function (r) {
      var b = document.getElementById("drawer-body"); b.textContent = "";
      add(b, [h("p", { class: "src" }, r.date ? "committed or modified " + r.date + ", " + r.bytes + " bytes" : r.bytes + " bytes"),
        h("pre", { class: "cmd" }, r.lines.join("\n")), r.lines.length >= 6000 ? h("p", { class: "mute" }, "Shown up to line 6000.") : null]);
    }, function (e) { var b = document.getElementById("drawer-body"); b.textContent = ""; add(b, fail(e)); });
  }

  /* ---------- project ---------- */
  var TRUST = ["none", "documented", "verified", "built"];
  function meter(t) { var n = TRUST.indexOf(t); return h("span", { class: "meter", title: "trust: " + t }, [1, 2, 3].map(function (k) { return h("i", { class: k <= n ? "on" : null }); })); }
  function pageProject() {
    var root = h("div", null, h("h1", null, "Project"), loading());
    main.textContent = ""; main.appendChild(root);
    api("/api/projects").then(function (pl) {
      var projects = pl.projects;
      if (!projects.length) { root.textContent = ""; add(root, [h("h1", null, "Project"), h("p", null, "No design in this repository has a project.yaml, so there is no managed project to show. A design gets one with `flow`'s converter (agent.core.managed.from_design).")]); return; }
      if (!state.project || !projects.some(function (p) { return p.name === state.project; })) state.project = projects[0].name;
      loadProject(root, projects);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Project"), fail(e)]); });
  }
  function loadProject(root, projects) {
    api("/api/project?name=" + encodeURIComponent(state.project)).then(function (d) {
      var comps = d.components, sel = state.scope[state.project] || (state.scope[state.project] = []);
      var cmdBox = h("pre", { class: "cmd", id: "cmd" }), res = h("div", { class: "panel", "aria-live": "polite" });
      function refreshScope() {
        var q = "/api/scope?project=" + encodeURIComponent(state.project) + "&components=" + encodeURIComponent(sel.join(",")) + "&request=" + encodeURIComponent(state.request);
        api(q).then(function (r) {
          cmdBox.textContent = r.command.map(function (a) { return /[\s<>]/.test(a) ? "\"" + a + "\"" : a; }).join(" ");
          res.textContent = "";
          if (r.cannot_resume) add(res, h("div", { class: "banner" }, h("strong", null, "This command would be refused. "), r.cannot_resume + "."));
          if (r.ask) add(res, [h("h3", null, "The agent would ask"), h("p", null, r.ask)]);
          else add(res, [h("h3", null, "What this scope allows"),
            h("dl", null, h("dt", null, "may edit"), h("dd", null, (r.will_touch || []).join(", ") || "nothing"),
              h("dt", null, "read only (frozen)"), h("dd", null, (r.read_only || []).join(", ") || "none"),
              h("dt", null, "owned, out of scope"), h("dd", null, (r.not_in_scope_owned || []).join(", ") || "none"),
              h("dt", null, "scope source"), h("dd", null, r.source === "default" ? "default: every owned component (no component picked)" : r.source))]);
          (r.notes || []).forEach(function (n) { add(res, h("p", { class: "mute" }, n)); });
        }, function (e) { res.textContent = ""; add(res, fail(e)); });
      }
      function nodeEl(n) {
        var c = comps[n.name];
        var cb = h("input", { type: "checkbox", disabled: !c.selectable, checked: sel.indexOf(c.name) >= 0, title: c.selectable ? "add to the scope" : c.not_selectable_why, "aria-label": "Include " + c.name + " in the scope",
          on: { change: function () { var i = sel.indexOf(c.name); if (this.checked && i < 0) sel.push(c.name); if (!this.checked && i >= 0) sel.splice(i, 1); li.firstChild.classList.toggle("selected", this.checked); refreshScope(); } } });
        var box = h("div", { class: "node " + c.ownership + (sel.indexOf(c.name) >= 0 ? " selected" : "") }, cb,
          h("button", { type: "button", class: "name", on: { click: function () { openComponent(d, c); } } }, c.name),
          h("span", { class: "tag strong" }, c.ownership), h("span", { class: "tag" }, c.level.replace("_", " ")),
          h("span", { class: "tag" }, meter(c.trust), c.trust),
          h("span", { class: "mute mono" }, (c.module || "") + (c.instance ? "  " + c.instance : "")));
        var li = h("li", null, box);
        if (n.children.length) li.appendChild(h("ul", null, n.children.map(nodeEl)));
        return li;
      }
      root.textContent = "";
      add(root, [
        h("h1", null, d.project.name),
        h("p", { class: "mute" }, "top module ", h("code", null, d.project.top), "; a file in no component is ", h("strong", null, d.project.unclaimed), ". This page only builds the command; the Start page starts a run with the same guards as the command line."),
        projects.length > 1 ? h("div", { class: "toolbar" }, h("label", null, "Project ", h("select", { on: { change: function () { state.project = this.value; loadProject(root, projects); } } },
          projects.map(function (p) { return h("option", { value: p.name, selected: p.name === state.project }, p.name); })))) : null,
        srcLine(d.source, "manifest"),
        h("div", { class: "legend", "aria-label": "Legend" },
          ["owned", "frozen", "excluded"].map(function (k) { return h("span", { title: d.legend.ownership[k] }, h("i", { class: "sw " + k }), k + ": " + d.legend.ownership[k]); })),
        h("p", { class: "mute" }, "Level is the form the component arrives in. Trust is computed from its evidence, never declared: ", meter("none"), "none, ", meter("documented"), "documented, ", meter("verified"), "verified, ", meter("built"), "built."),
        h("div", { class: "cols" },
          h("div", null, h("h2", null, "Hierarchy"), h("ul", { class: "tree" }, d.tree.map(nodeEl)),
            h("p", { class: "mute" }, "Tick the components a request may touch. Frozen and excluded components cannot be ticked. Click a name for its drawer.")),
          h("div", null, h("h2", null, "Scope"),
            h("label", null, "Change request (optional) ", h("input", { type: "text", class: "fullw", placeholder: "e.g. shorten the verdict latency", value: state.request, on: { input: function () { state.request = this.value; clearTimeout(state.t); state.t = setTimeout(refreshScope, 250); } } })),
            h("h3", { class: "mt" }, "The command"), cmdBox,
            h("button", { type: "button", on: { click: function (e) { var b = e.target; navigator.clipboard && navigator.clipboard.writeText(cmdBox.textContent).then(function () { b.textContent = "Copied"; setTimeout(function () { b.textContent = "Copy command"; }, 1500); }, function () { b.textContent = "Copy failed: select it by hand"; }); } } }, "Copy command"),
            h("p", { class: "mute" }, "Run it in a terminal. The agent resolves the scope itself; this page does not start it."), res))]);
      refreshScope();
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Project"), fail(e)]); });
  }
  function openComponent(d, c) {
    var ev = c.evidence.map(function (e) { return [h("button", { type: "button", class: "name", disabled: !e.exists, on: { click: function () { openRecord(e.file); } } }, e.file), e.what, e.exists ? (e.date || "") : "missing"]; });
    openDrawer(c.name, [
      h("p", null, h("span", { class: "tag strong" }, c.ownership), " ", h("span", { class: "tag" }, c.level.replace("_", " ")), " ", h("span", { class: "tag" }, meter(c.trust), c.trust)),
      c.description ? h("p", null, c.description) : null,
      h("p", { class: "mute" }, d.legend.ownership[c.ownership] + "."),
      h("h3", null, "Trust: " + c.trust), c.why_not_higher.length ? h("ul", null, c.why_not_higher.map(function (w) { return h("li", null, w); })) : h("p", null, "Every condition for this label is met on the current content."),
      h("h3", { class: "mt2" }, "Interface contract"),
      c.interface.ports.length ? table(["port", "dir", "width"], c.interface.ports.map(function (p) { return [p.name, p.dir, String(p.width === undefined ? 1 : p.width)]; }), { num: [2] }) : h("p", { class: "mute" }, "No contract is declared, so a change to this component's ports is not checked against one."),
      c.interface.clocks.length ? h("p", null, "clocks: ", h("code", null, JSON.stringify(c.interface.clocks))) : null,
      c.interface.resets.length ? h("p", null, "resets: ", h("code", null, JSON.stringify(c.interface.resets))) : null,
      c.interface.timing_budgets.length ? table(["budget", "dir", "max ns"], c.interface.timing_budgets.map(function (b) { return [b.name, b.dir, String(b.max_ns)]; }), { num: [2] }) : null,
      h("h3", { class: "mt2" }, "Provenance"),
      Object.keys(c.provenance).length ? h("dl", null, Object.keys(c.provenance).map(function (k) { return [h("dt", null, k), h("dd", { class: "mono" }, String(c.provenance[k]))]; }))
        : h("p", { class: "mute" }, "None recorded."),
      c.placement ? h("p", null, "placement: ", h("code", null, JSON.stringify(c.placement))) : null,
      h("h3", { class: "mt2" }, "Where it lives"),
      h("dl", null, h("dt", null, "paths"), h("dd", { class: "mono" }, c.paths.join(", ")), h("dt", null, "instance"), h("dd", { class: "mono" }, c.instance || "(top)"), h("dt", null, "build sources"), h("dd", { class: "mono" }, c.build_sources.join(", ") || "none")),
      c.approved_contract_change ? h("p", { class: "banner" }, "The owner has approved a change to this contract.") : null,
      h("h3", { class: "mt2" }, "Evidence files"),
      ev.length ? table(["file", "what", "date"], ev) : h("p", { class: "mute" }, "none")
    ]);
  }

  /* ---------- timing ---------- */
  function chainChart(L) {
    var W = 1100, padL = 20, padR = 20, barY = 52, barH = 38, total = Math.max(L.total_clocks, 1);
    var x = function (c) { return padL + (c / total) * (W - padL - padR); };
    var svg = s("svg", { viewBox: "0 0 " + W + " 150", role: "img", "aria-label": "Latency chain: " + L.total_clocks + " clocks, " + L.total_ns + " ns" },
      s("defs", null,
        s("pattern", { id: "p-rx", width: 6, height: 6, patternUnits: "userSpaceOnUse" }, s("rect", { width: 6, height: 6, fill: "var(--fill3)" }), s("path", { d: "M0 6L6 0", stroke: "var(--rule2)" })),
        s("pattern", { id: "p-cdc", width: 6, height: 6, patternUnits: "userSpaceOnUse" }, s("rect", { width: 6, height: 6, fill: "var(--bg)" }), s("path", { d: "M0 0L6 6M0 6L6 0", stroke: "var(--ink)", "stroke-width": 1 }))));
    var fillFor = function (d) { return d === "rx" ? "url(#p-rx)" : d.indexOf("->") >= 0 ? "url(#p-cdc)" : d === "tx" ? "var(--fill2)" : "var(--bg)"; };
    var tick = Math.max(1, Math.round(total / 13));
    for (var c = 0; c <= total; c += tick) {
      svg.appendChild(s("line", { x1: x(c), x2: x(c), y1: 28, y2: barY, class: "gr" }));
      svg.appendChild(s("text", { x: x(c), y: 16, "text-anchor": "middle" }, c + " clk"));
      svg.appendChild(s("text", { x: x(c), y: 27, "text-anchor": "middle", class: "m" }, (c * L.period_ns).toFixed(0) + " ns"));
    }
    var prev = 0, labels = 0;
    L.stages.forEach(function (st) {
      var c0 = prev, c1 = prev + (st.clocks || 0); prev = c1;
      var g = s("g", null, s("title", null, st.id + ": " + (st.clocks === null ? "?" : st.clocks) + " clocks, " + num(st.ns) + " ns, domain " + st.domain));
      if (st.clocks > 0) g.appendChild(s("rect", { x: x(c0) + 0.5, y: barY, width: Math.max(1, x(c1) - x(c0) - 1), height: barH, fill: fillFor(st.domain), stroke: st.timing_critical ? "var(--ink)" : "var(--rule2)", "stroke-width": st.timing_critical ? 3 : 1 }));
      else g.appendChild(s("line", { x1: x(c0), x2: x(c0), y1: barY - 4, y2: barY + barH + 4, stroke: "var(--ink)", "stroke-width": 2, "stroke-dasharray": "3 2" }));
      var lx = x(c0) + (st.clocks > 0 ? (x(c1) - x(c0)) / 2 : 0), ly = barY + barH + 14 + (labels % 3) * 13; labels++;
      g.appendChild(s("line", { x1: lx, x2: lx, y1: barY + barH, y2: ly - 9, class: "gr" }));
      g.appendChild(s("text", { x: lx, y: ly, "text-anchor": "middle" }, st.id + (st.clocks === null ? "" : " " + st.clocks)));
      svg.appendChild(g);
    });
    return svg;
  }
  function pageTiming() {
    var root = h("div", null, h("h1", null, "Latency and timing"), loading()); main.textContent = ""; main.appendChild(root);
    var design = state.design || "";
    api("/api/latency" + (design ? "?design=" + encodeURIComponent(design) : "")).then(function (d) {
      var L = d.latency; root.textContent = "";
      add(root, h("h1", null, "Latency and timing"));
      if (d.designs.length > 1) add(root, h("div", { class: "toolbar" }, h("label", null, "Design ", h("select", { on: { change: function () { state.design = this.value; pageTiming(); } } }, d.designs.map(function (n) { return h("option", { value: n, selected: n === (L && L.design) }, n); })))));
      if (!L) add(root, h("p", null, "No design in this repository declares a latency chain (latency_stages.yaml)."));
      else if (L.error) add(root, [h("h2", null, L.design), h("div", { class: "banner" }, L.error)]);
      else {
        add(root, [h("h2", null, L.title),
          h("div", { class: "kpi" }, h("div", null, h("b", null, L.total_clocks), h("span", null, "clocks, simulated worst case" + ((L.chains || []).filter(function (c) { return c.is_stage_table; }).length ? " (" + L.chains.filter(function (c) { return c.is_stage_table; })[0].label.split(";")[0].split(" (")[0] + ")" : ""))), h("div", null, h("b", null, L.total_ns), h("span", null, "ns at " + L.period_ns + " ns a clock")),
            h("div", null, h("b", null, L.reconciled ? "yes" : "NO"), h("span", null, "stages add up to the bench"))),
          (L.chains || []).length > 1 ? [h("h3", { class: "mt" }, "Chains recorded for this design"), table(["clocks", "build", "stage table here", "record"], L.chains.map(function (c) { return { cells: [c.clocks === null ? "not recorded" : String(c.clocks), c.label, c.is_stage_table ? "yes" : "no", c.file], onclick: function () { openRecord(c.file); } }; }), { num: [0] }),
            h("p", { class: "mute" }, "The stage table and the chart below describe one chain only: the one marked yes. A build without a stage table has its total from the same bench but no per-stage breakdown.")] : null,
          L.problems.length ? h("div", { class: "banner" }, h("strong", null, "Not reconciled. "), L.problems.join("; ")) : null,
          chainChart(L),
          h("p", { class: "mute" }, "Bar width is the clocks a stage adds (simulation, in-phase clocks, worst case). Hatched: receive clock. Crossed: the clock domain crossing. Solid grey: transmit clock. A dashed tick is a stage that adds no clock. A heavy outline is timing-critical (worst setup slack below the threshold); the chain is latency-critical and the two are different paths."),
          srcLine(L.sources.stages, "stage file"), srcLine(L.sources.simulation, "simulated clocks"), L.sources.slack ? srcLine(L.sources.slack, "post-route slack") : h("p", { class: "src" }, L.sources.slack_missing_note),
          table(["stage", "domain", "kind", "clocks", "cumulative", "ns", "setup slack ns"], L.stages.map(function (st) {
            return { cells: [st.id, st.domain, st.kind, num(st.clocks), num(st.cumulative_clocks), num(st.ns), st.netlist ? num(st.netlist.setup_slack_ns) + (st.timing_critical ? " (critical)" : "") : "not recorded"], onclick: function () { openStage(L, st); } };
          }), { num: [3, 4, 5, 6] })]);
        if (L.board) add(root, [h("h2", null, "Board measurement"), h("dl", null, h("dt", null, "echo E (clocks)"), h("dd", null, num(L.board.E_clocks)), h("dt", null, "loop L (clocks)"), h("dd", null, num(L.board.L_clocks)), h("dt", null, "fibre one way"), h("dd", null, num(L.board.fibre_ns, 1) + " ns")),
          h("p", { class: "mute" }, L.board_note), h("p", { class: "src" }, "record: ", h("button", { type: "button", on: { click: function () { openRecord("results/" + L.board.file); } } }, "results/" + L.board.file))]);
        else add(root, h("p", { class: "mute" }, L.board_note + ". Board sessions that are recorded are under Measurements."));
      }
      add(root, [h("h2", null, "Builds: timing, resources, power"), h("p", { class: "mute" }, "Post-route digests recorded under results/*/builds/. WNS and WHS are the worst setup and hold slack; a negative one fails timing."),
        table(["build", "WNS ns", "WHS ns", "timing", "LUT", "FF", "BRAM", "DSP", "power W", "Tj C", "gates", "Vivado", "wall s", "date"], d.builds.map(function (b) {
          return { cells: [b.id, num(b.wns_ns), num(b.whs_ns), b.timing_met ? "met" : b.timing_met === false ? "NOT MET" : "?", num(b.resources.lut), num(b.resources.ff), num(b.resources.bram_tile), num(b.resources.dsp), num(b.power_w), num(b.junction_c),
            b.gates_failing.length ? b.gates_failing.length + " failing" : "all " + b.gates_total + " pass", b.vivado_version || "?", num(b.wall_s), (b.source.date || "")], onclick: function () { openBuild(b); } };
        }), { num: [1, 2, 4, 5, 6, 7, 8, 9, 12] })]);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Latency and timing"), fail(e)]); });
  }
  function openStage(L, st) {
    openDrawer(st.id, [h("p", null, st.name), h("dl", null, h("dt", null, "domain"), h("dd", null, st.domain), h("dt", null, "kind"), h("dd", null, st.kind), h("dt", null, "adds"), h("dd", null, num(st.clocks) + " clocks, " + num(st.ns) + " ns"),
      h("dt", null, "removable"), h("dd", null, st.removable + " clock(s) by " + st.technique), h("dt", null, "post-route"), h("dd", null, st.netlist ? st.netlist.cells + " cells in " + st.netlist.clock + ", setup slack " + st.netlist.setup_slack_ns + " ns" : "not recorded")),
      h("h3", { class: "mt" }, "Why it exists"), h("p", null, st.why), h("h3", null, "Risk of removing it"), h("p", null, st.remove_risk), srcLine(L.sources.stages, "stage file")]);
  }
  function openBuild(b) {
    openDrawer(b.id, [h("dl", null, h("dt", null, "design"), h("dd", null, b.design || ""), h("dt", null, "build id"), h("dd", { class: "mono" }, b.build_id || "not recorded"), h("dt", null, "git commit"), h("dd", { class: "mono" }, b.git_commit || "not recorded"),
      h("dt", null, "Vivado"), h("dd", null, b.vivado_version || "not recorded"), h("dt", null, "clock period"), h("dd", null, num(b.period_ns) + " ns"), h("dt", null, "TNS"), h("dd", null, num(b.tns_ns)),
      h("dt", null, "failing endpoints"), h("dd", null, num(b.failing_endpoints)), h("dt", null, "power"), h("dd", null, num(b.power_w) + " W (" + (b.power_confidence || "confidence not recorded") + ", vectorless estimate)")),
      b.resources.available ? table(["resource", "used", "available"], Object.keys(b.resources.available).map(function (k) { return [k, num(b.resources[k]), num(b.resources.available[k])]; }), { num: [1, 2] }) : null,
      h("h3", { class: "mt" }, "Gates"), b.gates_failing.length ? h("ul", null, b.gates_failing.map(function (g) { return h("li", null, g); })) : h("p", null, "All " + b.gates_total + " gates pass."),
      srcLine(b.source, "digest"), b.run_source ? srcLine(b.run_source, "run record") : null]);
  }

  /* ---------- runs ---------- */
  function pageRuns() {
    var root = h("div", null, h("h1", null, "Runs"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/runs").then(function (d) {
      root.textContent = ""; add(root, h("h1", null, "Runs"));
      if (!d.runs.length) { add(root, h("p", null, "No run records in runs/. Start the navigator with --runs <dir> to read another run directory.")); return; }
      add(root, [h("p", { class: "mute" }, d.runs.length + " runs. Cost is the provider-reported figure, or, for Claude Code runs, the subscription plan's estimate: they are not the same kind of number."),
        table(["run", "design", "harness", "model", "stop reason", "cost", "wall s", "loops", "scope"], d.runs.map(function (r) {
          return { cells: [r.id, r.design || "", r.harness || "", r.model || "", r.stop || "finished", r.plan_cost_estimate_usd ? "plan est. $" + num(r.plan_cost_estimate_usd, 2) : r.cost_usd ? "$" + num(r.cost_usd, 2) : "not reported", num(r.wall_s, 0), num(r.loops), (r.scope || []).join(", ")], onclick: function () { openRun(r.id); } };
        }), { num: [6, 7] })]);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Runs"), fail(e)]); });
  }
  function openRun(id) {
    openDrawer(id, loading());
    api("/api/run?id=" + encodeURIComponent(id)).then(function (r) {
      var b = document.getElementById("drawer-body"); b.textContent = "";
      var sm = r.summary;
      add(b, [h("dl", null, Object.keys(sm).filter(function (k) { return typeof sm[k] !== "object"; }).map(function (k) { return [h("dt", null, k), h("dd", { class: "mono" }, String(sm[k]))]; })),
        r.scope ? [h("h3", { class: "mt" }, "Scope"), h("p", null, (r.scope.components || []).join(", ") + " (" + (r.scope.source || "") + ")")] : null,
        sm.gates_last ? [h("h3", { class: "mt" }, "Last gate result per stage"), h("p", null, Object.keys(sm.gates_last).map(function (k) { return k + ": " + (sm.gates_last[k] ? "pass" : "FAIL"); }).join("; "))] : null,
        r.usage.length ? [h("h3", { class: "mt" }, "Roles"), table(["stage", "role", "model", "turns", "tokens", "wall s", "ended"], r.usage.map(function (u) { return [u.stage, u.role, u.model || "", num(u.turns), num(u.tokens), num(u.wall_s, 0), u.ended || ""]; }), { num: [3, 4, 5] })] : null,
        r.calls.length ? [h("h3", { class: "mt" }, "Model calls (the resolver's log)"), table(["#", "purpose", "endpoint", "model", "in", "out", "cost"], r.calls.map(function (c) { return [num(c.seq), c.purpose, c.endpoint, c.model || "", num(c.prompt_tokens), num(c.completion_tokens), c.cost_usd === "unreported" ? "unreported" : c.cost_usd === null || c.cost_usd === undefined ? "-" : "$" + num(c.cost_usd, 4)]; }), { num: [0, 4, 5] })] : null,
        r.claude_code_calls.length ? [h("h3", { class: "mt" }, "Claude Code calls"), table(["call", "model", "turns", "wall s", "plan est. $"], r.claude_code_calls.map(function (c) { return [c.tag, (c.models_served || [c.model_requested]).join(", "), num(c.turns), num(c.wall_s, 0), num(c.plan_cost_estimate_usd, 3)]; }), { num: [2, 3, 4] })] : null,
        h("h3", { class: "mt" }, "Prompts: names and hashes"), r.fingerprints.length ? table(["call", "user message sha256", "chars", "system prompt sha256", "chars"], r.fingerprints.map(function (p) { return [p.call, p.user_fp ? short(p.user_fp.sha256, 16) : "-", p.user_fp ? num(p.user_fp.chars) : "", p.system_fp ? short(p.system_fp.sha256, 16) : "-", p.system_fp ? num(p.system_fp.chars) : ""]; }), { num: [2, 4] }) : h("p", { class: "mute" }, "This run recorded no prompt fingerprints (it is older than brief 99, or used another harness)."),
        h("p", { class: "mute" }, r.fp_note), srcLine(r.source, "summary")]);
    }, function (e) { var b = document.getElementById("drawer-body"); b.textContent = ""; add(b, fail(e)); });
  }

  /* ---------- measurements ---------- */
  function histo(hist, label, color) {
    var keys = Object.keys(hist || {}).map(Number).sort(function (a, b) { return a - b; });
    var W = 520, H = 170, pl = 38, pr = 8, pt = 8, pb = 34, mx = 0;
    keys.forEach(function (k) { mx = Math.max(mx, hist[k]); });
    var lo = keys[0], hi = keys[keys.length - 1], span = Math.max(1, hi - lo + 1);
    var bw = Math.max(2, (W - pl - pr) / Math.min(span, 400));
    var svg = s("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": label });
    [0, Math.ceil(mx / 2), mx].forEach(function (v) { var y = H - pb - (v / (mx || 1)) * (H - pb - pt); svg.appendChild(s("line", { x1: pl, x2: W - pr, y1: y, y2: y, class: "gr" })); svg.appendChild(s("text", { x: pl - 5, y: y + 4, "text-anchor": "end", class: "m" }, String(v))); });
    keys.forEach(function (k) { var x = pl + ((k - lo) / span) * (W - pl - pr), bh = (hist[k] / (mx || 1)) * (H - pb - pt);
      svg.appendChild(s("rect", { x: x, y: H - pb - bh, width: Math.max(2, bw - 1), height: bh, fill: "var(--fill)" }, s("title", null, k + " clocks: " + hist[k] + " restarts"))); });
    svg.appendChild(s("line", { x1: pl, x2: W - pr, y1: H - pb, y2: H - pb, class: "ax" }));
    svg.appendChild(s("text", { x: pl, y: H - 18, class: "m" }, lo)); svg.appendChild(s("text", { x: W - pr, y: H - 18, "text-anchor": "end", class: "m" }, hi));
    svg.appendChild(s("text", { x: (W + pl) / 2, y: H - 3, "text-anchor": "middle" }, label + " (clocks)"));
    return svg;
  }
  function stats(o) { return o ? h("p", { class: "mute" }, "n " + o.n + ", min " + o.min + ", median " + o.median + ", mean " + o.mean + ", max " + o.max + (o.min_ns !== undefined ? "; " + o.min_ns.toFixed(0) + " to " + o.max_ns.toFixed(0) + " ns" : "")) : null; }
  function lineChart(series, xKey, label, ylabel) {
    var W = 560, H = 230, pl = 44, pr = 12, pt = 10, pb = 36, xs = [], ys = [];
    Object.keys(series).forEach(function (n) { series[n].forEach(function (p) { xs.push(p[xKey]); ["min_clocks", "max_clocks", "mean_clocks"].forEach(function (k) { if (p[k] !== undefined) ys.push(p[k]); }); }); });
    if (!xs.length) return null;
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.floor(Math.min.apply(null, ys)) - 1, y1 = Math.ceil(Math.max.apply(null, ys)) + 1;
    var X = function (v) { return pl + (v - x0) / ((x1 - x0) || 1) * (W - pl - pr); }, Y = function (v) { return H - pb - (v - y0) / (y1 - y0) * (H - pb - pt); };
    var svg = s("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": label });
    for (var v = y0; v <= y1; v++) { svg.appendChild(s("line", { x1: pl, x2: W - pr, y1: Y(v), y2: Y(v), class: "gr" })); svg.appendChild(s("text", { x: pl - 5, y: Y(v) + 4, "text-anchor": "end", class: "m" }, v)); }
    Object.keys(series).forEach(function (n, i) {
      var d = series[n].map(function (p, j) { return (j ? "L" : "M") + X(p[xKey]) + " " + Y(p.mean_clocks); }).join("");
      svg.appendChild(s("path", { d: d, fill: "none", stroke: "var(--ink)", "stroke-width": 1.8, "stroke-dasharray": i ? "6 4" : null }));
      series[n].forEach(function (p) { svg.appendChild(s("line", { x1: X(p[xKey]), x2: X(p[xKey]), y1: Y(p.min_clocks), y2: Y(p.max_clocks), stroke: "var(--ink)", "stroke-width": 1 })); svg.appendChild(s("circle", { cx: X(p[xKey]), cy: Y(p.mean_clocks), r: 3, fill: i ? "var(--bg)" : "var(--ink)", stroke: "var(--ink)" }, s("title", null, n + " phase " + p[xKey] + " ps: min " + p.min_clocks + ", mean " + p.mean_clocks + ", max " + p.max_clocks))); });
      svg.appendChild(s("text", { x: pl + 8, y: pt + 12 + i * 14 }, (i ? "dashed: " : "solid: ") + n));
    });
    svg.appendChild(s("text", { x: (W + pl) / 2, y: H - 4, "text-anchor": "middle" }, label)); svg.appendChild(s("text", { x: 12, y: pt + 4, class: "m" }, ylabel));
    return svg;
  }
  function condRow(c) { return c ? [num(c.temp_c, 1), num(c.vccint_v, 3), num(c.vccaux_v, 3), num(c.vccbram_v, 3), c.inside_roc === undefined ? "not recorded" : c.inside_roc ? "inside" : "OUTSIDE"] : ["-", "-", "-", "-", "-"]; }
  function pageMeasure() {
    var root = h("div", null, h("h1", null, "Measurements"), loading()); main.textContent = ""; main.appendChild(root);
    Promise.all([api("/api/captures"), api("/api/measures")]).then(function (r) {
      var caps = r[0].captures, M = r[1], tabs = [["eye", "Eye and bathtub"], ["board", "Board sessions"], ["ppm", "Frequency offset"], ["buf", "Buffer latency"], ["cond", "Conditions"]];
      var body = h("div");
      function show() {
        body.textContent = "";
        if (state.measureTab === "eye") eyeTab(body, caps);
        else if (state.measureTab === "board") boardTab(body, M.board);
        else if (state.measureTab === "ppm") ppmTab(body, M.ppm);
        else if (state.measureTab === "buf") bufTab(body, M.rm_latency);
        else condTab(body, M, caps);
        Array.prototype.forEach.call(document.querySelectorAll("#mtabs button"), function (b) { b.setAttribute("aria-pressed", b.dataset.k === state.measureTab ? "true" : "false"); });
      }
      root.textContent = "";
      add(root, [h("h1", null, "Measurements"), h("p", { class: "mute" }, "These views draw committed records. None of them measures anything: a scan is a gated board tool run from the command line, and this page has no button for it."),
        h("div", { class: "tabs", id: "mtabs", role: "group", "aria-label": "Measurement views" }, tabs.map(function (t) { return h("button", { type: "button", "data-k": t[0], "aria-pressed": "false", on: { click: function () { state.measureTab = t[0]; show(); } } }, t[1]); })), body]);
      show();
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Measurements"), fail(e)]); });
  }
  function eyeTab(body, caps) {
    if (!caps.length) { add(body, h("p", null, "No eye-scan captures (schema fda-capture-eye/1) under results/. Write one with python -m flow.eyescan run, or point the navigator at a directory with --captures.")); return; }
    if (!state.capA || !caps.some(function (c) { return c.id === state.capA; })) state.capA = caps[0].id;
    if (state.capB && !caps.some(function (c) { return c.id === state.capB; })) state.capB = null;
    var frame = h("iframe", { id: "eye", title: "Eye scan viewer", scrolling: "no", sandbox: "allow-scripts" });
    window.onmessage = function (e) { if (e.source === frame.contentWindow && e.data && typeof e.data.eyeHeight === "number") frame.style.height = Math.min(20000, e.data.eyeHeight + 8) + "px"; };
    function load() {
      var u = "/measure/page?a=" + encodeURIComponent(state.capA) + (state.capB ? "&b=" + encodeURIComponent(state.capB) : "") + "&theme=" + state.theme;
      frame.setAttribute("src", u);
      var any = caps.filter(function (c) { return c.id === state.capA || c.id === state.capB; }).some(function (c) { return c.synthetic; });
      synth.hidden = !any;
    }
    var opt = function (sel, empty) { return [empty ? h("option", { value: "" }, "none (one capture)") : null].concat(caps.map(function (c) { return h("option", { value: c.id, selected: c.id === sel }, (c.synthetic ? "SYNTHETIC: " : "") + (c.label || c.id) + "  " + (c.created || "").slice(0, 10)); })); };
    var synth = h("div", { class: "banner" }, h("strong", null, "SYNTHETIC. "), "A capture marked synthetic comes from an offline model (flow/eyescan/fake.py): it shows the view, not the link. Captures under results/b96d/hw are measured on the board; their state column says so.");
    add(body, [h("div", { class: "toolbar" },
        h("label", null, "Capture A ", h("select", { on: { change: function () { state.capA = this.value; load(); } } }, opt(state.capA, false))),
        h("label", null, "Capture B (compare) ", h("select", { on: { change: function () { state.capB = this.value || null; load(); } } }, opt(state.capB, true)))),
      synth,
      h("p", { class: "mute" }, "Choose a second capture to enable the viewer's Compare tab: side by side, bathtubs overlaid, and the difference. The 3-D tab rotates, and its two sliders cut the surface into the horizontal and vertical bathtubs."),
      frame,
      table(["capture", "state", "equaliser", "TX drive", "points", "width at target", "height at target", "4T clock phase", "scan complete", "source"], caps.map(function (c) { return { cells: [(c.synthetic ? "SYNTHETIC " : "") + (c.label || c.id), capState(c), c.equaliser || "", c.tx ? c.tx.diff + "/" + c.tx.pre + "/" + c.tx.post : "", num(c.points), capSize(c, "width_ui", "UI", 3), capSize(c, "height_mv", "mV nominal", 0), c.clk_phase_sel === null || c.clk_phase_sel === undefined ? "not recorded" : "sel " + c.clk_phase_sel, c.complete === null ? "grid size not recorded" : c.complete ? "yes" : "NO", c.source.file], onclick: function () { openRecordHead(c); } }; }), { num: [4] })]);
    load();
  }
  function capState(c) { return c.synthetic ? "SYNTHETIC (offline model)" : c.no_data ? "NO DATA (no samples were counted)" : "measured on the board"; }
  function capSize(c, k, unit, d) {
    var v = c[k], lo = c[k + "_lo"], hi = c[k + "_hi"];
    if (c.no_data) return "none: no data";
    if (v === null || v === undefined) { var sh = c.counts && c.counts.shallow; return sh ? "not resolved: " + sh + " points too shallow to vouch for the target depth" : "no open row or column"; }
    var rng = lo === null || lo === undefined || hi === null || hi === undefined ? "" : " (" + lo.toFixed(d) + " to " + hi.toFixed(d) + ")";
    return v.toFixed(d) + " " + unit + rng;
  }
  function openRecordHead(c) {
    openDrawer(c.label || c.id, [h("dl", null, h("dt", null, "synthetic"), h("dd", null, c.synthetic ? "yes: an offline model, not a measurement" : "no"), h("dt", null, "design"), h("dd", null, c.design || ""), h("dt", null, "board"), h("dd", null, c.board || ""),
      h("dt", null, "line rate"), h("dd", null, num(c.line_rate_gbps) + " Gb/s"), h("dt", null, "equaliser"), h("dd", null, c.equaliser), h("dt", null, "target BER"), h("dd", null, fmtBER(c.target_ber)), h("dt", null, "created"), h("dd", null, c.created || "")),
      h("p", { class: "mute" }, "The eye is measured by the receiver's own counters after the equaliser."), srcLine(c.source, "capture")]);
  }
  function boardTab(body, list) {
    if (!list.length) { add(body, h("p", null, "No board sessions recorded (results/*/hw/*/*/stage3.json).")); return; }
    var box = h("div");
    function draw() {
      var r = list[state.session] || list[0]; box.textContent = "";
      add(box, [h("p", null, h("strong", null, r.variant), " session ", r.session, ", ", r.restarts, " restarts, failed to lock: ", r.failed_to_lock, "; safety ", r.safety_ok ? "accepted" : "NOT accepted", "; link ", r.link_up ? "up" : "down"),
        h("div", { class: "grid2" },
          h("div", null, h("h3", null, "CDR and block lock time"), histo(r.lock_clocks && r.lock_clocks.histogram, "lock time", 1), stats(r.lock_clocks)),
          h("div", null, h("h3", null, "Echo E (minimum per link)"), histo(r.E_min && r.E_min.histogram, "E", 1), stats(r.E_min)),
          h("div", null, h("h3", null, "Loop L (minimum per link)"), histo(r.L_min && r.L_min.histogram, "L", 1), stats(r.L_min))),
        h("p", { class: "mute" }, "Each bar counts restarts of the link that gave that many clocks. E and L are the board's counters in core clocks (6.2 ns each); D from medians of minima: " + num(r.D_clocks) + " clocks; fibre one way " + num(r.fibre_one_way_ns, 2) + " ns."), srcLine(r.source, "record")]);
    }
    add(body, [h("div", { class: "toolbar" }, h("label", null, "Session ", h("select", { on: { change: function () { state.session = +this.value; draw(); } } }, list.map(function (r, i) { return h("option", { value: i, selected: i === state.session }, r.id + (r.started ? "  " + r.started.slice(0, 16) : "")); })))), box]);
    draw();
  }
  function ppmTab(body, P) {
    add(body, h("p", { class: "mute" }, "The board's frequency-offset sweep and the simulated partner's. A target the transmit phase interpolator could not reach is shown as not reachable: it is never a pass."));
    P.board.forEach(function (b) {
      add(body, [h("h2", null, "Board: " + b.id), table(["target ppm", "reachable", "calibrated ppm", "dwell ppm", "orders sent", "expected", "fired", "bad frames", "L min", "L max"], b.points.map(function (p) { return [num(p.target_ppm), p.reachable ? "yes" : "NO (not reached)", num(p.ppm_calibrated), num(p.ppm_dwell), num(p.orders_sent), num(p.orders_expected), num(p.orders_fired), num(p.frames_bad), num(p.l_min), num(p.l_max)]; }), { num: [0, 2, 3, 4, 5, 6, 7, 8, 9] }), srcLine(b.source, "record")]);
    });
    P.simulated.forEach(function (sm) {
      add(body, [h("h2", null, "Simulated partner: " + sm.id), table(["ppm", "frames sent", "frames received", "good", "bad", "idle inserts", "idle deletes", "overflow"], sm.points.map(function (p) { return [num(p.ppm), num(p.frames_sent), num(p.frames), num(p.good), num(p.bad), num(p.inserts), num(p.deletes), num(p.overflow)]; }), { num: [0, 1, 2, 3, 4, 5, 6, 7] }), srcLine(sm.source, "record")]);
    });
    if (!P.board.length && !P.simulated.length) add(body, h("p", null, "No frequency-offset records found."));
  }
  function bufTab(body, list) {
    if (!list.length) { add(body, h("p", null, "No buffer-latency records (results/*/rm_latency_sim.json).")); return; }
    list.forEach(function (r) {
      add(body, [h("h2", null, "Rate-match buffer latency by clock phase"), h("p", { class: "mute" }, r.what), lineChart(r.series, "phase_ps", "phase between the clocks (ps)", "clocks in the buffer: mean, with min to max"), h("p", { class: "mute" }, "Simulation, not the board. " + (r.phase_ps_is || "")), srcLine(r.source, "record")]);
    });
  }
  function condTab(body, M, caps) {
    var rows = [];
    M.board.forEach(function (b) { rows.push([b.id + " start"].concat(condRow(b.conditions_start))); rows.push([b.id + " end"].concat(condRow(b.conditions_end))); });
    M.ppm.board.forEach(function (b) { rows.push([b.id + " sweep start"].concat(condRow(b.conditions_start))); rows.push([b.id + " sweep end"].concat(condRow(b.conditions_end))); });
    caps.forEach(function (c) { var k = c.conditions || {}; rows.push([(c.synthetic ? "SYNTHETIC " : "") + c.id + " start"].concat(condRow(k.start))); rows.push([(c.synthetic ? "SYNTHETIC " : "") + c.id + " end"].concat(condRow(k.end))); });
    add(body, [h("p", { class: "mute" }, "Die temperature and supply rails read from the XADC or SYSMON at the start and end of each run, with whether they were inside the recommended operating conditions. Only these two samples are recorded, so there is no timeline to draw; a failure report would show the samples nearest to it."),
      rows.length ? table(["record", "Tj C", "VCCINT V", "VCCAUX V", "VCCBRAM V", "ROC"], rows, { num: [1, 2, 3, 4] }) : h("p", null, "No conditions recorded.")]);
  }

  /* ---------- health ---------- */
  function pageHealth() {
    var root = h("div", null, h("h1", null, "Health"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/health").then(function (d) {
      root.textContent = ""; add(root, h("h1", null, "Health"));
      var order = { fail: 0, warn: 1, unknown: 2, "not-run": 3, ok: 4 };
      add(root, [h("div", { class: "toolbar" }, h("span", null, Object.keys(d.counts).sort(function (a, b) { return order[a] - order[b]; }).map(function (k) { return d.counts[k] + " " + k; }).join(", ")), h("span", { class: "mute" }, "checked " + d.checked_at), h("button", { type: "button", on: { click: pageHealth } }, "Re-check")),
        h("p", { class: "mute" }, d.note)]);
      d.groups.forEach(function (g) {
        add(root, h("h2", null, g));
        d.checks.filter(function (c) { return c.group === g; }).forEach(function (c) { add(root, healthRow(c)); });
      });
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Health"), fail(e)]); });
  }
  function healthRow(c) {
    var btn = null, extra = null;
    var actionName = c.action || (c.id === "usage" ? "usage_live" : null);
    var labels = { usage_live: "Run the usage check now", llm_probe: "Probe endpoints", ci_main: "Ask GitHub" };
    var costs = { usage_live: "0 tokens", llm_probe: "spends a few tokens", ci_main: "one GitHub API call" };
    if (actionName) btn = h("button", { type: "button", title: costs[actionName], on: { click: function (e) { var b = e.target; b.disabled = true; b.textContent = "Running"; post("/api/action/" + actionName).then(function () { pageHealth(); }, function () { b.disabled = false; b.textContent = "Failed: retry"; }); } } }, labels[actionName]);
    if (c.output) extra = h("pre", { class: "cmd" }, c.output.join("\n"));
    return h("div", { class: "health-row" }, stat(c.status), h("div", null, h("strong", null, c.title), h("div", null, c.detail), h("div", { class: "how" }, "How: " + c.how + ". Checked " + c.checked_at + "."), extra),
      h("div", { class: "act" }, btn, btn ? h("div", { class: "how" }, costs[actionName]) : null));
  }

  /* ---------- models ---------- */
  function pageModels() {
    var root = h("div", null, h("h1", null, "Models"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/models").then(function (d) {
      root.textContent = "";
      if (d.error) { add(root, [h("h1", null, "Models"), h("div", { class: "banner" }, d.error)]); return; }
      add(root, [h("h1", null, "Models"), h("p", { class: "mute" }, "The model table the agent resolves today (brief 108): which endpoint and model each purpose uses, and which layer set it. Only whether a key is present is checked; no endpoint is called."),
        h("p", { class: "mute" }, "table hash ", h("code", null, d.hash), "; layers: " + (d.layers.length ? d.layers.map(function (l) { return l.layer + " (" + (l.source || "") + ")"; }).join(", ") : "built in only") + "; resolved " + d.checked_at),
        table(["purpose", "endpoint", "kind", "model", "options", "set by", "key"], d.table.map(function (r) { return { cells: [r.name, r.endpoint, r.kind, r.model || "(off)", Object.keys(r.options).map(function (k) { return k + "=" + r.options[k]; }).join(" "), r.from, r.key_state], onclick: function () { openModel(r); } }; })),
        h("p", { class: "src" }, "how: " + d.how)]);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Models"), fail(e)]); });
  }
  function openModel(r) {
    openDrawer(r.name, h("dl", null, h("dt", null, "endpoint"), h("dd", null, r.endpoint + " (" + r.kind + ")"), h("dt", null, "model"), h("dd", { class: "mono" }, r.model || "(off: no model configured)"), h("dt", null, "set by"), h("dd", null, r.from),
      h("dt", null, "key variable"), h("dd", { class: "mono" }, r.key_env || "none"), h("dt", null, "key"), h("dd", null, r.key_state), h("dt", null, "options"), h("dd", { class: "mono" }, JSON.stringify(r.options)), r.note ? [h("dt", null, "note"), h("dd", null, r.note)] : null));
  }


  /* ---------- live progress ---------- */
  function usd(x) { return x === null || x === undefined ? "n/a" : "$" + Number(x).toFixed(2); }
  function age(sec) { return sec === null || sec === undefined ? "no file yet" : sec < 90 ? sec + " s ago" : sec < 5400 ? Math.round(sec / 60) + " min ago" : (sec / 3600).toFixed(1) + " h ago"; }
  function stageTrack(p) {
    var W = 1000, n = p.stages.length, bw = W / n;
    var svg = s("svg", { viewBox: "0 0 " + W + " 74", role: "img", "aria-label": "Stage track: current stage " + (p.stage || "none") });
    p.stages.forEach(function (name, i) {
      var done = p.stages_done.some(function (d) { return d.stage === name; }), cur = p.stage === name && p.status !== "finished";
      var v = p.visits[name] || 0;
      svg.appendChild(s("g", null, s("title", null, name + ": " + (done ? "finished" : cur ? "in progress" : v ? "visited" : "not reached") + (v ? ", visit " + v : "")),
        s("rect", { x: i * bw + 2, y: 4, width: bw - 4, height: 34, fill: done ? "var(--fill)" : cur ? "var(--fill2)" : "var(--bg)", stroke: cur ? "var(--ink)" : "var(--rule2)", "stroke-width": cur ? 3 : 1, "stroke-dasharray": !done && !cur && !v ? "4 3" : null }),
        s("text", { x: i * bw + bw / 2, y: 26, "text-anchor": "middle", fill: done ? "var(--on-fill)" : "var(--ink)", style: null }, String(i)),
        s("text", { x: i * bw + bw / 2, y: 56, "text-anchor": "middle", class: "m" }, name.length > 13 ? name.slice(0, 12) + "." : name),
        s("text", { x: i * bw + bw / 2, y: 70, "text-anchor": "middle", class: "m" }, v ? "visit " + v : "")));
    });
    return svg;
  }
  function costBar(c) {
    var b = c.budget_usd || 0, frac = b ? Math.min(1, c.reported_usd / b) : 0;
    return s("svg", { viewBox: "0 0 400 22", role: "img", "aria-label": "Provider-reported cost " + usd(c.reported_usd) + " of budget " + usd(c.budget_usd), class: "bar" },
      s("rect", { x: 0.5, y: 4.5, width: 399, height: 14, fill: "none", stroke: "var(--rule2)" }), s("rect", { x: 1, y: 5, width: 398 * frac, height: 13, fill: frac > 0.8 ? "var(--ink)" : "var(--fill2)" }));
  }
  function runDetail(p) {
    var c = p.cost;
    return h("div", null,
      h("div", { class: "kpi" },
        h("div", null, h("b", null, h("span", { class: "st " + (p.status === "active" ? "ok" : p.status === "finished" ? "unknown" : "warn") }, p.status.toUpperCase())), "last file write " + age(p.last_write_age_s)),
        h("div", null, h("b", null, p.stage || "none yet"), "stage" + (p.visit ? ", visit " + p.visit : "") + (p.role ? ", role " + p.role : "")),
        h("div", null, h("b", null, usd(c.reported_usd)), "provider-reported" + (c.budget_usd ? " of " + usd(c.budget_usd) : "")),
        h("div", null, h("b", null, usd(c.plan_estimate_usd)), "plan estimate (Claude Code)"),
        h("div", null, h("b", null, String(p.tokens)), "tokens")),
      p.stop ? h("p", { class: "banner" }, "Stop reason: " + p.stop) : null,
      stageTrack(p), costBar(c), h("p", { class: "mute" }, c.note + (c.reported_calls_without_cost ? " " + c.reported_calls_without_cost + " model calls report no cost." : "")),
      h("h3", { class: "mt2" }, "Gate results"),
      p.gates.length ? table(["stage", "design", "build", "verdict", "numbers", "failing"], p.gates.slice().reverse().map(function (g) {
        return [g.stage || "", g.design, g.variant, stat(g.verdict === "PASS" ? "ok" : "fail"), g.numbers, g.failing.join("; ") || (Object.keys(g.stages).length ? "none" : "")]; })) : h("p", { class: "mute" }, "No gates call yet."),
      h("h3", { class: "mt2" }, "Audit log, the last " + p.audit_tail.length + " tool calls"),
      p.audit_tail.length ? table(["tool", "stage", "ok", "result"], p.audit_tail.slice().reverse().map(function (a) { return [a.tool, a.stage || "", a.refused ? "refused" : a.ok === null ? "" : a.ok ? "ok" : "failed", a.line]; })) : h("p", { class: "mute" }, "The audit log has no rows yet."),
      h("p", { class: "src" }, "read from " + p.source.dir + " (" + p.source.files.join(", ") + "); nothing is written"));
  }
  /* ---------- stage 3: plain-words status, requests, questions, console (brief 182) ---------- */
  function statusPanel(box, s) {
    /* the facts are redrawn every 5 s; a question and what you are typing into it stay until the question changes (brief 388) */
    if (!box.firstChild) add(box, [h("div", null), h("div", null)]);
    var facts = box.firstChild, ask = box.lastChild;
    facts.textContent = "";
    var rows = [["Verification profile", s.profile ? s.profile.profile + (Object.keys(s.profile.overrides).length ? " with overrides " + Object.keys(s.profile.overrides).map(function (k) { var o = s.profile.overrides[k]; return k + "=" + (o && typeof o === "object" ? o.value : o); }).join(", ") : " (no overrides)") + ", set by " + s.profile.set_by : "not recorded (a run from before profiles)"], ["Done", s.done], ["Doing now", s.doing], ["Next", s.next], ["Blocked or waiting", s.blocked.length ? s.blocked.join("; ") : "nothing"], ["Cost", s.cost_line]];
    add(facts, [h("h3", null, "What is happening"),
      h("dl", null, rows.map(function (r) { return [h("dt", null, r[0]), h("dd", null, r[1])]; })),
      h("p", { class: "src" }, "Written from the run's records by code, not by a model. Sentence built " + age(Math.round(Math.max(0, Date.now() / 1000 - s.built_at))) + "; it changes when a stage ends or a request changes, and at least every " + s.refresh_min + " min.")]);
    if (s.status === "finished") add(facts, h("p", null, h("a", { href: "#/result", on: { click: function () { state.resultRun = s.id; } } }, "See the result: what was built and what was checked")));
    var key = s.pending ? s.id + " " + s.pending.kind + " " + (s.pending.qid || "") + " " + (s.pending.ask || "") + " " + s.pending.stage : "";
    if (ask.getAttribute("data-key") === key) return;
    ask.setAttribute("data-key", key); ask.textContent = "";
    if (s.pending && s.pending.kind === "permission") {
      var pout = h("div", { "aria-live": "polite" });
      function answerPerm(v) {
        if (!confirm((v === "allow" ? "Allow these actions and resume run " : "Deny these actions (the run stops) for run ") + s.id + "? " + (v === "allow" ? "It resumes with the usual guards (usage check and a heavy slot)." : ""))) return;
        post("/api/run/answer", { id: s.id, answer: v, confirm: "answer" }).then(function (j) { pout.textContent = j.ok ? (v === "allow" ? "Resumed: " : "Answered, the run stops: ") + j.id : "Not resumed: " + (j.refused || "refused"); });
      }
      add(ask, h("div", { class: "banner", id: "perm-question" }, h("strong", null, "The agent asks permission (mode " + (s.pending.mode || "?") + ", stage " + s.pending.stage + " " + (s.pending.stage_name || "") + "): "),
        h("ul", null, (s.pending.actions || []).map(function (a) { return h("li", null, h("strong", null, a.label), " (", h("code", null, a.action), "). ", a.plain); })),
        h("p", { class: "mute" }, "Allow lets the run do these things for the rest of the run. Deny stops the run here, with the reason in its record. The answer is saved with the run, with the time."),
        h("div", { class: "toolbar" }, h("button", { type: "button", on: { click: function () { answerPerm("allow"); } } }, "Allow and resume"), h("button", { type: "button", on: { click: function () { answerPerm("deny"); } } }, "Deny"), pout)));
    }
    if (s.pending && s.pending.round) add(ask, h("div", { class: "banner" }, h("strong", null, "The agent has questions before it builds."), " They are at the top of this page."));
    else if (s.pending && s.pending.kind === "question") {
      var p = s.pending, inp = h("textarea", { rows: 2, maxlength: 400, class: "fullw", "aria-label": "Your answer", placeholder: "Leave empty and use the proposed answer, or write your own" }), out = h("div", { "aria-live": "polite", id: "answer-out" });
      var send = function (v) {
        if (!v.trim()) { out.textContent = "Write an answer first, or use the proposed one."; return; }
        out.textContent = "Sending";
        useBtn.disabled = sendBtn.disabled = true;
        post("/api/run/answer", { id: s.id, answer: v, confirm: "answer" }).then(function (j) {
          if (j.queued) out.textContent = "Saved and queued: both heavy slots are busy (" + holdersText(j.holders) + "). The run carries on by itself when one is free; keep this Navigator running.";
          else if (j.ok) out.textContent = "Sent. The run is carrying on; the next question, if there is one, appears here in a minute or so.";
          else { out.textContent = "Not sent: " + (j.refused || "refused"); useBtn.disabled = sendBtn.disabled = false; }
        }, function (e) { out.textContent = "Not sent: " + e.message; useBtn.disabled = sendBtn.disabled = false; });
      };
      var useBtn = h("button", { type: "button", id: "use-proposed", disabled: !p.default, on: { click: function () { send(p.default); } } }, "Use the proposed answer");
      var sendBtn = h("button", { type: "button", id: "send-answer", on: { click: function () { send(inp.value); } } }, "Send my answer");
      add(ask, h("div", { class: "banner", id: "question" }, h("p", { class: "flush" }, h("strong", null, "The agent has a question before it builds")), h("p", null, p.ask),
        questionHint(p) ? h("p", { class: "mute" }, questionHint(p)) : null,
        h("dl", null, h("dt", null, "proposed answer"), h("dd", null, p.default || "(none: you must write one)"), p.why ? [h("dt", null, "why it asks"), h("dd", null, p.why)] : null),
        inp, h("div", { class: "toolbar mt" }, useBtn, sendBtn), out,
        h("p", { class: "mute" }, "Nothing is running while it waits, so no time or budget is used up, and answering never waits for a machine slot. There may be a dozen or more questions, one at a time; the build takes a slot once they are settled. You can leave and come back.")));
    }
    if (s.pending && s.pending.kind === "paused") {
      var cout = h("div", { "aria-live": "polite" });
      add(ask, h("div", { class: "banner", id: "paused" }, h("p", { class: "flush" }, h("strong", null, s.pending.stage === 0 ? "Your questions are settled; the build has not started" : "Paused after stage " + s.pending.stage)),
        h("p", null, "It normally starts by itself. If it is not in the queue above (the Navigator was restarted, or you paused it), press the button."),
        h("button", { type: "button", id: "carry-on", on: { click: function () {
          post("/api/run/answer", { id: s.id, answer: "resume", confirm: "answer" }).then(function (j) { cout.textContent = j.queued ? "Queued: " + holdersText(j.holders) : j.ok ? "Carrying on." : "Not started: " + (j.refused || "refused"); }, function (e) { cout.textContent = e.message; });
        } } }, "Carry on"), cout));
    }
  }
  /* ---------- a round of short questions with choices, one a screen (brief 487) ---------- */
  function marked(req, place) {
    /* the request with the words the question is about marked; white space may differ */
    var words = (place || "").trim().split(/\s+/).filter(Boolean).map(function (w) { return w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/['\u2018\u2019]/g, "['\u2018\u2019]").replace(/["\u201c\u201d]/g, "[\"\u201c\u201d]"); });
    var m = words.length ? new RegExp(words.join("\\s+"), "i").exec(req) : null;
    return m ? [req.slice(0, m.index), h("mark", null, m[0]), req.slice(m.index + m[0].length)] : [req];
  }
  function roundPanel(box, s) {
    var r = s.pending && s.pending.round, key = r ? s.id + " " + r.no + " " + r.items.map(function (q) { return q.n + q.ask + q.note; }).join("|") : "";
    if (box.getAttribute("data-key") === key) return;               /* redrawn only when the questions change, so nothing typed is lost */
    box.setAttribute("data-key", key); box.textContent = "";
    if (box.onkey) { document.removeEventListener("keydown", box.onkey); box.onkey = null; }
    if (!r) return;
    var store = "fda-round " + s.id + " " + r.no, kept = {}, at = 0, sent = false;
    try { kept = JSON.parse(localStorage.getItem(store)) || {}; } catch (e) { kept = {}; }
    var ans = {}; r.items.forEach(function (q) { if (kept[q.n] && !q.note) ans[q.n] = kept[q.n]; });
    function keep() { try { localStorage.setItem(store, JSON.stringify(ans)); } catch (e) { /* private window: the answers live as long as the page */ } }
    function ok(q) {
      var a = ans[q.n]; if (!a) return false;
      if (a.dont_care) return true;
      if (a.pick) return !q.opts[a.pick - 1].own || !!(a.words || "").trim();
      return !!(a.words || "").trim();
    }
    function said(q) { var a = ans[q.n]; return !ok(q) ? "not answered" : a.dont_care ? "Don't care" : a.pick ? q.opts[a.pick - 1].label + (q.opts[a.pick - 1].own ? ": " + a.words : "") : a.words; }
    while (at < r.items.length && ok(r.items[at])) at++;            /* after a reload: go on where it stopped */
    var card = h("section", { class: "round", id: "round", "aria-label": "Questions before the build" }); box.appendChild(card);
    function go(n) { at = n; draw(true); }
    function draw(focus) {
      card.textContent = "";
      if (at >= r.items.length) return review(focus);
      var q = r.items[at], a = ans[q.n], left = r.items.length - at - 1, buttons = [];
      var head = h("h2", { tabindex: "-1", id: "round-ask" }, q.ask);
      var next = h("button", { type: "button", class: "primary", id: "round-next", disabled: !ok(q), on: { click: function () { if (ok(q)) go(at + 1); } } }, left ? "Next" : "Look over your answers");
      var words = h("textarea", { rows: 2, maxlength: 400, class: "fullw", id: "round-words", on: { input: function () { ans[q.n].words = this.value; keep(); next.disabled = !ok(q); } } });
      var wlabel = h("label", { class: "round-own", hidden: true }, h("span", null, ""), words);
      function pick(v) {
        var old = ans[q.n] || {};
        ans[q.n] = v === "own" ? { words: old.words || "", own: true } : v === "idle" ? { dont_care: true } : { pick: v, words: old.words || "" };
        keep(); show(true);
      }
      function show(moved) {
        var a = ans[q.n], opt = a && a.pick ? q.opts[a.pick - 1] : null, writes = !!a && !a.dont_care && (!a.pick || opt.own);
        buttons.forEach(function (b) { b.el.setAttribute("aria-pressed", a && (b.v === "own" ? !a.pick && !a.dont_care : b.v === "idle" ? !!a.dont_care : a.pick === b.v) ? "true" : "false"); });
        wlabel.hidden = !writes; wlabel.firstChild.textContent = opt ? "Write it here" : "Your own words";
        if (writes && words.value !== (a.words || "")) words.value = a.words || "";
        next.disabled = !ok(q);
        if (moved) (writes ? words : next).focus();
      }
      function big(v, n, label, see, tag) {
        var el = h("button", { type: "button", class: "choice", "aria-pressed": "false", on: { click: function () { pick(v); } } }, h("span", { class: "n", "aria-hidden": "true" }, String(n)),
          h("span", null, h("strong", null, label), see ? h("span", { class: "see" }, see) : null, tag ? h("span", { class: "likely" }, tag) : null));
        buttons.push({ el: el, v: v }); return el;
      }
      var list = q.opts.map(function (o, i) { return big(i + 1, i + 1, o.label, o.see, q.likely && q.likely.n === i + 1 ? "Most likely: " + q.likely.because : ""); });
      list.push(big("own", q.opts.length + 1, q.opts.length ? "None of these: write your own" : "Write your answer", ""), big("idle", q.opts.length + 2, "Don't care", "Any behaviour will do; the simplest one is built."));
      if (!q.opts.length && !a) ans[q.n] = { words: "", own: true };
      var wide = window.matchMedia("(min-width:901px)").matches, text = h("div", { class: "req" }, marked(r.req, q.place));
      add(card, [
        h("p", { class: "mute flush", id: "round-left" }, (r.no === 2 ? "Your answers opened " + (r.total === 1 ? "one more point" : r.total + " more points") + ". " : at === 0 ? "A few questions before the build. " : "") + (left ? left + " more after this one" : "This is the last one")),
        h("div", { class: "round-cols" },
          h("div", null, head, q.place ? h("p", { class: "place" }, r.req.toLowerCase().replace(/\s+/g, " ").indexOf(q.place.toLowerCase().replace(/\s+/g, " ")) >= 0 ? "You wrote: " : "You answered: ", h("q", null, q.place)) : null, q.why ? h("p", { class: "mute" }, q.why) : null, q.note ? h("p", { role: "alert" }, h("strong", null, q.note)) : null,
            h("div", { class: "choices", role: "group", "aria-labelledby": "round-ask" }, list), wlabel,
            h("div", { class: "toolbar" }, h("button", { type: "button", id: "round-back", disabled: at === 0, on: { click: function () { go(at - 1); } } }, "Back"), next),
            h("p", { class: "mute keys" }, "Keyboard: a number picks, Enter goes on.")),
          h("details", { class: "round-req", open: wide }, h("summary", null, "Your request"), text))]);
      show(false);
      if (focus) { head.focus(); if (!wide) card.scrollIntoView({ block: "start" }); }
      var mk = text.querySelector("mark"); if (mk && wide && mk.offsetTop + mk.offsetHeight - text.offsetTop > text.clientHeight) text.scrollTop = Math.max(0, mk.offsetTop - text.offsetTop - text.clientHeight / 3);
      card.pick = function (n) { if (buttons[n - 1]) pick(buttons[n - 1].v); };
      card.next = function () { if (ok(q)) go(at + 1); };
    }
    function review(focus) {
      card.pick = card.next = function () {};
      var out = h("div", { "aria-live": "polite", id: "round-out" }), missing = r.items.filter(function (q) { return !ok(q); });
      var send = h("button", { type: "button", class: "primary", id: "round-send", disabled: missing.length > 0, on: { click: function () {
        var body = {}; r.items.forEach(function (q) { var a = ans[q.n]; body[q.n] = a.dont_care ? { dont_care: true } : a.pick ? { pick: a.pick, words: q.opts[a.pick - 1].own ? a.words : "" } : { words: a.words }; });
        send.disabled = true; out.textContent = "Sending";
        post("/api/run/answer", { id: s.id, answers: body, confirm: "answer" }).then(function (j) {
          if (!j.ok) { out.textContent = "Not sent: " + (j.refused || "refused"); send.disabled = false; return; }
          sent = true; card.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
          try { localStorage.setItem(store + " sent", "1"); } catch (e) { /* nothing kept */ }
          out.textContent = j.queued ? "Saved and queued: " + holdersText(j.holders) + ". The run carries on by itself; keep this Navigator running."
            : "Sent. The agent reads your answers; " + (r.no === 1 ? "if one of them opened a new point, at most three short questions appear here in a few minutes." : "there are no more questions like these.");
        }, function (e) { out.textContent = "Not sent: " + e.message; send.disabled = false; });
      } } }, "Send my answers");
      var head = h("h2", { tabindex: "-1" }, "Your answers");
      add(card, [head, h("ol", { class: "answers" }, r.items.map(function (q, i) {
        return h("li", null, h("div", { class: "mute" }, q.ask), h("div", null, h("strong", null, said(q)), " ", h("button", { type: "button", class: "link", "aria-label": "Change the answer to: " + q.ask, on: { click: function () { go(i); } } }, "Change"))); })),
        h("div", { class: "toolbar" }, h("button", { type: "button", id: "round-back", on: { click: function () { go(r.items.length - 1); } } }, "Back"), send), out]);
      try { if (localStorage.getItem(store + " sent")) out.textContent = "You sent these answers. If the run is not queued or carrying on, send them again."; } catch (e) { /* nothing kept */ }
      if (focus) head.focus();
    }
    box.onkey = function (e) {
      if (!document.body.contains(card)) { document.removeEventListener("keydown", box.onkey); return; }
      var t = e.target.tagName;
      if (sent || e.ctrlKey || e.altKey || e.metaKey) return;
      if (e.key === "Enter" && e.target.id === "round-words" && !e.shiftKey) { e.preventDefault(); card.next(); return; }
      if (t === "INPUT" || t === "TEXTAREA" || t === "SELECT") return;
      if (/^[1-9]$/.test(e.key)) { e.preventDefault(); card.pick(parseInt(e.key, 10)); }
      else if (e.key === "Enter" && e.target.id === "round-ask") card.next();
    };
    document.addEventListener("keydown", box.onkey);
    draw(false);
  }
  function askFormBox(o, f) {
    /* on for a new design started from a page; off, with the reason, while its prompts are missing */
    if (f.shortForm === undefined) f.shortForm = o.ask_form.on;
    return h("label", { class: "inl fullrow", id: "ask-form" }, h("input", { type: "checkbox", checked: f.shortForm && o.ask_form.on, disabled: !o.ask_form.on, on: { change: function () { f.shortForm = this.checked; } } }),
      " Ask me short questions with choices: at most eight, then at most three that my answers open", o.ask_form.on ? null : h("span", { class: "mute" }, " (not available: " + o.ask_form.why_not + ")"));
  }
  function questionHint(p) {
    if (/^(sim|formal|hardware|inspection|synthesis|timing)(\s*,\s*\w+)*$/i.test(p.default || "")) return "This asks how one requirement should be checked (sim: simulation; formal: mathematical proof). If you have no view, use the proposed answer.";
    return "If you have no view, the proposed answer is a sensible choice; it is written down as an assumption and shown with the result.";
  }
  function holdersText(hs) { return (hs || []).map(function (x) { return x.who + ", until " + x.until; }).join("; ") || "no holder listed"; }
  function requestsPanel(runId) {
    var kind = h("select", { "aria-label": "Kind of request" }, h("option", { value: "design" }, "Design change (free text)"), h("option", { value: "pause" }, "Pause at the next safe point"),
      h("option", { value: "stop_after" }, "Stop after a stage"), h("option", { value: "abort" }, "Abort at the next safe point"));
    var stage = h("select", { "aria-label": "Stage to stop after", hidden: true }), txt = h("textarea", { rows: 2, maxlength: 500, class: "fullw", "aria-label": "Design request", placeholder: "for example: use block RAM for the FIFO" }), out = h("div", { "aria-live": "polite" }), list = h("div", null);
    function sync() { stage.hidden = kind.value !== "stop_after"; txt.hidden = kind.value !== "design"; }
    kind.addEventListener("change", sync);
    api("/api/live/run?id=" + encodeURIComponent(runId)).then(function (p) { p.stages.forEach(function (n, i) { stage.appendChild(h("option", { value: i }, i + " " + n)); }); });
    sync();
    var box = h("div", { class: "panel mt2" }, h("h3", null, "Ask the agent to change something"),
      h("p", { class: "mute" }, "A request waits for the next safe point (the end of the stage that is running, after its gate and review); it is never applied in the middle of a tool call. A design change can rewind the run to an earlier stage if its words name one. Not available for design changes on scored runs."),
      h("div", { class: "toolbar" }, kind, stage), txt,
      h("button", { type: "button", class: "mt", on: { click: function () {
        var k = kind.value, body = { id: runId, confirm: "request" };
        if (k === "design") { body.kind = "design"; body.text = txt.value; } else { body.kind = "control"; body.action = k; if (k === "stop_after") body.stage = parseInt(stage.value, 10); }
        var what = k === "design" ? "send this design request: " + txt.value : k === "stop_after" ? "stop after stage " + stage.value : k === "pause" ? "pause the run at the next safe point" : "abort the run at the next safe point";
        if (!confirm("Queue a request to " + what + "?")) return;
        post("/api/run/request", body).then(function (j) { out.textContent = j.ok ? "Queued " + j.request.id + ". Applies: " + j.request.applies + ". Affects: " + j.request.affects : "Not queued: " + (j.refused || j.error); if (j.ok) txt.value = ""; refresh(); });
      } } }, "Queue request"), out, h("h3", { class: "mt2" }, "Requests"), list);
    function refresh() {
      api("/api/live/requests?id=" + encodeURIComponent(runId)).then(function (d) {
        list.textContent = "";
        add(list, d.requests.length ? table(["id", "request", "status", "applies at / outcome", "affects"], d.requests.slice().reverse().map(function (r) {
          return [r.id, r.label, r.status, r.reason || r.applies, r.affects]; })) : h("p", { class: "mute" }, "No requests yet."));
        if (d.mode.scored) add(list, h("p", { class: "banner" }, "Scored run: " + d.mode.why + ". Design requests and questions are refused; pause, stop-after and abort are allowed."));
      });
    }
    refresh();
    return { el: box, refresh: refresh };
  }
  /* ---------- the generated documents of a run (brief 267) ---------- */
  function docsPanel(runId) {
    var list = h("div", null), view = h("div", { class: "docview", "aria-live": "polite" }), out = h("div", { "aria-live": "polite" }), nameIn = h("input", { type: "text", maxlength: 60, "aria-label": "Your name", placeholder: "your name" }), shown = null;
    var box = h("div", { class: "panel mt2" }, h("h3", null, "Documents"),
      h("p", { class: "mute" }, "Three documents the agent generates from the run's records: every number, ID, hash and status is filled by code; the model writes only the prose. Approving the requirements document is the freeze; approving the verification plan is advisory (the run can go on without it). Approval is yours alone: no role or script can set it."),
      list, view, h("div", { class: "toolbar mt" }, nameIn), out);
    function show(d) {
      shown = d;
      api("/api/live/doc?id=" + encodeURIComponent(runId) + "&doc=" + encodeURIComponent(d.kind)).then(function (v) {
        view.textContent = "";
        if (!v.exists) { add(view, h("p", { class: "mute" }, d.title + " has not been generated yet.")); return; }
        var body = h("div", { class: "docbody" });
        v.blocks.forEach(function (b) {
          if (b.k === "h") body.appendChild(h("h" + Math.min(b.n, 4), null, b.s));
          else if (b.k === "p") body.appendChild(h("p", null, b.s));
          else if (b.k === "ul") body.appendChild(h("ul", null, b.items.map(function (x) { return h("li", null, x); })));
          else if (b.k === "table") body.appendChild(table(b.head, b.rows));
        });
        var ok = d.problems && d.problems.length === 0;
        add(view, [h("h3", null, d.title + " (version " + v.version + ")"), h("p", null, "Status: " + v.status), d.problems && d.problems.length ? h("div", { class: "banner" }, "The gate refuses this document: " + d.problems.join("; ")) : null, body,
          v.approved ? null : h("button", { type: "button", disabled: !ok, on: { click: function () {
            if (!nameIn.value.trim()) { out.textContent = "Type your name first."; return; }
            if (!confirm("Approve " + d.title + " version " + v.version + " as " + nameIn.value.trim() + "? " + d.what_approval_means + ".")) return;
            post("/api/run/approve_doc", { id: runId, doc: d.kind, name: nameIn.value.trim(), version: v.version, confirm: "approve" }).then(function (j) { out.textContent = j.ok ? "Approved by " + j.approved.by + " on " + j.approved.date + (j.frozen ? " (the requirements are frozen)" : "") : "Not approved: " + (j.refused || j.error); refresh(); });
          } } }, "Approve this version")]);
      }, function (e) { view.textContent = ""; add(view, fail(e)); });
    }
    function refresh() {
      api("/api/live/docs?id=" + encodeURIComponent(runId)).then(function (d) {
        list.textContent = "";
        add(list, table(["document", "owner", "status", "version", ""], d.documents.map(function (x) {
          return [x.title, x.owner, x.status, x.version || "", x.exists ? h("button", { type: "button", on: { click: function () { show(x); } } }, "Read") : ""]; })));
        if (shown) { var again = d.documents.filter(function (x) { return x.kind === shown.kind; })[0]; if (again) show(again); }
      }, function () { list.textContent = ""; add(list, h("p", { class: "mute" }, "No design folder in this run yet.")); });
    }
    refresh();
    return { el: box, refresh: refresh };
  }
  /* ---------- the two lanes of a run with concurrent roles (brief 265) ---------- */
  function lanesPanel(runId) {
    var body = h("div", null), box = h("div", { class: "panel mt2 lanes-panel" }, h("h3", null, "Roles at the same time"),
      h("p", { class: "mute" }, "Shown only for a run started with concurrency on. The Verifier and the Modeller work beside the Designer; each posts checkpoints (ids, hashes, port lists, pass or fail per requirement, never the working files), and a role sees only the checkpoints its walls allow. This page shows all of them, as the owner."), body);
    function card(r) {
      var bits = [];
      Object.keys(r.detail || {}).forEach(function (k) { var v = r.detail[k]; bits.push(k + ": " + (Array.isArray(v) ? (v.length > 6 ? v.slice(0, 6).join(", ") + " ... (" + v.length + ")" : v.join(", ")) : String(v))); });
      return h("li", { class: "lane-card k-" + r.kind }, h("div", { class: "lane-head" }, h("strong", null, r.kind.replace(/_/g, " ")), h("span", { class: "src" }, " " + (r.at || "").slice(11) + " " + r.by + (r.snapshot ? "  snapshot " + r.snapshot : ""))),
        r.note ? h("div", null, "to " + r.to + ": " + r.note) : h("div", { class: "src" }, bits.join("; ")));
    }
    function refresh() {
      api("/api/live/lanes?id=" + encodeURIComponent(runId)).then(function (d) {
        body.textContent = "";
        if (!d.enabled) { add(body, h("p", { class: "mute" }, "This run has no checkpoints: it was not started with concurrency on.")); return; }
        var cols = ["verification", "design"].map(function (l) {
          var rows = d.checkpoints.filter(function (r) { return r.lane === l && r.kind !== "note"; });
          return h("div", { class: "lane-col" }, h("h4", null, d.lanes[l]), rows.length ? h("ol", { class: "lane-list" }, rows.map(card)) : h("p", { class: "mute" }, "Nothing posted yet."));
        });
        add(body, h("div", { class: "lane-grid" }, cols));
        var shared = d.checkpoints.filter(function (r) { return r.lane === "flow" && r.kind !== "note"; });
        add(body, [h("h4", { class: "mt2" }, d.lanes.flow), shared.length ? h("ol", { class: "lane-list" }, shared.map(card)) : h("p", { class: "mute" }, "Nothing posted yet.")]);
        var notes = d.checkpoints.filter(function (r) { return r.kind === "note"; });
        add(body, [h("h4", { class: "mt2" }, "Notes between roles"), notes.length ? h("ol", { class: "lane-list" }, notes.map(card)) : h("p", { class: "mute" }, "No notes.")]);
        var sm = d.summary || {};
        add(body, h("p", { class: "src mt" }, "snapshots: " + (sm.snapshots || 0) + ", superseded: " + (sm.superseded || 0) + ", refused posts: " + (sm.refused_posts || 0) + ", wall breaches: " + (sm.wall_breaches || 0) + ", lanes ran at the same time for " + (d.overlap_s || 0) + " s"));
      }, function () { body.textContent = ""; add(body, h("p", { class: "mute" }, "No design folder in this run yet.")); });
    }
    refresh();
    return { el: box, refresh: refresh };
  }
  function askPanel(runId) {
    var q = h("textarea", { rows: 2, maxlength: 500, class: "fullw", "aria-label": "Your question", placeholder: "for example: why did stage 2 run twice?" }), out = h("div", { "aria-live": "polite" }), hist = h("div", null);
    var box = h("div", { class: "panel mt2" }, h("h3", null, "Ask about this run"),
      h("p", { class: "mute" }, "A separate read-only model call answers from this run's records only (the same redacted records as this page); it cannot change the design or the run. Each answer lists the records it read and cited. Questions have their own small cap, apart from the run's budget. An answer is a model's reading, not a record: check the cited records."),
      q, h("button", { type: "button", class: "mt", on: { click: function () {
        if (!confirm("Ask this question? It makes one model call (Claude Code on the subscription by default).")) return;
        out.textContent = "Asking..."; post("/api/run/ask", { id: runId, question: q.value, confirm: "ask" }).then(function (j) {
          out.textContent = j.ok ? "" : "Not asked: " + (j.refused || j.error); if (j.ok) q.value = ""; load();
        }, function (e) { out.textContent = "Failed: " + e.message; });
      } } }, "Ask"), out, hist);
    function load() {
      api("/api/live/requests?id=" + encodeURIComponent(runId)).then(function (d) {
        hist.textContent = "";
        add(hist, d.qa.slice().reverse().map(function (r) {
          return h("div", { class: "qa" }, h("p", null, h("strong", null, "Q: "), r.q), h("p", null, h("strong", null, "A: "), r.a),
            h("p", { class: "src" }, "records read: " + (r.records_read || []).join(", ") + "; cited: " + ((r.cited || []).join(", ") || "none") + "; " + (r.model || "") + "; cost " + (r.cost_usd !== null && r.cost_usd !== undefined ? "$" + Number(r.cost_usd).toFixed(3) + " (provider-reported)" : r.plan_estimate_usd ? "$" + Number(r.plan_estimate_usd).toFixed(3) + " (plan estimate)" : "not reported") + "; " + r.when));
        }));
        add(hist, h("p", { class: "src" }, "questions: $" + d.qa_spent_usd.toFixed(2) + " of $" + d.qa_cap_usd.toFixed(2) + " cap, " + d.qa.length + " of " + d.qa_max + " asked"));
      });
    }
    load();
    return { el: box, refresh: load };
  }
  function consolePanel(runId) {
    var det = h("details", { class: "console mt2" }), sum = h("summary", null, "Console (closed by default; reads the run's output files only while open)"), pick = h("select", { "aria-label": "Step" }), lab = h("p", { class: "src" }), pre = h("pre", { class: "cmd console-out", tabindex: 0, "aria-label": "Console output" });
    var offset = null, cur = null, timer = null, started = false;
    add(det, [sum, h("p", { class: "mute" }, "The model's streamed output and tool calls (arguments summarised), Vivado's log, the simulator's and the formal tool's output, test runs. Prompts are never shown. Secrets are redacted. Scored or held-out runs show tool names and progress lines only."), h("div", { class: "toolbar" }, pick), lab, pre]);
    function poll() {
      if (!det.open || !document.body.contains(det)) return;                 // shut, or the page moved to another run: stop reading
      api("/api/console/steps?id=" + encodeURIComponent(runId)).then(function (d) {
        var keep = pick.value; pick.textContent = "";
        d.steps.slice().reverse().forEach(function (x) { pick.appendChild(h("option", { value: x.id }, (x.active ? "running: " : "") + x.label + "  [" + x.id + "]")); });
        if (!d.steps.length) { lab.textContent = "No console output yet."; return; }
        if (!started) { pick.value = (d.steps.filter(function (x) { return x.active; })[0] || d.steps[d.steps.length - 1]).id; started = true; }
        else if (keep) pick.value = keep;
        if (pick.value !== cur) { cur = pick.value; offset = null; pre.textContent = ""; }
        var q = "/api/console/read?id=" + encodeURIComponent(runId) + "&step=" + encodeURIComponent(cur) + (offset === null ? "" : "&offset=" + offset);
        return api(q).then(function (r) {
          lab.textContent = r.label + " | " + (r.active ? "running since " + new Date(r.started * 1000).toLocaleTimeString() : "ended") + " | source " + r.source + (r.restricted ? " | restricted: tool names and progress lines only" + (r.withheld ? " (" + r.withheld + " lines withheld)" : "") : "") + (r.tail_only && offset === null ? " | showing the last 256 KB" : "");
          if (r.lines.length) { var atEnd = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 20; pre.textContent += r.lines.join("\n") + "\n"; if (pre.textContent.length > 400000) pre.textContent = pre.textContent.slice(-300000); if (atEnd) pre.scrollTop = pre.scrollHeight; }
          offset = r.next_offset;
        });
      }).catch(function () {});
    }
    pick.addEventListener("change", poll);
    det.addEventListener("toggle", function () { if (det.open) poll(); });
    every(2000, function () { if (det.open && !document.hidden && document.body.contains(det)) poll(); });
    return { el: det, refresh: function () {} };
  }
  function pageLive() {
    var root = h("div", null, h("h1", null, "Live"), loading()), sel = state.liveRun || null, detail = h("div", { "aria-live": "polite" }), statusBox = h("div", { class: "panel mt2" }), mapBox = h("div", { class: "mt2" }), roundBox = h("div", null), panels = h("div", null), shown = null, parts = [], mapPanel = null, holder = h("div", null);
    main.textContent = ""; main.appendChild(root);
    function loadDetail() {
      if (!sel) { detail.textContent = ""; statusBox.textContent = ""; roundPanel(roundBox, {}); panels.textContent = ""; mapBox.textContent = ""; if (mapPanel) mapPanel.destroy(); mapPanel = null; shown = null; return; }
      if (shown !== sel) { shown = sel; if (mapPanel) mapPanel.destroy(); mapBox.textContent = ""; mapPanel = window.FdaStageMap.create({ h: h, s: s, api: api, runId: sel }); mapBox.appendChild(mapPanel.el); parts = [requestsPanel(sel), docsPanel(sel), lanesPanel(sel), askPanel(sel), consolePanel(sel)]; panels.textContent = ""; add(panels, parts.map(function (x) { return x.el; })); }
      else { parts.forEach(function (x) { x.refresh(); }); if (mapPanel) mapPanel.refresh(); }
      api("/api/live/summary?id=" + encodeURIComponent(sel)).then(function (s) { statusPanel(statusBox, s); roundPanel(roundBox, s); }, function () {});
      api("/api/live/run?id=" + encodeURIComponent(sel)).then(function (p) { detail.textContent = ""; add(detail, [h("h2", null, p.id + (p.name ? "  " + p.name : "")), runDetail(p)]); }, function (e) { detail.textContent = ""; add(detail, fail(e)); });
    }
    function load() {
      api("/api/live").then(function (d) {
        var list = h("div", null);
        add(list, [h("p", { class: "mute" }, "Every run directory in " + d.dir + ", whoever started it (this page or the command line). A run counts as working while one of its log files was written in the last 3 minutes; otherwise it is idle (finished, paused for an answer, stopped or crashed: the summary file says which). Refreshes every 5 s."),
          d.started.length ? [h("h2", null, "Started from this page"), table(["id", "status", "target", "run", "started", ""], d.started.map(function (r) {
            var b = r.status === "running" || r.status === "queued" ? h("button", { type: "button", on: { click: function () { if (confirm("Stop " + r.id + "? Its process group gets SIGTERM, then SIGKILL after 20 s.")) post("/api/run/stop", { id: r.id }).then(function (j) { alert(j.stopped ? j.note : j.refused); load(); }); } } }, r.status === "queued" ? "Cancel" : "Stop") : r.slot && r.slot.released === false ? "slot not released: check Health" : "";
            var what = r.status === "queued" ? "queued: waiting for a heavy slot" : r.step && r.status === "running" ? "running: " + r.step : r.status;
            return { cells: [r.id, what + (r.ended_why && /^not started/.test(r.ended_why) ? " (" + r.ended_why + ")" : "") + (r.exit_code !== null && r.exit_code !== undefined ? " (exit " + r.exit_code + ")" : ""), (r.summary || {}).target || "", r.run_id || "not found yet", r.started, b], onclick: r.run_id ? function () { sel = state.liveRun = r.run_id; loadDetail(); } : null };
          }))] : null,
          h("h2", null, "Runs"),
          d.runs.length ? table(["run", "design", "status", "stage", "visit", "cost", "budget", "last write"], d.runs.map(function (r) {
            return { cells: [r.id, r.name || "", stat(r.status === "active" ? "ok" : r.status === "finished" ? "unknown" : "warn"), r.stage || "", r.visit === null ? "" : String(r.visit), usd(r.cost.reported_usd), usd(r.cost.budget_usd), age(r.last_write_age_s)], onclick: function () { sel = state.liveRun = r.id; loadDetail(); } };
          }), { num: [4] }) : h("p", null, "No run directories yet."), h("p", { class: "mute" }, "Click a run for its stages, gates and audit log.")]);
        var newest = d.started[0];
        if (!sel && newest && newest.run_id) sel = state.liveRun = newest.run_id;
        var dead = newest && newest.status === "ended" && newest.run_id === sel && newest.exit_code !== 0 && newest.exit_code !== undefined && newest.exit_code !== null
          && d.runs.some(function (r) { return r.id === sel && r.status !== "finished"; });
        var waiting = d.started.filter(function (r) { return r.status === "queued"; })[0];
        if (waiting) list.insertBefore(h("div", { class: "banner", id: "queued" }, h("strong", null, "Queued: waiting for a heavy slot. "), (waiting.why || "") + " It starts by itself; keep this Navigator running. Cancel it in the table below."), list.firstChild);
        if (dead) list.insertBefore(h("div", { class: "banner", role: "alert" }, h("strong", null, "The run's process has ended without finishing"), " (exit " + newest.exit_code + "). Nothing is running now, even if a step below still says it is. Its output is in " + newest.log + "."), list.firstChild);
        if (!holder.parentNode) { root.textContent = ""; add(root, [h("h1", null, "Live"), roundBox, holder, mapBox, statusBox, detail, panels]); }
        holder.textContent = ""; holder.appendChild(list); loadDetail();
      }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Live"), fail(e)]); });
    }
    load();
    every(5000, function () { if (!document.hidden) load(); });
  }

  /* ---------- start a run ---------- */
  function pageStart() {
    var root = h("div", null, h("h1", null, "Start"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/start/options").then(function (o) {
      var f = state.start = state.start || { kind: "task", harness: "claude_code", effort: "medium", usd: o.default_usd, arms: ["H1"], components: [], request: "", profile: "standard", switches: {}, settings: null };
      var out = h("div", { class: "panel", "aria-live": "polite" });
      function sel(label, opts, cur, on) { return h("label", null, label + " ", h("select", { on: { change: function () { on(this.value); } } }, opts.map(function (x) { return h("option", { value: x, selected: x === cur }, x); }))); }
      function profileBlock() {
        var cur = o.profiles.filter(function (p) { return p.name === f.profile; })[0] || o.profiles[0];
        var ov = Object.keys(f.switches).length;
        var drawer = h("details", { class: "drawer" }, h("summary", null, "Switches of this profile (" + (ov ? ov + " changed" : "none changed") + ")"),
          h("p", { class: "mute" }, "Each switch is one verification method or reliability structure. A change is passed to the run as --set <switch>=<value> and recorded with the profile. A switch marked 'recorded only' is stored with the run; the flow does not run it yet. A value below a V3 floor is refused."),
          o.switches.map(function (w) {
            var base = cur.switches[w.name], val = (w.name in f.switches) ? f.switches[w.name] : base, ctl;
            if (w.kind === "bool") ctl = h("input", { type: "checkbox", checked: !!val, on: { change: function () { setSw(w.name, this.checked, base); } } });
            else if (w.kind === "int") ctl = h("input", { type: "number", min: String(w.lo), max: String(w.hi), value: String(val), on: { change: function () { setSw(w.name, parseInt(this.value, 10), base); } } });
            else ctl = h("select", { on: { change: function () { setSw(w.name, this.value, base); } } }, w.choices.map(function (c) { return h("option", { value: c, selected: c === val }, c); }));
            return h("label", { class: "inl", title: w.doc }, w.name + " ", ctl, h("span", { class: "mute" }, (val !== base ? "  (profile: " + base + ")" : "") + (w.wired ? "" : "  recorded only")));
          }));
        return h("fieldset", { class: "fullrow" }, h("legend", null, "Verification profile"),
          sel("Profile", o.profiles.map(function (p) { return p.name; }), f.profile, function (v) { f.profile = v; f.switches = {}; render(); }),
          h("p", null, cur.summary), h("p", { class: "mute" }, "Expected " + cur.extra_time), drawer);
      }
      function targetBlock() {
        var t = o.target, cur = t.choices.filter(function (c) { return c.value === (f.target || t.default); })[0] || t.choices[0];
        return h("fieldset", { class: "fullrow" }, h("legend", null, "Target"),
          h("label", null, "Target ", h("select", { on: { change: function () { f.target = this.value; render(); } } },
            t.choices.map(function (c) { return h("option", { value: c.value, selected: c.value === cur.value }, c.label); }))),
          h("p", { class: "mute" }, cur.note));
      }
      function setSw(name, v, base) { if (v === base) delete f.switches[name]; else f.switches[name] = v; render(); }
      function settingsNote() {
        return h("p", { class: "mute fullrow" }, "Settings (board, part, speed grade, reference clocks, I/O standards, PHYs, interfaces, profile) are proposed by the agent from the task folder and asked as the first questions of the run: each with the proposed value as the default and its source as the reason. Answer them on the Live page; a setting with no value must be given.");
      }
      function permPicker() {
        var name = f.kind === "task" ? f.task : f.kind === "project" ? f.project : f.kind === "change" ? "" : "given_services", sv = (o.permissions.defaults[name] || o.permissions.defaults[""] || {});
        if (f.kind === "change") sv = { mode: "auto" };
        var opts = [h("option", { value: "", selected: !f.permMode }, f.kind === "change" ? "auto, or the one you saved for this design" : "saved for this project: " + (sv.mode || "ask") + (sv.saved ? "" : " (the default)"))].concat(o.permissions.modes.map(function (m) { return h("option", { value: m.name, selected: f.permMode === m.name }, m.label + " (this run only)"); }));
        return h("label", { class: "fullrow" }, "Permission mode ", h("select", { "aria-label": "Permission mode", on: { change: function () { f.permMode = this.value; render(); } } }, opts),
          h("span", { class: "mute" }, "  " + (o.permissions.modes.filter(function (m) { return m.name === (f.permMode || sv.mode || "ask"); })[0] || { plain: "" }).plain + " Set per project on the "), h("a", { href: "#/permissions" }, "Permissions page"), ".");
      }
      /* brief 261: any combination of the three services. A service that is off takes an artefact you give, locked for the whole run. */
      var KINDS = [["task", "Build from a spec", "All three services on: the agent captures the requirements with you, designs the RTL and verifies it. Pick a task."],
        ["verify", "Verify existing RTL", "You have RTL. The agent takes the requirements in (with you, from your specification), writes and runs a thorough test bench from the specification alone, and never touches your RTL. A failing check is reported as a finding with a replay command; nothing is repaired. Simulation only; the run ends after stage 2."],
        ["services", "Choose services", "Switch requirements capture, design and verification on or off in any combination. A service that is off needs the artefact you give for it; it is locked for the whole run."],
        ["change", "Change a finished design", "Pick a design that an earlier run finished and say what to change. The agent works on a copy, starts at the stage the change needs, runs every later stage again and writes a new bitstream. The earlier run stays as it is."],
        ["project", "Change a managed project", "Resume a managed project to make one change request."]];
      var SVC = [["req", "Requirements capture", "specs", "given_spec", "Specification"], ["design", "Design", "rtl", "given_rtl", "RTL folder"], ["verif", "Verification", "tests", "given_tests", "Test folder (an empty one means unverified)"]];
      function givenFields(fields) {
        var sv = f.kind === "verify" ? { req: true, design: false, verif: true } : (f.svc = f.svc || { req: true, design: false, verif: true });
        f.pick = f.pick || {};
        var S = o.services, inp = o.inputs, why = null, parts = [];
        if (!o.boards.length) why = "no board is available";
        fields.push(h("p", { class: "fullrow" }, h("b", null, "Inputs area: "), h("span", { class: "mono" }, o.inputs_dir + "/"), " (specifications, RTL folders and test folders are chosen from here)."));
        SVC.forEach(function (x) {
          var on = sv[x[0]];
          if (f.kind === "services") fields.push(h("label", { class: "inl fullrow" }, h("input", { type: "checkbox", checked: on, on: { change: function () { f.svc[x[0]] = this.checked; render(); } } }), " " + x[1] + " on"));
          parts.push(on ? S.on[x[0]] : S.off[x[0]]);
          var key = on ? (x[0] === "req" ? "spec_file" : null) : x[3], list = on ? (x[0] === "req" ? inp.specs : []) : inp[x[2]];
          if (!key) { fields.push(h("p", { class: "mute fullrow" }, x[1] + " on: " + S.on[x[0]] + ".")); return; }
          var cur = f.pick[key] && list.indexOf(f.pick[key]) >= 0 ? f.pick[key] : ""; f.pick[key] = cur;
          fields.push(h("label", { class: "fullrow" }, (on ? "Plain-English specification to capture the requirements from" : x[1] + " off, so you supply: " + x[4]) + " ",
            h("select", { "aria-label": x[4], on: { change: function () { f.pick[key] = this.value; render(); } } }, [h("option", { value: "" }, list.length ? "choose..." : "nothing in " + o.inputs_dir + " fits")].concat(list.map(function (v) { return h("option", { value: v, selected: v === cur }, v); })))));
          fields.push(h("p", { class: "mute fullrow" }, on ? "" : "What happens: " + S.off[x[0]] + ". You supply " + S.supply[x[0]]));
          if (!cur && !why) why = "choose " + x[4].toLowerCase() + " (the " + x[0] + " service is " + (on ? "on and needs the specification to start from" : "off, so its artefact is yours to give") + ")";
        });
        if (!o.boards.length) why = "no board is available";
        var line = parts.join("; "); line = line.charAt(0).toUpperCase() + line.slice(1) + ".";
        fields.push(h("p", { class: "fullrow", "aria-live": "polite" }, h("b", null, "This run will: "), line, !sv.design || !sv.verif ? " It is simulation only and ends after the simulation stage with a findings report." : ""));
        if (why) fields.push(h("p", { class: "banner fullrow" }, "Cannot start yet: " + why + "."));
        f.invalid = why;
        if (!f.board) f.board = o.boards.indexOf("nexys_a7_100t") >= 0 ? "nexys_a7_100t" : o.boards[0];
        fields.push(sel("Board", o.boards, f.board, function (v) { f.board = v; render(); }), sel("Verification level the Verifier reaches", ["V1", "V2", "V3"], f.vlevel || "V2", function (v) { f.vlevel = v; }));
      }
      /* brief 477: change a finished design. The start button wakes only for the plan of exactly these words. */
      var C = o.change, planBox = h("div", { class: "fullrow", id: "change-plan", "aria-live": "polite" });
      function changeKey() { return JSON.stringify([f.run, f.chg || "", f.from === undefined ? null : f.from]); }
      function changeBody() { return { run: f.run, request: f.chg || "", from_stage: f.from === undefined ? null : f.from }; }
      function planReady() { return !!(f.plan && f.plan.ok && f.planKey === changeKey()); }
      function drawPlan() {
        planBox.textContent = "";
        if (go && f.kind === "change") { go.disabled = !planReady(); go.title = go.disabled ? "Look at the plan first" : ""; }
        if (!f.plan || f.planKey !== changeKey()) return;
        var p = f.plan;
        if (!p.ok) { add(planBox, h("div", { class: "banner" }, h("strong", null, p.asks ? "The agent needs to know more. " : "This change cannot start. "), p.asks || p.refused)); return; }
        add(planBox, [h("h3", null, "The agent would start at: " + p.enters), h("ul", null, p.why.map(function (w) { return h("li", null, w); })),
          p.notes.length ? h("div", { class: "banner" }, p.notes.map(function (n) { return h("p", null, n); })) : null,
          h("dl", null, h("dt", null, "runs again"), h("dd", null, p.again.join(", ")), h("dt", null, "kept from the earlier run"), h("dd", null, p.kept.join(", ") || "nothing"),
            h("dt", null, "not done"), h("dd", null, "nothing is loaded onto a board")),
          h("details", null, h("summary", null, "The command"), h("pre", { class: "cmd" }, p.command.map(function (a) { return /[\s<>]/.test(a) ? "\"" + a + "\"" : a; }).join(" ")))]);
      }
      function changeFields(fields) {
        var ok = C.runs.filter(function (r) { return !r.cannot; });
        if (!ok.some(function (r) { return r.id === f.run; })) f.run = ok.length ? ok[0].id : null;
        var box = h("textarea", { id: "change-request", rows: 4, class: "fullw", maxlength: C.max_chars, placeholder: "For example: add 0.3 ns of clock uncertainty for setup, so that timing keeps some margin. Do not change the RTL.", on: { input: function () { f.chg = this.value; drawPlan(); } } });
        box.value = f.chg || "";
        fields.push(h("label", { class: "fullrow" }, "Finished design ", h("select", { id: "change-run", on: { change: function () { f.run = this.value; render(); } } },
          C.runs.map(function (r) { return h("option", { value: r.id, disabled: !!r.cannot, selected: r.id === f.run }, r.name + "  (" + r.id + ", " + r.board + (r.built ? ", built" : "") + ")" + (r.cannot ? "  cannot be changed: " + r.cannot : "")); }))),
          ok.length ? null : h("p", { class: "banner fullrow" }, "No run on this PC can be changed yet. Finish one from Your request first."),
          h("label", { class: "fullrow" }, "What should change? ", box),
          h("label", { class: "fullrow" }, "Where to start ", h("select", { id: "change-from", on: { change: function () { f.from = this.value === "" ? null : parseInt(this.value, 10); drawPlan(); } } },
            [h("option", { value: "" }, "let the agent decide")].concat(C.stages.map(function (s) { return h("option", { value: String(s.value), selected: s.value === f.from }, s.label); })))),
          h("button", { type: "button", id: "change-look", disabled: !ok.length, on: { click: function () {
            var key = changeKey(), b = this; b.disabled = true; planBox.textContent = "Asking the agent for its plan (nothing starts)";
            post("/api/change/plan", changeBody()).then(function (j) { b.disabled = false; f.plan = j; f.planKey = key; drawPlan(); }, function (e) { b.disabled = false; planBox.textContent = ""; add(planBox, fail(e)); });
          } } }, "Show the plan"), planBox);
      }
      var go = null;
      function render() {
        var models = o.models[f.harness] || [];
        if (models.indexOf(f.model) < 0) { f.model = models[0] || ""; f.modelPicked = false; }
        if (f.kind === "change" && !f.modelPicked && models.indexOf("claude-sonnet-5-5") >= 0) f.model = "claude-sonnet-5-5";       /* the default of Your request */
        var fields = [h("label", null, "What do you want to do? ", h("select", { "aria-label": "Workflow", on: { change: function () { f.kind = this.value; render(); } } }, KINDS.map(function (k) { return h("option", { value: k[0], selected: k[0] === f.kind }, k[1]); }))),
          h("p", { class: "mute fullrow" }, KINDS.filter(function (k) { return k[0] === f.kind; })[0][2])];
        if (f.kind === "task") {
          if (!f.task) f.task = o.tasks[0];
          if (!f.board) f.board = o.boards.indexOf("nexys_a7_100t") >= 0 ? "nexys_a7_100t" : o.boards[0];
          fields.push(sel("Task", o.tasks, f.task, function (v) { f.task = v; render(); }), sel("Board", o.boards, f.board, function (v) { f.board = v; render(); }),
            h("fieldset", null, h("legend", null, "Harness arms (none ticked = the A0 baseline)"), o.arms.map(function (a) { return h("label", { class: "inl" }, h("input", { type: "checkbox", checked: f.arms.indexOf(a) >= 0, on: { change: function () { var i = f.arms.indexOf(a); if (this.checked && i < 0) f.arms.push(a); if (!this.checked && i >= 0) f.arms.splice(i, 1); } } }), a); }), h("p", { class: "mute" }, o.arm_note)));
        } else if (f.kind === "project") {
          var names = o.projects.map(function (p) { return p.name; });
          if (!f.project) f.project = names[0];
          var cl = o.owned_components[f.project] || [], whyNot = (o.projects.filter(function (p) { return p.name === f.project; })[0] || {}).cannot_resume;
          fields.push(sel("Managed project", names, f.project, function (v) { f.project = v; f.components = []; render(); }),
            h("fieldset", null, h("legend", null, "Components the request may touch (none ticked: the agent resolves the scope from the request)"), cl.map(function (c) { return h("label", { class: "inl" }, h("input", { type: "checkbox", checked: f.components.indexOf(c.name) >= 0, on: { change: function () { var i = f.components.indexOf(c.name); if (this.checked && i < 0) f.components.push(c.name); if (!this.checked && i >= 0) f.components.splice(i, 1); } } }), c.name); })),
            h("label", null, "Change request ", h("input", { type: "text", class: "fullw", value: f.request, maxlength: 400, on: { input: function () { f.request = this.value; } } })));
          if (whyNot) fields.push(h("div", { class: "banner fullrow", id: "cannot-resume" }, h("strong", null, "This project cannot be changed from here. "), whyNot + "."));
        }
        if (f.kind === "change") changeFields(fields);
        if (f.kind === "verify" || f.kind === "services") { givenFields(fields); if (f.kind === "verify" || f.svc.req) fields.push(askFormBox(o, f)); }
        if (f.kind === "task") { fields.push(profileBlock(), targetBlock(), settingsNote()); }
        fields.push(sel("Harness", ["claude_code", "deepagents"], f.harness, function (v) { f.harness = v; render(); }), sel("Model (from the resolved table)", models, f.model, function (v) { f.model = v; f.modelPicked = true; }),
          sel("Effort", o.efforts, f.effort, function (v) { f.effort = v; }),
          permPicker(),
          h("label", null, "Budget (USD, at most " + o.max_usd + ") ", h("input", { type: "number", min: "0.1", max: String(o.max_usd), step: "0.1", value: String(f.usd), on: { input: function () { f.usd = parseFloat(this.value); } } })));
        go = h("button", { type: "button", on: { click: function () {
          var body = { kind: f.kind, harness: f.harness, model: f.model, effort: f.effort, max_usd: f.usd, confirm: "start" };
          if (f.kind === "task") { body.task = f.task; body.board = f.board; body.arms = f.arms; body.profile = f.profile; body.switches = f.switches; body.target = f.target || o.target.default; }
          else if (f.kind === "change") { var cb = changeBody(); body.run = cb.run; body.request = cb.request; body.from_stage = cb.from_stage; body.shown_stage = f.plan.stage; body.queue = true; }
          else if (f.kind === "project") { body.project = f.project; body.components = f.components; body.request = f.request; }
          else { body.kind = "given"; body.services = f.kind === "verify" ? { req: true, design: false, verif: true } : f.svc; body.board = f.board; body.arms = f.arms; body.verif_level = f.vlevel || "V2";
            var sv2 = body.services, pk = f.pick; if (sv2.req) { body.spec_file = pk.spec_file; body.ask_form = f.shortForm ? "choices" : "proposed"; } else body.given_spec = pk.given_spec;
            if (!sv2.design) body.given_rtl = pk.given_rtl; if (!sv2.verif) body.given_tests = pk.given_tests; }
          if (f.permMode) body.permissions = { mode: f.permMode, overrides: {} };
          if (!confirm("Start this run? It spends up to $" + f.usd + " (provider-reported), takes a heavy slot, and runs until it ends or you stop it.")) return;
          go.disabled = true; out.textContent = "Starting";
          post("/api/run/start", body).then(function (j) { out.textContent = ""; go.disabled = false;
            if (j.started) { add(out, [h("h3", null, "Started " + j.id), h("p", null, "process " + j.record.pid + ", slot job: " + (j.record.slot.job || "")), h("p", null, h("a", { href: "#/live" }, "Watch it on the Live page"))]); }
            else if (j.queued) add(out, [h("h3", null, "Queued: both heavy slots are busy"), h("p", null, j.why), h("p", null, j.note), h("p", null, h("a", { href: "#/live" }, "See it on the Live page"))]);
            else add(out, h("div", { class: "banner" }, h("strong", null, "Refused: nothing was started. "), j.refused)); }, function (e) { go.disabled = false; out.textContent = ""; add(out, fail(e)); });
        } } }, "Start the run");
        if ((f.kind === "verify" || f.kind === "services") && f.invalid) { go.disabled = true; go.title = f.invalid; }
        if (f.kind === "project" && whyNot) { go.disabled = true; go.title = whyNot; }
        form.textContent = ""; add(form, [h("div", { class: "formgrid" }, fields), go]);
        if (f.kind === "change") drawPlan();
      }
      var form = h("div", null);
      var u = o.usage;
      root.textContent = "";
      add(root, [h("h1", null, "Start"),
        h("p", { class: "mute" }, "Starts the agent's own command line with the same guards, then shows it on the Live page. " + o.never + "."),
        h("div", { class: "kpi" }, h("div", null, h("b", null, u.percent === undefined ? "unknown" : u.percent + "%"), "weekly usage (stop at " + o.usage_stop_pct + "%)"), h("div", null, h("b", null, String(o.started.filter(function (r) { return r.status === "running"; }).length)), "navigator runs going (limit " + o.active_limit + ")"),
          o.slots.map(function (l) { return h("div", null, h("b", null, l.status === "ok" ? "free" : "held"), l.title); })),
        h("ul", null, o.guards.map(function (g) { return h("li", null, g); })),
        form, out]);
      render();
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Start"), fail(e)]); });
  }


  /* ---------- examples (brief 195): re-run a pinned example and compare it with its reference runs ---------- */
  function rng(sp, d) { return sp ? num(sp.min, d) + " / " + num(sp.median, d) + " / " + num(sp.max, d) : "not recorded"; }
  function pageExamples() {
    var root = h("div", null, h("h1", null, "Examples"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/examples").then(function (o) {
      var out = h("div", { class: "panel", "aria-live": "polite" });
      var cmp = h("div", { "aria-live": "polite" });
      function badge(ok) { return h("span", { class: "st " + (ok ? "ok" : "fail") }, ok ? "OK" : "FAIL"); }
      var pre = h("div", { class: "panel" }, h("h2", null, "Pinned setup"),
        h("p", { class: "mute" }, "A re-run is allowed only when every pin below holds on this PC. The model is " + o.pins.cc_model + " (interview oracle " + o.pins.oracle_cc_model + ") on Claude Code " + o.pins.claude_cli_version +
          ", the " + o.pins.harness_arm + " harness arm, verification level " + o.pins.verif_level + ", stopping after stage " + o.pins.stop_after + " (timing closure), board " + o.pins.board + ", Vivado " + o.pins.vivado_version + ". Seeds: " + o.pins.seeds + "."),
        table(["check", "status", "what was found"], o.preflight.checks.map(function (c) { return [c.name, badge(c.ok), c.detail]; }), {}));
      function refTable(ex) {
        return table(["run", "hidden tests", "RTL hash", "LUT", "FF", "setup slack ns", "repair loops", "tokens", "cost USD", "wall s"], ex.runs.map(function (r) {
          return [r.id, r.tests + (r.hidden_pass ? " pass" : " FAIL"), h("span", { class: "mono" }, r.rtl || "-"), num(r.lut), num(r.ff), num(r.wns_ns, 3), num(r.repair_visits), num(r.tokens), num(r.cost_usd, 2), num(r.wall_s, 0)];
        }), { num: [3, 4, 5, 6, 7, 8, 9] });
      }
      function showCompare(rid) {
        cmp.textContent = ""; add(cmp, loading("Comparing"));
        api("/api/examples/compare?id=" + encodeURIComponent(rid)).then(function (c) { cmp.textContent = ""; add(cmp, compareView(c)); }, function (e) { cmp.textContent = ""; add(cmp, fail(e)); });
      }
      var cards = o.examples.map(function (ex) {
        var sm = ex.summary;
        var mine = o.runs.filter(function (r) { return r.example === ex.name; });
        var go = h("button", { type: "button", disabled: !o.preflight.ok, title: o.preflight.ok ? "" : "a pin does not hold: see the table above", on: { click: function () {
          if (!confirm("Re-run '" + ex.title + "' with the pinned setup? It spends up to $" + o.max_usd + " (the plan's estimate), takes a heavy slot, and takes about " + (sm ? Math.round(sm.wall_s.median / 60) + " minutes (reference median)" : "an unknown time") + ".")) return;
          go.disabled = true; out.textContent = "Starting";
          post("/api/run/start", { kind: "example", example: ex.name, max_usd: o.max_usd, confirm: "start" }).then(function (j) { out.textContent = ""; go.disabled = !o.preflight.ok;
            if (j.started) add(out, [h("h3", null, "Started " + j.id), h("p", null, "Watch it on the "), h("a", { href: "#/live" }, "Live page"), h("p", { class: "mute" }, "When it ends, its result appears below under 'Compare a finished run'.")]);
            else add(out, h("div", { class: "banner" }, h("strong", null, "Refused: nothing was started. "), j.refused)); }, function (e) { go.disabled = false; out.textContent = ""; add(out, fail(e)); });
        } } }, "Re-run with the pinned setup");
        var pick = mine.length ? h("label", null, "Compare a finished run ", h("select", { on: { change: function () { if (this.value) showCompare(this.value); } } }, [h("option", { value: "" }, "choose")].concat(mine.map(function (r) { return h("option", { value: r.id }, r.id + (r.hidden_pass ? " (pass)" : " (hidden tests failed)")); })))) : h("span", { class: "mute" }, "No re-run of this example is on this PC yet.");
        return h("div", { class: "panel mt" }, h("h2", null, ex.title), h("p", { class: "mute" }, ex.kind + ": " + ex.covers + ". Task " + ex.task + " (a development task)."),
          sm ? h("div", { class: "kpi" }, h("div", null, h("b", null, sm.n), "reference runs"), h("div", null, h("b", null, sm.hidden_pass), "hidden tests passed"), h("div", null, h("b", null, sm.distinct_rtl), "different RTL texts in " + sm.n + " runs"),
            h("div", null, h("b", null, Math.round(sm.wall_s.median / 60) + " min"), "wall time, median (range " + Math.round(sm.wall_s.min / 60) + " to " + Math.round(sm.wall_s.max / 60) + ")"), h("div", null, h("b", null, "$" + num(sm.cost_usd.median, 2)), "plan estimate, median (range " + num(sm.cost_usd.min, 2) + " to " + num(sm.cost_usd.max, 2) + ")")) : h("p", { class: "banner" }, "No reference runs are recorded for this example."),
          sm ? refTable(ex) : null, h("div", { class: "toolbar mt" }, go, pick));
      });
      root.textContent = "";
      var u = o.usage;
      add(root, [h("h1", null, "Examples"),
        h("p", null, "Each example is a development task the agent builds from a plain-language request, with its tools and a hidden test bench. The reference runs below were made with the pinned setup. Re-run one and the page shows, side by side, what should match (the tools, for the same RTL) and what should vary (the model's own output), with the bench's verdict. The command line does the same: ", h("code", null, o.command), " then ", h("code", null, o.compare_command), "."),
        h("div", { class: "kpi" }, h("div", null, h("b", null, u.percent === undefined ? "unknown" : u.percent + "%"), "weekly usage"), h("div", null, h("b", null, "$" + o.max_usd), "cost cap per run (plan estimate)"),
          o.slots.map(function (l) { return h("div", null, h("b", null, l.status === "ok" ? "free" : "held"), l.title); })),
        h("ul", null, o.guards.map(function (g) { return h("li", null, g); })), pre, cards, out, h("h2", { class: "mt" }, "Comparison"), cmp,
        h("h2", { class: "mt" }, "What this does not promise"), h("ul", null, o.limits.map(function (l) { return h("li", null, l); }))]);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Examples"), fail(e)]); });
  }
  function compareView(c) {
    var lf = c.like_for_like, oc = c.outcome, d = c.deterministic;
    var parts = [h("h3", null, c.example + ", run " + c.run_id + ", against " + c.references + " reference runs"),
      lf.same ? h("p", { class: "mute" }, "Same pinned setup as the references.") : h("div", { class: "banner" }, h("strong", null, "Not like for like. "), Object.keys(lf.differences).map(function (k) { return k + ": run " + lf.differences[k].run + ", references " + lf.differences[k].references.join(", ") + ". "; }).join(""), lf.waived.length ? "Waived: " + lf.waived.join(", ") + "." : ""),
      h("h3", { class: "mt" }, "Outcome: what matters"),
      h("p", null, h("b", null, oc.tests + " hidden tests " + (oc.hidden_pass ? "pass" : "FAIL") + ". "), oc.verdict + " (references passed " + oc.references_passed + "). The agent's own gates: " + (oc.internal_pass ? "passed" : "did not all pass") + "; references " + oc.references_internal + "."),
      table(["measure", "this run", "reference min / median / max", "where"], oc.spread.map(function (r) { return [r.label + (r.unit ? " (" + r.unit + ")" : ""), num(r.run), rng(r.reference, r.unit === "ns" ? 3 : 0), r.where]; }), { num: [1] }),
      h("h3", { class: "mt" }, "Deterministic given the same inputs"),
      h("p", { class: "mute" }, "RTL hash " + (d.rtl_sha256 ? d.rtl_sha256.slice(0, 16) : "none") + "; references with the same RTL: " + (d.matching_references.length ? d.matching_references.join(", ") : "none") + "."),
      d.note ? h("p", { class: "banner" }, d.note) : null,
      d.matching_references.length ? table(["tool result", "this run", "verdict"], d.rows.filter(function (r) { return r.verdict; }).map(function (r) { return [r.label, typeof r.run === "object" ? "per test" : num(r.run), r.verdict]; }), {}) : null,
      h("h3", { class: "mt" }, "Varies with the model"),
      table(["what", "this run", "reference min / median / max", "where"], c.varies.map(function (r) { return r.field === "rtl_same" ? [r.label, r.run ? r.run.slice(0, 12) : "none", (r.reference || []).map(function (x) { return x.slice(0, 12); }).join(", "), r.where] : [r.label + (r.unit ? " (" + r.unit + ")" : ""), num(r.run, r.digits), rng(r.reference, r.digits), r.where]; }), { num: [1] }),
      h("p", { class: "src" }, "record: " + c.result_file)];
    return h("div", { class: "panel" }, parts);
  }

  /* ---------- board (locked, read-only) ---------- */
  function pageBoard() {
    var root = h("div", null, h("h1", null, "Board"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/board").then(function (d) {
      root.textContent = "";
      add(root, [h("h1", null, "Board"), h("p", { class: "mute" }, "Read-only actions on a board attached to this PC. Each one takes board.lock and a heavy slot, reads, and releases both. None of them programs a device, writes a register, sets a hardware property, or touches the laser, the flash or the eFUSE."),
        h("div", { class: "kpi" }, h("div", null, h("b", null, d.lock.held ? "held" : "free"), "board.lock" + (d.lock.held ? ": " + d.lock.held_by : ""))),
        d.permission && d.permission.result === "deny" ? h("div", { class: "banner" }, h("strong", null, "Board actions are off. "), "The saved permission settings (" + d.permission.by + ") deny read-only board actions. Change them on the ", h("a", { href: "#/permissions" }, "Permissions page"), ".") : null,
        d.boards.length ? d.boards.map(function (b) {
          var res = h("div", { "aria-live": "polite" });
          var btns = b.actions.map(function (a) { return h("button", { type: "button", title: "takes board.lock and a heavy slot; a Vivado session of up to a minute", on: { click: function (ev) {
            var bt = ev.target; if (!confirm("Run '" + d.titles[a] + "' on " + b.board + "? It takes board.lock and a heavy slot, starts hw_server and Vivado's hardware manager, reads, and releases both.")) return;
            bt.disabled = true; res.textContent = "Running: this starts Vivado and can take a minute";
            post("/api/board/run", { board: b.board, action: a, confirm: "read" }).then(function (j) { bt.disabled = false; res.textContent = ""; add(res, boardResult(j)); }, function (e) { bt.disabled = false; res.textContent = ""; add(res, fail(e)); }); } } }, d.titles[a]); });
          return h("div", { class: "panel mt" }, h("h2", null, b.board), h("p", { class: "mute" }, [b.part, b.device, b.power ? b.power + " power" : null, b.cable ? "cable " + b.cable : null, b.profile ? "register profile: " + b.profile : "no register profile (targets and SYSMON only)"].filter(Boolean).join(", ")),
            b.note ? h("p", { class: "banner" }, b.note) : null, h("div", { class: "toolbar" }, btns), b.last ? h("p", { class: "src" }, "last: " + b.last.action + " at " + b.last.checked_at + (b.last.ok ? "" : " (did not complete)")) : null, res);
        }) : h("p", null, "boards.yaml lists no board. Run flow/hw_discover.py."),
        h("ul", { class: "mute" }, d.rules.map(function (r) { return h("li", null, r); }))]);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Board"), fail(e)]); });
  }
  function boardResult(j) {
    if (j.refused) return h("div", { class: "banner" }, h("strong", null, "Refused: nothing ran. "), j.refused);
    var out = [h("h3", null, j.title + ": " + (j.ok ? "done" : "did not complete")), j.error ? h("div", { class: "banner" }, j.error) : null,
      (j.section_errors || []).map(function (e) { return h("p", { class: "banner" }, e.section + ": " + e.what); })];
    if (j.targets) out.push(h("h3", { class: "mt" }, "JTAG targets" + (j.targets_complete ? "" : " (list incomplete)")), j.targets.length ? table(["cable", "this board", "devices", "error"], j.targets.map(function (t) { return [t.uid, t.mine ? "yes" : "", t.devices.map(function (d) { return d.device + " " + d.part + " " + d.idcode; }).join("; "), t.error || ""]; })) : h("p", null, "none seen"));
    if (j.sysmon) out.push(h("h3", { class: "mt" }, "SYSMON: " + j.sysmon.verdict), j.sysmon.channels.length ? table(["channel", "value", "min", "max", "inside"], j.sysmon.channels.map(function (c) { return [c.name, String(c.value), c.min === null ? "" : String(c.min), c.max === null ? "" : String(c.max), c.inside ? "yes" : "NO"]; }), { num: [1, 2, 3] }) : null,
      h("p", { class: "src" }, "limits: " + j.sysmon.roc_source + ". " + j.sysmon.caveat));
    if (j.design && Object.keys(j.design).length) out.push(h("h3", { class: "mt" }, "Loaded design"), h("dl", null, Object.keys(j.design).filter(function (k) { return typeof j.design[k] === "string"; }).map(function (k) { return [h("dt", null, k), h("dd", { class: "mono" }, j.design[k])]; }),
      j.design.features_set ? [h("dt", null, "FEATURES set"), h("dd", null, j.design.features_set.join(", "))] : null));
    if (j.link && j.link.bits) out.push(h("h3", { class: "mt" }, "Link: " + (j.link.link_up ? "up" : "not up")), table(["signal", "bit"], Object.keys(j.link.bits).map(function (k) { return [k, String(j.link.bits[k])]; })), h("p", { class: "src" }, j.link.note));
    out.push(h("p", { class: "src" }, "locks: " + (j.locks ? "board.lock released " + (j.locks.released ? j.locks.released.board_lock : "") + ", heavy slot released " + (j.locks.released ? j.locks.released.slot : "") : "") + "; " + (j.seconds || 0) + " s"));
    return out;
  }

  /* ---------- traceability (brief 116) ---------- */
  var TRACE_METHODS = [["sim_test", "sim test"], ["uvm_test", "UVM"], ["assertion", "SVA"], ["formal", "formal"], ["formal_lean", "Lean"], ["coverage_bin", "coverage"], ["timing", "timing"], ["sim_measurement", "sim measure"], ["board_measurement", "board"], ["review", "review"]];
  var TRACE_STATE = { verified: "verified", fail: "FAILS", not_run: "not run", not_in_run: "not in the recorded run", skipped: "skipped in the recorded run", stale: "stale", bounded: "bounded only", no_measurement: "no measurement", unapproved: "proved, statement not approved" };
  var TRACE_TIER = { kernel_only: "kernel only", compiled_decision_procedure: "kernel plus a compiled decision procedure", unsound: "unsound" };
  var TRACE_LINK = { rtl_generated: "RTL-generated model", transcription_tested: "transcription tested", transcription_untested: "transcription untested", model_only: "no RTL link" };
  function traceStatus(i) {
    var t = i.status === "unapproved" ? "statement not approved" : i.status === "not_in_run" ? "not in the recorded run" : i.status.replace("_", " ");
    if (i.method === "formal_lean" && i.lean) t += " [" + [i.status === "pass" ? (i.lean.approver_kind === "agent_delegated" ? "statement accepted on delegation, not a human approval" : "statement approved by a human") : "", TRACE_TIER[i.lean.tier] || "no build", TRACE_LINK[i.lean.rtl_link] || "no RTL link", (i.lean.build_source || "").replace(" (not re-run)", "")].filter(Boolean).join("; ") + "]";
    return t;
  }
  function traceState(r) {
    var t = TRACE_STATE[r.state] || r.state;
    if (r.state === "verified" && r.external && !r.hardware_verified) return "passes without hardware; hardware open";
    if (r.state === "verified" && r.kind === "performance") t += " (" + (r.basis === "board" ? "board-measured" : r.basis === "timing" ? "post-route timing" : "simulation only") + ")";
    if (r.state === "verified" && r.stale_items) t += "; " + r.stale_items + " item(s) stale";
    if (r.state === "verified" && r.lean_transcription_only) t += "; the Lean proof is of a transcription of the RTL, not of the RTL itself";
    if (r.state === "verified" && r.rests_on_delegated) t += "; rests on a delegated acceptance of the Lean statement, not a human approval";
    return t;
  }
  function pageTrace() {
    var root = h("div", null, h("h1", null, "Traceability"), loading()); main.textContent = ""; main.appendChild(root);
    api("/api/trace").then(function (d) {
      root.textContent = "";
      if (d.error) { add(root, [h("h1", null, "Traceability"), h("div", { class: "banner" }, d.error)]); return; }
      add(root, [h("h1", null, "Traceability"), h("p", { class: "mute" }, d.framing),
        h("p", { class: "src" }, "how: python -m flow.trace_v1 show <design>. Status is computed from the evidence files, never typed.")]);
      d.designs.forEach(function (g) {
        var byId = {}; g.items.forEach(function (i) { byId[i.id] = i; });
        var rows = g.requirements.map(function (r) {
          var cells = [h("span", null, h("b", null, r.id + " "), r.title), r.kind, h("span", { class: r.state === "verified" ? "" : "mute" }, traceState(r))];
          TRACE_METHODS.forEach(function (m) {
            var its = r.items.filter(function (id) { return byId[id].method === m[0]; }).map(function (id) { return byId[id]; });
            cells.push(its.length ? its.map(function (i) { return h("div", null, traceStatus(i) + (i.instrument ? " [" + i.instrument + "]" : "")); }) : "");
          });
          return { cells: cells, onclick: function () { openRequirement(r, byId); } };
        });
        add(root, [h("div", { class: "panel mt" }, h("h2", null, g.design), h("p", null, g.summary.line),
          table(["requirement", "kind", "state"].concat(TRACE_METHODS.map(function (m) { return m[1]; })), rows, {}),
          h("h3", { class: "mt" }, "Gaps (" + g.gaps.length + ")"),
          g.gaps.length ? h("ul", null, g.gaps.map(function (x) { return h("li", null, h("code", null, x.id), " " + x.type.replace(/_/g, " ") + ": " + x.text); })) : h("p", null, "None."))]);
      });
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Traceability"), fail(e)]); });
  }
  function openRequirement(r, byId) {
    var pf = r.performance;
    openDrawer(r.id, [h("p", null, r.title), r.text ? h("p", null, r.text) : null,
      h("dl", null, h("dt", null, "kind"), h("dd", null, r.kind), h("dt", null, "state"), h("dd", null, traceState(r)), h("dt", null, "specification status"), h("dd", null, r.spec_status || "unspecified"),
        r.source ? [h("dt", null, "source"), h("dd", { class: "mono" }, r.source)] : null,
        pf ? [h("dt", null, "bound"), h("dd", null, pf.quantity + " " + pf.op + " " + pf.bound + " " + pf.unit + "; " + pf.condition)] : null,
        r.external ? [h("dt", null, "external element"), h("dd", null, r.external + "; hardware verification " + r.hardware_closure)] : null),
      h("h3", null, "Evidence"),
      table(["item", "method", "status", "result", "evidence"], r.items.map(function (id) {
        var i = byId[id];
        return [i.title || i.id, i.method + (i.instrument ? " / " + i.instrument : ""), traceStatus(i), i.detail + (i.stale_because ? " (" + i.stale_because + ")" : ""),
          i.evidence && i.evidence.exists ? h("button", { type: "button", class: "name", on: { click: function () { openRecord(i.evidence.file); } } }, i.evidence.file) : "none"];
      }), {})]);
  }

  /* ---------- permissions (brief 222) ---------- */
  function pagePermissions() {
    var root = h("div", null, h("h1", null, "Permissions"), loading()); main.textContent = ""; main.appendChild(root);
    var st = state.perm = state.perm || { project: "", draft: null, said: null };
    function badge(v) { return h("span", { class: "st " + (v === "allow" ? "ok" : v === "ask" ? "warn" : "fail") }, v); }
    function load() { st.draft = null; api("/api/permissions?project=" + encodeURIComponent(st.project)).then(draw, function (e) { root.textContent = ""; add(root, [h("h1", null, "Permissions"), fail(e)]); }); }
    function draw(d) {
      var cur = st.draft = st.draft || { mode: d.settings.mode, overrides: JSON.parse(JSON.stringify(d.settings.overrides || {})), ask: d.settings.ask_above_usd };
      var out = h("div", { "aria-live": "polite" });
      function preset(a) { return d.actions.filter(function (x) { return x.name === a; })[0].modes[cur.mode]; }
      function now(a) { return cur.overrides[a] || preset(a); }
      function redraw() { root.textContent = ""; draw(d); }
      var modes = h("div", { class: "tabs", role: "group", "aria-label": "Permission mode" }, d.modes.map(function (m) {
        return h("button", { type: "button", "aria-pressed": m.name === cur.mode ? "true" : "false", on: { click: function () { cur.mode = m.name; cur.overrides = {}; redraw(); } } }, m.label);
      }));
      var proj = h("select", { "aria-label": "Project", on: { change: function () { st.project = this.value; st.said = null; load(); } } },
        [h("option", { value: "", selected: !st.project }, "default for every project")].concat(d.projects.map(function (n) { return h("option", { value: n, selected: n === st.project }, n); })));
      var rows = d.actions.map(function (a) {
        var ov = h("select", { "aria-label": "Override for " + a.label, on: { change: function () { if (this.value) cur.overrides[a.name] = this.value; else delete cur.overrides[a.name]; redraw(); } } },
          [h("option", { value: "", selected: !cur.overrides[a.name] }, "as the mode")].concat(["allow", "ask", "deny"].map(function (v) { return h("option", { value: v, selected: cur.overrides[a.name] === v }, v); })));
        return [h("div", null, h("strong", null, a.label), h("div", { class: "mono mute" }, a.name), a.board ? h("span", { class: "tag" }, "board or bench") : null), a.plain,
          badge(a.modes.plan), badge(a.modes.ask), badge(a.modes.auto), badge(a.modes.full), ov, badge(now(a.name))];
      });
      var chg = Object.keys(cur.overrides).filter(function (k) { return cur.overrides[k] !== preset(k); });
      var cli = "python -m agent run <spec.md> --permissions " + cur.mode + chg.map(function (k) { return " --" + cur.overrides[k] + " " + k; }).join("") + (cur.ask !== d.ask_above_usd ? " --ask-above-usd " + cur.ask : "");
      var save = h("button", { type: "button", on: { click: function () {
        if (!confirm("Save mode " + cur.mode + (chg.length ? " with " + chg.length + " override" + (chg.length > 1 ? "s" : "") : "") + " for " + (st.project || "every project") + "? Runs started after this use it; a run already going keeps its own.")) return;
        post("/api/permissions/save", { project: st.project || null, mode: cur.mode, overrides: cur.overrides, ask_above_usd: cur.ask, confirm: "save" }).then(function (j) {
          if (j.ok) { st.said = "Saved to " + j.file + "."; st.draft = null; root.textContent = ""; draw(j); } else out.textContent = "Not saved: " + (j.refused || "refused"); });
      } } }, "Save for " + (st.project || "every project"));
      root.textContent = "";
      add(root, [h("h1", null, "Permissions"),
        h("p", { class: "mute" }, "What a run may do without asking. A mode is a preset over the actions below; an override changes one action. The settings are saved per project in " + d.file + ", which the command line reads too; the command line wins."),
        h("div", { class: "toolbar" }, h("label", null, "Project ", proj), h("span", { class: "mute" }, "settings now: " + d.settings.source)),
        modes, h("p", null, d.modes.filter(function (m) { return m.name === cur.mode; })[0].plain),
        h("div", { class: "scroll" }, table(["action", "what yes means", "Plan", "Ask", "Auto", "Full", "your override", "now"], rows, {})),
        h("label", { class: "mt" }, "Ask before spending past this run total (USD) ", h("input", { type: "number", min: "0", max: "10", step: "0.1", value: String(cur.ask), on: { input: function () { cur.ask = parseFloat(this.value); }, change: redraw } })),
        h("p", { class: "mute" }, "Spending always stops at the run's budget cap, and no run is given a cap above $" + d.hard_cap_usd + ". A run started from the Start page stops after stage 8, so it never reaches the board; Full auto reaches the board only from the command line."),
        h("div", { class: "toolbar" }, save), out, st.said ? h("p", { role: "status" }, st.said) : null,
        h("p", { class: "mute" }, "The same settings on the command line:"), h("pre", { class: "cmd" }, cli),
        h("div", { class: "panel mt", id: "never" }, h("h2", { class: "flush" }, "Never allowed, in any mode"), h("p", { class: "mute" }, "These are checks in the code, run before any mode or override is read. There is nothing to switch."),
          h("ul", null, d.never.map(function (n) { return h("li", null, n.rule); })))]);
    }
    load();
  }

  /* ---------- your request (brief 388) ---------- */
  var EXAMPLE = "Name what it is for, then say:\n- the board (chosen below) and the clock it uses, e.g. the 100 MHz board clock\n- each input and output: what is connected, which board pin or part (button, LED, switch, Pmod), active high or low\n- what it must do, with numbers: times, rates, widths, counts\n- what happens at reset\n- what happens at the limits: overflow, a second press while busy, bad input";
  function pageRequest() {
    var root = h("div", null, h("h1", null, "Your request"), loading()); main.textContent = ""; main.appendChild(root);
    Promise.all([api("/api/own"), api("/api/start/options")]).then(function (r) {
      var own = r[0], o = r[1];
      var f = state.own = state.own || { name: "", request: "", board: null, model: null, effort: "medium", usd: o.default_usd, profile: "standard", level: "V2", permMode: "", choices: {}, target: o.target.default };
      var groups = [];
      own.extra.forEach(function (x) { if (groups.indexOf(x.group) < 0) groups.push(x.group); });
      function choice(x) {
        return h("label", null, x.label, h("select", { "data-flag": x.flag, on: { change: function () { f.choices[x.flag] = this.value; } } }, x.choices.map(function (c) { return h("option", { value: c, selected: c === (f.choices[x.flag] === undefined ? x.choices[0] : f.choices[x.flag]) }, c || "as usual"); })), h("span", { class: "mute" }, x.help));
      }
      var models = o.models.claude_code || [];
      if (models.indexOf(f.model) < 0) f.model = models.indexOf("claude-sonnet-5-5") >= 0 ? "claude-sonnet-5-5" : models[0] || "";
      if (o.boards.indexOf(f.board) < 0) f.board = o.boards.indexOf("nexys_a7_100t") >= 0 ? "nexys_a7_100t" : o.boards[0];
      function sel(label, id, opts, cur, on) { return h("label", null, label, h("select", { id: id, on: { change: function () { on(this.value); } } }, opts.map(function (x) { return h("option", { value: x, selected: x === cur }, x); }))); }
      var name = h("input", { type: "text", id: "own-name", maxlength: 40, value: f.name, placeholder: "door_chime", on: { input: function () { f.name = this.value; } } });
      var box = h("textarea", { id: "own-request", rows: 14, class: "fullw", maxlength: own.max_chars, placeholder: EXAMPLE, "aria-label": "Your request", on: { input: function () { f.request = this.value; } } });
      box.value = f.request;
      var tnote = h("p", { class: "mute", id: "own-target-note" });
      function showTarget() {            // brief 476: the same choice the Start page has for a course task
        tnote.textContent = o.target.choices.filter(function (c) { return c.value === f.target; })[0].note + (f.target === "portable" ? " The run still builds the block for the board above, as a cross-check." : "");
      }
      var target = h("label", null, "Target", h("select", { id: "own-target", on: { change: function () { f.target = this.value; showTarget(); } } },
        o.target.choices.map(function (c) { return h("option", { value: c.value, selected: c.value === f.target }, c.label); })));
      showTarget();
      var out = h("div", { class: "panel", "aria-live": "polite", id: "own-out" });
      var go = h("button", { type: "button", id: "own-start", on: { click: function () {
        var body = { kind: "own", name: f.name.trim(), request: f.request, board: f.board, harness: "claude_code", model: f.model, effort: f.effort, max_usd: f.usd, profile: f.profile, switches: { verif_level: f.level }, choices: f.choices, target: f.target, ask_form: f.shortForm ? "choices" : "proposed", queue: true, confirm: "start" };
        if (f.permMode) body.permissions = { mode: f.permMode, overrides: {} };
        go.disabled = true; out.textContent = "Starting (the usage check takes a few seconds)";
        post("/api/run/start", body).then(function (j) {
          go.disabled = false; out.textContent = "";
          if (j.started) { state.liveRun = null; add(out, [h("h3", { class: "flush" }, "Started"), h("p", null, "The agent now reads your request. Its questions appear on the ", h("a", { href: "#/live" }, "Live page"), ", usually within a few minutes.")]); }
          else if (j.queued) add(out, [h("h3", { class: "flush" }, "Queued"), h("ul", null, j.holders.map(function (x) { return h("li", null, x.who + ". Expected to finish: " + x.until); })), h("p", null, j.note + " Cancel it on the ", h("a", { href: "#/live" }, "Live page"), ".")]);
          else add(out, h("div", { class: "banner" }, h("strong", null, "Nothing was started. "), j.refused));
        }, function (e) { go.disabled = false; out.textContent = ""; add(out, fail(e)); });
      } } }, "Start");
      root.textContent = "";
      add(root, [h("h1", null, "Your request"),
        h("p", null, "Say in ordinary words what you want the FPGA to do. The agent asks you about anything unclear, writes the design and its tests, runs them, builds it in Vivado and writes a bitstream. It does not load anything onto a board."),
        own.requests.length ? h("label", null, "Start from a saved request ", h("select", { "aria-label": "Saved requests", on: { change: function () { var n = this.value; own.requests.forEach(function (q) { if (q.name === n) { f.name = q.name; f.request = q.request_md; name.value = q.name; box.value = q.request_md; } }); } } }, [h("option", { value: "" }, "choose...")].concat(own.requests.map(function (q) { return h("option", { value: q.name }, q.name); })))) : null,
        h("div", { class: "formgrid" }, h("label", null, "Short name (lower-case, digits, _)", name), sel("Board", "own-board", o.boards, f.board, function (v) { f.board = v; }), target),
        tnote, box, askFormBox(o, f),
        h("p", { class: "mute" }, "Saved on this PC in " + own.folder + ", outside the code repository."),
        h("details", { class: "drawer" }, h("summary", null, "More choices (the usual ones are already picked)"),
          h("div", { class: "formgrid" }, sel("Model", "own-model", models, f.model, function (v) { f.model = v; }), sel("Effort", "own-effort", o.efforts, f.effort, function (v) { f.effort = v; }),
            h("label", null, "How much checking", h("select", { id: "own-level", on: { change: function () { f.level = this.value; } } },
              [["V2", "V2 (the usual one): directed and random tests, formal where it fits"], ["V3", "V3: more checking, slower, not yet measured"], ["V1", "V1: directed tests only, quicker"]]
                .map(function (x) { return h("option", { value: x[0], selected: x[0] === f.level }, x[1]); }))),
            h("label", null, "Ask me before it", h("select", { "aria-label": "Permission mode", on: { change: function () { f.permMode = this.value; } } },
              [h("option", { value: "" }, "does anything to a board (the usual choice)")].concat(o.permissions.modes.filter(function (m) { return m.name === "ask"; }).map(function () { return h("option", { value: "ask", selected: f.permMode === "ask" }, "edits, builds or spends (more stops)"); }))))),
          groups.map(function (g) { return [h("h3", null, g), h("div", { class: "formgrid" }, own.extra.filter(function (x) { return x.group === g; }).map(choice))]; })),
        h("p", { class: "mute" }, "The run uses your Claude subscription, so there is no cost cap to set: a run is limited to 300 turns and 6 hours. Questions need no machine slot; the build takes one."),
        h("p", { class: "mute" }, "Weekly usage now " + (o.usage.percent === undefined ? "unknown" : o.usage.percent + "%") + "; no run starts at " + o.usage_stop_pct + "% or above."),
        go, out]);
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Your request"), fail(e)]); });
  }

  /* ---------- result (brief 388) ---------- */
  function mark(x) { return stat(x === "passed" || x === "pass" ? "ok" : x === "kept" ? "kept" : x === "not recorded" ? "not-recorded" : /^(not[ _]run|not_in_run|pending|skipped|awaiting)$/.test(x) ? "not-run" : "fail"); }
  function resultView(v) {
    var ver = v.verification, viv = v.vivado, u = v.unconfirmed, listed = u && u.known,
      others = v.assumed.filter(function (q) { return listed ? !q.unconfirmed && !q.open : q.by_you; });
    function points(list) { return list.length ? table(["asked", "used"], list.map(function (q) { return [q.asked, q.used]; })) : h("p", { class: "mute" }, "none recorded"); }
    return [h("h2", null, v.design || v.id), h("div", { class: "banner", id: "headline" }, h("strong", null, v.headline)),
      v.why_stopped ? h("pre", { class: "cmd" }, v.why_stopped) : null,
      v.bitstream && v.bitstream.ok ? [h("h3", null, "Bitstream"), h("dl", null, h("dt", null, "file"), h("dd", { class: "mono" }, v.bitstream.file), h("dt", null, "SHA-256"), h("dd", { class: "mono" }, v.bitstream.sha256)),
        h("p", { class: "mute" }, "Loading it onto a board is a separate step that needs your own yes to this SHA-256.")] : null,
      v.changed ? changedView(v.changed) : null,
      h("h3", null, "Not checked"), h("ul", null, v.not_checked.map(function (x) { return h("li", null, x); })),
      h("h3", null, "Stage by stage"), table(["stage", "what checks it", "result"], v.stages.map(function (x) { return [x.n + " " + x.stage, x.checks, mark(x.state)]; })),
      ver ? [h("h3", null, "The agent's tests: " + (ver.asked ? "level asked for " + ver.asked + ", " : "") + "level reached " + (ver.reached || "none")), table(["level", "means", "result"], ver.levels.map(function (l) { return [l.level, l.means + (l.failing.length ? " (failing: " + l.failing.join(", ") + ")" : ""), stat(l.state === "passed" ? "ok" : l.state === "not run" ? "not-run" : "fail")]; })),
        h("h3", null, "Requirement by requirement"), ver.requirements.length ? table(["id", "requirement", "checked by", "result"], ver.requirements.map(function (q) { return [q.requirement, q.says, q.method, mark(q.result)]; })) : h("p", { class: "mute" }, "no requirement has recorded evidence")] : h("p", null, v.changed && !v.changed.missing && v.stages.some(function (x) { return x.stage === "rtl-design-creation" && x.state === "kept"; }) ? "The tests were not run again. They passed in the earlier run; the list above says whether the RTL and the tests are still the same." : v.changed && v.stages.some(function (x) { return x.stage === "rtl-design-creation" && x.state === "not recorded"; }) ? "No verification record here. The records of this run do not say whether the tests passed in the earlier run." : "No verification record: the tests were not run."),
      viv ? [h("h3", null, "Vivado"), v.stages.some(function (x) { return x.stage === "synthesis" && x.state === "not run"; }) ? h("p", null, "From an early build made while the design was being tested. The run did not reach its own Vivado stages.") : null, viv.timing ? h("p", null, "Timing (" + viv.timing.at + "): " + (viv.timing.met ? "met" : "NOT met") + ", worst setup slack " + num(viv.timing.wns_ns) + " ns, hold " + num(viv.timing.whs_ns) + " ns.") : null,
        Object.keys(viv.not_timed).length ? h("p", null, "Not timed: " + Object.keys(viv.not_timed).map(function (k) { return viv.not_timed[k] + " ports with " + k.replace(/_/g, " "); }).join(", ") + ".") : null,
        table(["check", "result"], viv.gates.map(function (g) { return [g.check, mark(g.state)]; }))] : h("p", null, "Vivado did not run."),
      u ? [h("h3", { id: "unconfirmed" }, "Choices nobody confirmed"),
        !u.known ? h("p", null, "Not known: the record of this run's questions is missing or cannot be read.") : h("div", null, h("p", { class: "mute" }, "High risk first. " + u.note),
          u.points.length ? table(["risk", "asked", "used", "how"], u.points.map(function (p) { return [p.risk, p.question, p.used, p.how]; })) : h("p", { class: "mute" }, "none among the points asked"))] : null,
      listed ? null : [h("h3", null, "What the agent assumed"), h("p", { class: "mute" }, "Points it settled with its own proposal without your answer."),
        points(v.assumed.filter(function (q) { return !q.by_you; }))],
      h("h3", null, listed ? "Points answered or accepted" : "What you told it or agreed to"), points(others),
      v.assumed.some(function (q) { return listed && q.open; }) ? [h("h3", null, "Points still open"), points(v.assumed.filter(function (q) { return q.open; }))] : null,
      h("h3", null, "Where the files are"), v.files.length ? table(["what", "where"], v.files.map(function (x) { return [x.what, h("span", { class: "mono" }, x.where)]; })) : h("p", { class: "mute" }, "none")];
  }
  function changedView(c) {                 /* brief 477 */
    return [h("h3", null, "What changed"), h("dl", { id: "what-changed" }, h("dt", null, "you asked"), h("dd", null, c.asked || "no change in words"), h("dt", null, "changed from"), h("dd", { class: "mono" }, c.before),
        h("dt", null, "started at"), h("dd", null, c.entered)),
      c.missing ? h("p", null, "The earlier design is no longer on this PC, so the files cannot be compared.") : [
        h("ul", null, c.groups.map(function (g) { return h("li", null, g.group + ": " + (g.changed ? g.changed + " of " + g.files + " files changed" : "all " + g.files + " files as before, byte for byte")); })),
        c.constraints ? constraintsView(c.constraints) : null,
        c.files.map(function (x) { return h("details", { class: "drawer" }, h("summary", null, h("span", { class: "mono" }, x.file), " " + x.state), h("pre", { class: "cmd" }, x.lines.join("\n"))); }),
        c.files.length ? null : h("p", null, "No design file differs from the earlier design.")]];
  }
  function constraintsView(rows) {          /* brief 481: each constraint command that differs, beside the request */
    return h("div", { id: "constraint-commands" }, h("h4", null, "Constraint commands, beside what you asked"),
      rows.length ? [h("p", { class: "mute" }, "Code found the commands that differ and marked each from the words of your request. It can misread them: you decide. Nothing was stopped."),
        table(["command", "beside your request", "the agent's reason"], rows.map(function (r) {
          return [h("div", null, h("span", { class: "mute" }, r.op + (r.file ? " in " + r.file : "")), h("div", { class: "mono" }, r.command), r.was ? h("div", { class: "mono mute" }, "was: " + r.was) : null),
            h("strong", null, r.verdict),
            r.reasons.length ? h("div", null, r.reasons.map(function (t) { return h("div", null, t); })) : r.verdict === "asked for" ? null : h("span", { class: "mute" }, "none given")];
        }))] : h("p", null, "No constraint command was added, removed or changed."));
  }
  function pageResult() {
    var root = h("div", null, h("h1", null, "Result"), loading()), body = h("div", { id: "result-body" }); main.textContent = ""; main.appendChild(root);
    api("/api/live").then(function (d) {
      root.textContent = "";
      if (!d.runs.length) { add(root, [h("h1", null, "Result"), h("p", null, "No run yet. Start one on the ", h("a", { href: "#/request" }, "Your request"), " page.")]); return; }
      var ids = d.runs.map(function (r) { return r.id; });
      if (ids.indexOf(state.resultRun) < 0) state.resultRun = ids[0];
      function show() { body.textContent = ""; add(body, loading()); api("/api/result?id=" + encodeURIComponent(state.resultRun)).then(function (v) { body.textContent = ""; add(body, resultView(v)); }, function (e) { body.textContent = ""; add(body, fail(e)); }); }
      add(root, [h("h1", null, "Result"), h("label", null, "Run ", h("select", { "aria-label": "Run", on: { change: function () { state.resultRun = this.value; show(); } } }, d.runs.map(function (r) { return h("option", { value: r.id, selected: r.id === state.resultRun }, r.id + "  " + (r.name || "")); }))), body]);
      show();
    }, function (e) { root.textContent = ""; add(root, [h("h1", null, "Result"), fail(e)]); });
  }

  /* ---------- router ---------- */
  var ROUTES = { request: pageRequest, result: pageResult, project: pageProject, timing: pageTiming, runs: pageRuns, live: pageLive, start: pageStart, permissions: pagePermissions, examples: pageExamples, board: pageBoard, measure: pageMeasure, trace: pageTrace, health: pageHealth, models: pageModels };
  function route() {
    var k = (location.hash || "#/request").replace(/^#\//, "");
    if (!ROUTES[k]) k = "request";
    closeDrawer(); clearTimers();
    var nav = document.getElementById("nav"); nav.textContent = "";
    PAGES.forEach(function (p) { nav.appendChild(h("a", { href: "#/" + p[0], "aria-current": p[0] === k ? "page" : null }, p[1])); });
    ROUTES[k]();
  }
  document.getElementById("theme").addEventListener("click", function () {
    state.theme = state.theme === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", state.theme); this.textContent = state.theme === "dark" ? "Light" : "Dark";
    var f = document.getElementById("eye"); if (f && f.getAttribute("src")) f.setAttribute("src", f.getAttribute("src").replace(/theme=\w+/, "theme=" + state.theme));
  });
  window.addEventListener("hashchange", route);
  api("/api/overview").then(function (o) {
    document.getElementById("meta").textContent = o.repo + " " + o.branch + " " + (o.commit || "") + "  bound to " + o.binds;
  }, function () {});
  route();
})();
