/* FPGA Force site. No dependencies. Every animation is frame(step) over a state list built from site/data/*.json. */
(function () {
  "use strict";
  var D = {};
  document.querySelectorAll('script[type="application/json"][data-key]').forEach(function (s) {
    try { D[s.dataset.key] = JSON.parse(s.textContent); } catch (e) { /* data missing: component skips */ }
  });
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var NS = "http://www.w3.org/2000/svg";
  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    for (var k in (attrs || {})) { if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); }
    (kids || []).forEach(function (c) { e.appendChild(c); });
    return e;
  }
  function sv(tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    for (var k in (attrs || {})) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }

  /* header groups (brief 237): one open at a time; Escape or a click elsewhere closes it. Works without script as plain drawers. */
  var groups = Array.prototype.slice.call(document.querySelectorAll(".bar .navgroup"));
  groups.forEach(function (g) {
    g.addEventListener("toggle", function () { if (g.open) groups.forEach(function (o) { if (o !== g) o.open = false; }); });
  });
  document.addEventListener("click", function (e) { groups.forEach(function (g) { if (g.open && !g.contains(e.target)) g.open = false; }); });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    groups.forEach(function (g) { if (g.open) { g.open = false; var sm = g.querySelector("summary"); if (sm) sm.focus(); } });
  });

  /* theme toggle: remembered per viewer, optional */
  var tb = document.getElementById("theme");
  function curTheme() {
    var t = document.documentElement.dataset.theme;
    if (t) return t;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  if (tb) {
    try { var st = localStorage.getItem("fda-theme"); if (st) document.documentElement.dataset.theme = st; } catch (e) {}
    tb.addEventListener("click", function () {
      var n = curTheme() === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = n;
      try { localStorage.setItem("fda-theme", n); } catch (e) {}
      tb.textContent = n === "dark" ? "Light" : "Dark"; tb.setAttribute("aria-label", "Switch to " + tb.textContent.toLowerCase() + " theme");
    });
    tb.textContent = curTheme() === "dark" ? "Light" : "Dark"; tb.setAttribute("aria-label", "Switch to " + tb.textContent.toLowerCase() + " theme");
  }

  /* generic player: n steps, play/pause, step, scrub, speed, reset; keyboard when focused; pauses off-screen */
  function Player(root, n, onFrame, opts) {
    opts = opts || {};
    var i = 0, playing = false, timer = null, speed = 1, visible = true, base = opts.interval || 1100;
    var live = root.querySelector(".cap");
    var play = el("button", { type: "button", "aria-label": "Play", text: "Play" });
    var back = el("button", { type: "button", "aria-label": "Step back", text: "Back" });
    var fwd = el("button", { type: "button", "aria-label": "Next step", text: "Next" });
    var rst = el("button", { type: "button", "aria-label": "Reset", text: "Reset" });
    var rng = el("input", { type: "range", min: 0, max: n - 1, value: 0, step: 1, "aria-label": "Step" });
    var pos = el("span", { class: "pos" });
    var sp = el("select", { "aria-label": "Speed" });
    [0.25, 0.5, 1, 2, 4].forEach(function (s) { var o = el("option", { value: s, text: s + "x" }); if (s === 1) o.selected = true; sp.appendChild(o); });
    var ctl = el("div", { class: "ctl" }, [play, back, fwd, rst, rng, pos, sp]);
    root.appendChild(ctl);
    if (!root.hasAttribute("tabindex")) root.setAttribute("tabindex", "0");
    function show() {
      rng.value = i; pos.textContent = (i + 1) + " / " + n; rng.setAttribute("aria-valuetext", "step " + (i + 1) + " of " + n);
      var c = onFrame(i);
      if (live && c != null) live.textContent = c;
    }
    function stop() { playing = false; play.textContent = "Play"; play.setAttribute("aria-label", "Play"); clearTimeout(timer); }
    function tick() {
      if (!playing) return;
      if (!visible) { timer = setTimeout(tick, 400); return; }
      if (i >= n - 1) { stop(); return; }
      i++; show(); timer = setTimeout(tick, base / speed);
    }
    function go() {
      if (i >= n - 1) i = 0;
      playing = true; play.textContent = "Pause"; play.setAttribute("aria-label", "Pause"); show(); timer = setTimeout(tick, base / speed);
    }
    play.onclick = function () { playing ? stop() : go(); };
    back.onclick = function () { stop(); i = Math.max(0, i - 1); show(); };
    fwd.onclick = function () { stop(); i = Math.min(n - 1, i + 1); show(); };
    rst.onclick = function () { stop(); i = 0; show(); };
    rng.oninput = function () { stop(); i = +rng.value; show(); };
    sp.onchange = function () { speed = +sp.value; };
    root.addEventListener("keydown", function (e) {
      if (e.target !== root) return;
      if (e.key === " ") { e.preventDefault(); play.onclick(); }
      else if (e.key === "ArrowRight") { e.preventDefault(); fwd.onclick(); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); back.onclick(); }
      else if (e.key === "Home") { e.preventDefault(); rst.onclick(); }
    });
    if ("IntersectionObserver" in window) new IntersectionObserver(function (es) { visible = es[0].isIntersecting; }).observe(root);
    show();
    if (opts.autoplay && !reduce) go();
    return { goto: function (k) { stop(); i = k; show(); } };
  }

  /* ---------- stage replay (hero and how-it-works): frames from the committed run record ---------- */
  var GROUPS = [
    { id: "clarify", label: "Interview", stages: [0] },
    { id: "plan", label: "Plan", stages: [1] },
    { id: "rtl", label: "RTL and verification", stages: [2] },
    { id: "build", label: "Build", stages: [3, 4, 5] },
    { id: "post", label: "Post-route gates", stages: [6, 7, 8] },
    { id: "board", label: "Board", stages: [9] }
  ];
  var DETAIL = [
    "Interview", "Plan", "RTL and tests", "Constraints", "Synthesis", "Implementation", "Timing closure",
    "Power closure", "DRC closure", "Board and debug"
  ];
  function frameState(R, i) {
    var s = R.steps[i];
    return { stage: s.stage_no, step: s, last: i === R.steps.length - 1 };
  }
  function mountReplay(root, mode) {
    var R = D.replay; if (!R) return;
    var items = mode === "hero" ? GROUPS : DETAIL.map(function (l, k) { return { id: "s" + k, label: l, stages: [k] }; });
    var ul = el("ul", { class: "pipe", "aria-label": "Stages" });
    var lis = items.map(function (g, k) {
      var li = el("li", {}, [el("b", { text: mode === "hero" ? String(k + 1) : String(g.stages[0]) }), document.createTextNode(g.label)]);
      ul.appendChild(li); return li;
    });
    var cap = el("p", { class: "cap", "aria-live": "polite" });
    root.appendChild(ul); root.appendChild(cap);
    function frame(i) {
      var st = frameState(R, i), cur = -1;
      items.forEach(function (g, k) { if (g.stages.indexOf(st.stage) >= 0) cur = k; });
      lis.forEach(function (li, k) {
        li.className = k < cur ? "done" : (k === cur ? (st.last ? "stop" : "active") : "");
        var old = li.querySelector(".v"); if (old) li.removeChild(old);
      });
      var visits = st.step.visits;
      if (visits > 1) lis[cur].appendChild(el("span", { class: "v", text: st.step.visit + "/" + visits }));
      return "Stage " + st.stage + ", " + DETAIL[st.stage] + (visits > 1 ? " (visit " + st.step.visit + " of " + visits + ")" : "") + ". " + st.step.fact;
    }
    Player(root, R.steps.length, frame, { autoplay: mode === "hero", interval: mode === "hero" ? 1300 : 1500 });
  }

  /* ---------- k-of-n strip, intervals, bars (shared by development data and eval1.json) ---------- */
  function strip(root, rows) {
    var g = el("div", { class: "strip", role: "list" });
    rows.forEach(function (r) {
      var dots = el("span", { class: "dots", "aria-hidden": "true" });
      for (var j = 0; j < r.n; j++) dots.appendChild(el("span", { class: "dot " + (j < r.k ? "p" : "f") }));
      for (var q = r.n; q < (r.of || r.n); q++) dots.appendChild(el("span", { class: "dot n", title: "not run" }));
      g.appendChild(el("span", { class: "t", role: "listitem", text: r.task }));
      g.appendChild(dots);
      g.appendChild(el("span", { class: "k mono", text: r.k + " of " + r.n }));
    });
    root.appendChild(g);
    root.appendChild(el("div", { class: "legend" }, [
      el("span", { text: "filled: all hidden tests passed" }), el("span", { text: "hatched: failed" }), el("span", { text: "dotted: not run" })]));
  }
  function intervals(root, items) {
    var W = 560, H = 36 + items.length * 52, L = 14, R = 14;
    var s = sv("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", "aria-label": items.map(function (x) { return x.label + " " + x.mid + " percent, interval " + x.lo + " to " + x.hi; }).join("; ") });
    function X(v) { return L + (W - L - R) * v / 100; }
    [0, 25, 50, 75, 100].forEach(function (v) {
      s.appendChild(sv("line", { x1: X(v), x2: X(v), y1: 6, y2: H - 20, class: "rule" }));
      s.appendChild(sv("text", { x: X(v), y: H - 6, "text-anchor": "middle" }, v));
    });
    items.forEach(function (it, k) {
      var y = 36 + k * 52;
      s.appendChild(sv("text", { x: 0, y: y - 14 }, it.label));
      s.appendChild(sv("line", { x1: X(it.lo), x2: X(it.hi), y1: y, y2: y, class: "ink", "stroke-width": 2, "stroke-dasharray": it.dash ? "5 3" : "none" }));
      s.appendChild(sv("line", { x1: X(it.lo), x2: X(it.lo), y1: y - 6, y2: y + 6, class: "ink", "stroke-width": 2 }));
      s.appendChild(sv("line", { x1: X(it.hi), x2: X(it.hi), y1: y - 6, y2: y + 6, class: "ink", "stroke-width": 2 }));
      s.appendChild(sv("circle", { cx: X(it.mid), cy: y, r: 5, class: "fillink" }));
    });
    root.appendChild(s);
    var t = el("div", { class: "tablewrap" });
    var tb2 = el("table");
    tb2.appendChild(el("tr", {}, ["Estimate", "Point", "95% interval"].map(function (h) { return el("th", { text: h }); })));
    items.forEach(function (it) {
      tb2.appendChild(el("tr", {}, [el("td", { text: it.label }), el("td", { class: "num", text: it.mid + "%" }), el("td", { class: "num", text: it.lo + " to " + it.hi + "%" })]));
    });
    t.appendChild(tb2); root.appendChild(t);
  }
  function bars(root, obj, total, unit) {
    var g = el("div", { class: "bars" });
    var max = Math.max.apply(null, Object.keys(obj).map(function (k) { return obj[k]; }).concat([1]));
    Object.keys(obj).forEach(function (k) {
      var b = el("span", { class: "b", "aria-hidden": "true" }); b.style.width = (100 * obj[k] / max) + "%"; b.style.display = "block";
      g.appendChild(el("span", { text: k.replace(/_/g, " ").replace(/-/g, " ") }));
      var cell = el("span", {}, [b]); g.appendChild(cell);
      g.appendChild(el("span", { class: "mono", text: obj[k] + (total ? " of " + total : "") + (unit || "") }));
    });
    root.appendChild(g);
  }
  var OUTCOME_TEXT = { pass: "passed, no repair needed", caught_and_repaired: "an internal gate failed, the agent repaired it, hidden tests passed",
    escape: "own checks passed, hidden tests failed (escape)", internal_stop_hidden_pass: "stopped on an internal gate, hidden tests pass on the RTL it left",
    fail: "failed" };

  function mountDev() {
    var d = D.dev; if (!d) return;
    var a = document.getElementById("dev-strip"); if (a) strip(a, d.per_task);
    var b = document.getElementById("dev-int");
    if (b) intervals(b, [
      { label: "pass@1, bootstrap over tasks", mid: d.pass_at_1_tasks_pct, lo: d.bootstrap_tasks_pct[0], hi: d.bootstrap_tasks_pct[1] },
      { label: "Wilson on runs (ignores tasks)", mid: d.pass_pct_runs, lo: d.wilson_runs_pct[0], hi: d.wilson_runs_pct[1], dash: true }]);
    var c = document.getElementById("dev-out"); if (c) {
      var o = {}; Object.keys(d.outcomes).forEach(function (k) { o[OUTCOME_TEXT[k] || k] = d.outcomes[k]; });
      bars(c, o, d.runs);
    }
    var e = document.getElementById("dev-esc"); if (e) bars(e, d.escape_levels, d.escapes);
  }
  function mountEval1() {
    var root = document.getElementById("eval1"); if (!root) return;
    var E = D.eval1;
    if (!E) {
      root.appendChild(el("div", { class: "stub" }, [
        el("span", { class: "tag run", text: "Stopped" }),
        el("p", { text: "No held-out score. eval-1 was stopped before any result was analysed." })]));
      return;
    }
    root.appendChild(el("h3", { text: "Per task, hidden tests passed in k of 3 runs" }));
    var s = el("div"); root.appendChild(s); strip(s, E.per_task.map(function (t) { return { task: t.task, k: t.k, n: t.n, of: 3 }; }));
    root.appendChild(el("h3", { text: "pass@1 with 95% intervals" }));
    var i = el("div"); root.appendChild(i);
    intervals(i, [
      { label: "pass@1, bootstrap over tasks", mid: E.pass_at_1_pct, lo: E.bootstrap_pct[0], hi: E.bootstrap_pct[1] },
      { label: "Wilson on runs (ignores tasks)", mid: E.wilson_mid_pct, lo: E.wilson_pct[0], hi: E.wilson_pct[1], dash: true }]);
    root.appendChild(el("h3", { text: "Escapes by the check level that should have caught them" }));
    var b = el("div"); root.appendChild(b); bars(b, E.escape_levels, E.escapes);
  }

  /* ---------- ILA capture player (T1 on the board): LED0 against the sample index ---------- */
  function mountILA(root) {
    var B = D.board; if (!B) return;
    var keys = Object.keys(B.captures).sort(function (a, b) { return B.captures[a].duty - B.captures[b].duty; });
    var W = 600, H = 120, L = 30, cur = keys[0], svg, cursor, trace, label;
    var sel = el("div", { class: "ctl", role: "group", "aria-label": "Dimmer level" });
    var btns = keys.map(function (k) {
      var b = el("button", { type: "button", "aria-pressed": k === cur ? "true" : "false", text: "duty " + B.captures[k].duty });
      b.onclick = function () { cur = k; btns.forEach(function (x, j) { x.setAttribute("aria-pressed", keys[j] === cur ? "true" : "false"); }); draw(); player.goto(0); };
      return b;
    });
    btns.forEach(function (b) { sel.appendChild(b); });
    root.appendChild(sel);
    var holder = el("div"); root.appendChild(holder);
    root.appendChild(el("p", { class: "cap", "aria-live": "polite" }));
    function X(i) { return L + (W - L - 10) * i / (B.captures[cur].samples - 1); }
    function draw() {
      var c = B.captures[cur]; holder.innerHTML = "";
      svg = sv("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", "aria-label": "ILA capture of LED 0 over " + c.samples + " samples at duty " + c.duty + ": on for " + c.on + " samples" });
      svg.appendChild(sv("text", { x: 0, y: 34 }, "on"));
      svg.appendChild(sv("text", { x: 0, y: 94 }, "off"));
      var d = "", prev = 0;
      c.edges.forEach(function (e, k) {
        var y = e[1] ? 30 : 90;
        d += (k === 0 ? "M" : "L") + X(e[0]) + " " + (k === 0 ? y : (e[1] ? 90 : 30)) + " L" + X(e[0]) + " " + y + " ";
      });
      d += "L" + X(c.samples - 1) + " " + (c.edges[c.edges.length - 1][1] ? 30 : 90);
      svg.appendChild(sv("path", { d: d, class: "ink", "stroke-width": 1.5 }));
      cursor = sv("line", { x1: X(0), x2: X(0), y1: 10, y2: 108, class: "warn", "stroke-width": 1.5 });
      svg.appendChild(cursor);
      svg.appendChild(sv("text", { x: L, y: H - 2 }, "sample 0"));
      svg.appendChild(sv("text", { x: W - 10, y: H - 2, "text-anchor": "end" }, "sample " + (c.samples - 1)));
      holder.appendChild(svg);
    }
    draw();
    var marks = 64;
    function onFrame(k) {
      var c = B.captures[cur]; var idx = Math.round(k * (c.samples - 1) / 63);
      cursor.setAttribute("x1", X(idx)); cursor.setAttribute("x2", X(idx));
      var on = 0, v = 0; c.edges.forEach(function (e) { if (e[0] <= idx) { v = e[1]; } });
      for (var q = 0; q < c.edges.length; q++) { var e = c.edges[q], nx = q + 1 < c.edges.length ? c.edges[q + 1][0] : c.samples; if (e[1]) on += Math.max(0, Math.min(nx, idx + 1) - e[0]); }
      return "Sample " + idx + ": LED 0 is " + (v ? "on" : "off") + ". On for " + on + " of the " + (idx + 1) + " samples so far. The whole capture: " + c.on + " of " + c.samples + " samples on, the model says " + c.model_on + ".";
    }
    var player = Player(root, marks, onFrame, { interval: 220 });
  }


  /* ---------- golden-model trace viewer (problem pages): waveform + values at the cursor + bespoke hero ---------- */
  function fmtv(sg, v) {
    if (sg.kind === "bus") {
      if (sg.radix === "hex") { var hd = sg.width ? Math.ceil(sg.width / 4) : 1; var hs = (v >>> 0).toString(16); if (v < 0) hs = "-" + (-v).toString(16); while (hs.length < hd) hs = "0" + hs; return "0x" + hs; }
      if (sg.radix === "bin") { var bs = (v >>> 0).toString(2); while (sg.width && bs.length < sg.width) bs = "0" + bs; return bs; }
      return String(v);
    }
    return String(v);
  }
  function mountWave(holder, T) {
    var n = T.x.length, LW = 132, CW = Math.max(12, Math.min(28, Math.floor(620 / n))), W = LW + n * CW + 6, RH = 34;
    var H = 22 + T.signals.length * RH;
    var s = sv("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", class: "wavesvg",
      "aria-label": "Waveform of " + T.signals.map(function (g) { return g.name; }).join(", ") + " over " + n + " " + T.unit + "s" });
    function X(i) { return LW + i * CW; }
    for (var i = 0; i < n; i += Math.max(1, Math.ceil(n / 12))) s.appendChild(sv("text", { x: X(i) + 2, y: 12 }, T.x[i]));
    T.signals.forEach(function (g, r) {
      var y0 = 22 + r * RH, top = y0 + 5, bot = y0 + RH - 7, mid = (top + bot) / 2;
      s.appendChild(sv("text", { x: 0, y: mid + 4 }, g.name.length > 17 ? g.name.slice(0, 16) + "." : g.name));
      s.appendChild(sv("line", { x1: LW, x2: X(n), y1: y0 + RH - 1, y2: y0 + RH - 1, class: "rule" }));
      var d = "";
      if (g.kind === "bit") {
        g.v.forEach(function (v, k) { var y = v ? top : bot; d += (k ? "L" : "M") + X(k) + " " + y + " L" + X(k + 1) + " " + y + " "; });
        s.appendChild(sv("path", { d: d, class: "ink", "stroke-width": 1.5 }));
      } else if (g.kind === "wave") {
        var lo = g.lo != null ? g.lo : Math.min.apply(null, g.v), hi = g.hi != null ? g.hi : Math.max.apply(null, g.v); if (hi === lo) hi = lo + 1;
        g.v.forEach(function (v, k) { var y = bot - (bot - top) * (v - lo) / (hi - lo); d += (k ? "L" : "M") + (X(k) + CW / 2) + " " + y.toFixed(1) + " "; });
        s.appendChild(sv("path", { d: d, class: "ink", "stroke-width": 1.5 }));
        g.v.forEach(function (v, k) { var y = bot - (bot - top) * (v - lo) / (hi - lo); s.appendChild(sv("circle", { cx: X(k) + CW / 2, cy: y.toFixed(1), r: 1.8, class: "fillink" })); });
      } else {
        var a = 0;
        for (var k = 1; k <= n; k++) {
          if (k === n || g.v[k] !== g.v[a]) {
            var x1 = X(a), x2 = X(k), val = g.v[a], txt = fmtv(g, val), empty = g.kind === "text" ? val === "" : false;
            if (empty) s.appendChild(sv("line", { x1: x1, x2: x2, y1: mid, y2: mid, class: "ink", "stroke-width": 1 }));
            else {
              s.appendChild(sv("path", { d: "M" + x1 + " " + mid + " L" + (x1 + 3) + " " + top + " L" + (x2 - 3) + " " + top + " L" + x2 + " " + mid + " L" + (x2 - 3) + " " + bot + " L" + (x1 + 3) + " " + bot + " Z", class: "ink", "stroke-width": 1.2 }));
              var room = Math.floor((x2 - x1 - 8) / 6.7);
              if (room >= 1) s.appendChild(sv("text", { x: x1 + 5, y: mid + 4 }, txt.length > room ? (room > 2 ? txt.slice(0, room - 1) + "." : "") : txt));
            }
            a = k;
          }
        }
      }
    });
    var shade = sv("rect", { x: X(1), y: 16, width: W, height: H, class: "future" });
    var cur = sv("rect", { x: X(0), y: 16, width: CW, height: H - 16, class: "cursor" });
    s.appendChild(shade); s.appendChild(cur);
    var wrap = el("div", { class: "wavewrap", tabindex: "0" }); wrap.appendChild(s); holder.appendChild(wrap);
    var vals = el("dl", { class: "vals" }); holder.appendChild(vals);
    return function (i) {
      shade.setAttribute("x", X(i + 1)); cur.setAttribute("x", X(i));
      vals.innerHTML = "";
      vals.appendChild(el("div", {}, [el("dt", { text: T.unit }), el("dd", { class: "mono", text: String(T.x[i]) })]));
      T.signals.forEach(function (g) { vals.appendChild(el("div", {}, [el("dt", { text: g.name }), el("dd", { class: "mono", text: g.kind === "text" && g.v[i] === "" ? "none" : fmtv(g, g.v[i]) })])); });
    };
  }
  function sig(T, name) { for (var k = 0; k < T.signals.length; k++) if (T.signals[k].name === name) return T.signals[k].v; return null; }
  function hx(b) { return (b < 16 ? "0" : "") + b.toString(16); }
  var HEROES = {
    t1_elevator_fsm: function (box, T) {
      var F = T.hero.floors, W = 360, FH = 52, H = F * FH + 20, s = sv("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", "aria-label": "Lift shaft: car position, door and calls from the model" });
      box.appendChild(s);
      var fl = sig(T, "FLOOR"), st = sig(T, "STATE"), pe = sig(T, "PENDING"), dr = sig(T, "DIR (1 = down)");
      var lamps = [], labels = [];
      for (var f = 0; f < F; f++) {
        var y = 10 + (F - 1 - f) * FH;
        s.appendChild(sv("line", { x1: 60, x2: 300, y1: y + FH, y2: y + FH, class: "rule" }));
        s.appendChild(sv("text", { x: 4, y: y + FH / 2 + 4 }, "floor " + f));
        lamps.push(sv("circle", { cx: 290, cy: y + FH / 2, r: 7, class: "ink", "stroke-width": 1.5 }));
        s.appendChild(lamps[f]);
      }
      s.appendChild(sv("rect", { x: 120, y: 10, width: 90, height: F * FH, class: "ink", "stroke-width": 1 }));
      var car = sv("g", {}), body = sv("rect", { x: 128, width: 74, height: FH - 10, class: "ink", "stroke-width": 2 });
      var dl = sv("rect", { width: 0, height: FH - 18, class: "fillink" }), dr2 = sv("rect", { width: 0, height: FH - 18, class: "fillink" });
      var arrow = sv("text", { x: 228, "text-anchor": "middle" }, "");
      car.appendChild(body); car.appendChild(dl); car.appendChild(dr2); s.appendChild(car); s.appendChild(arrow);
      s.appendChild(sv("text", { x: 290, y: H - 2, "text-anchor": "middle" }, "calls"));
      return function (i) {
        var y = 10 + (F - 1 - fl[i]) * FH + 5, open = st[i] === "door open";
        body.setAttribute("y", y);
        var dw = open ? 14 : 36;
        dl.setAttribute("x", 132); dl.setAttribute("y", y + 4); dl.setAttribute("width", dw);
        dr2.setAttribute("x", 198 - dw); dr2.setAttribute("y", y + 4); dr2.setAttribute("width", dw);
        arrow.setAttribute("y", y + FH / 2); arrow.textContent = st[i] === "moving" ? (dr[i] ? "down" : "up") : (open ? "open" : "");
        lamps.forEach(function (c, f) { c.setAttribute("class", (pe[i] >> f) & 1 ? "fillink" : "ink"); });
      };
    },
    c10_dds_sine: function (box, T) {
      var h = T.hero, W = 600, H = 200, s = sv("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", "aria-label": "Phase wheel and sine output from the model" });
      box.appendChild(s);
      var cx = 90, cy = 100, R = 70, N = 1 << h.la;
      s.appendChild(sv("circle", { cx: cx, cy: cy, r: R, class: "ink", "stroke-width": 1 }));
      s.appendChild(sv("text", { x: cx, y: 192, "text-anchor": "middle" }, "phase (" + h.aw + " bits)"));
      var hand = sv("line", { x1: cx, y1: cy, class: "ink", "stroke-width": 2 }); s.appendChild(hand);
      var dot = sv("circle", { r: 5, class: "fillink" }); s.appendChild(dot);
      var X0 = 200, PW = 390, ph = sig(T, "phase"), out = sig(T, "out"), ad = sig(T, "table address");
      s.appendChild(sv("line", { x1: X0, x2: X0 + PW, y1: cy, y2: cy, class: "rule" }));
      s.appendChild(sv("text", { x: X0 + PW, y: 192, "text-anchor": "end" }, "output samples"));
      var stems = [];
      for (var k = 0; k < out.length; k++) {
        var x = X0 + PW * (k + .5) / out.length, y = cy - (R) * out[k] / h.amp;
        var g = sv("g", {}); g.appendChild(sv("line", { x1: x, x2: x, y1: cy, y2: y, class: "ink", "stroke-width": 1 })); g.appendChild(sv("circle", { cx: x, cy: y, r: 2.5, class: "fillink" }));
        stems.push(g); s.appendChild(g);
      }
      var lab = sv("text", { x: cx, y: 18, "text-anchor": "middle" }, ""); s.appendChild(lab);
      return function (i) {
        var a = 2 * Math.PI * ad[i] / N, x = cx + R * Math.cos(a), y = cy - R * Math.sin(a);
        hand.setAttribute("x2", x); hand.setAttribute("y2", y); dot.setAttribute("cx", x); dot.setAttribute("cy", y);
        lab.textContent = "entry " + ad[i] + " of " + N;
        stems.forEach(function (g, k) { g.style.opacity = k <= i ? 1 : .15; });
      };
    },
    c16_nexys_aes_uart: function (box, T) {
      var h = T.hero, W = 420, C = 56, s = sv("svg", { viewBox: "0 0 " + W + " 250", width: "100%", role: "img", "aria-label": "AES state, 4 by 4 bytes, from the model's round functions" });
      box.appendChild(s);
      var cells = [], texts = [];
      for (var c = 0; c < 4; c++) for (var r = 0; r < 4; r++) {
        var x = 10 + c * C, y = 26 + r * C;
        var rc = sv("rect", { x: x, y: y, width: C - 6, height: C - 6, class: "ink", "stroke-width": 1 }), t = sv("text", { x: x + (C - 6) / 2, y: y + C / 2, "text-anchor": "middle", class: "big" }, "");
        s.appendChild(rc); s.appendChild(t); cells[4 * c + r] = rc; texts[4 * c + r] = t;
      }
      var op = sv("text", { x: 250, y: 60, class: "big" }, ""), rd = sv("text", { x: 250, y: 90 }, ""), ch = sv("text", { x: 250, y: 120 }, "");
      s.appendChild(op); s.appendChild(rd); s.appendChild(ch);
      s.appendChild(sv("text", { x: 10, y: 16 }, "state: bytes go down the columns"));
      var rounds = sig(T, "round");
      return function (i) {
        var st = h.states[i], pr = i ? h.states[i - 1] : st, nch = 0;
        for (var k = 0; k < 16; k++) {
          var diff = st[k] !== pr[k]; if (diff) nch++;
          cells[k].setAttribute("class", diff ? "fillink" : "ink"); texts[k].setAttribute("class", diff ? "big inv" : "big"); texts[k].textContent = hx(st[k]);
        }
        op.textContent = h.ops[i]; rd.textContent = "round " + rounds[i]; ch.textContent = i ? nch + " of 16 bytes changed" : "";
      };
    },
    c9_median3x3: function (box, T) {
      var h = T.hero, W = 600, s = sv("svg", { viewBox: "0 0 " + W + " 200", width: "100%", role: "img", "aria-label": "Window presented and median result, from the model" });
      box.appendChild(s);
      s.appendChild(sv("text", { x: 10, y: 16 }, "window presented this clock"));
      s.appendChild(sv("text", { x: 230, y: 16 }, "window from " + h.lat + " clock earlier, sorted"));
      s.appendChild(sv("text", { x: 230 + 4 * 40 + 18, y: 50, "text-anchor": "middle" }, "fifth"));
      var g = [], gt = [];
      for (var k = 0; k < 9; k++) {
        var x = 10 + (k % 3) * 50, y = 26 + Math.floor(k / 3) * 50;
        var r = sv("rect", { x: x, y: y, width: 46, height: 46, class: "pix" }), t = sv("text", { x: x + 23, y: y + 28, "text-anchor": "middle" }, "");
        s.appendChild(r); s.appendChild(t); g.push(r); gt.push(t);
      }
      var srt = [], st2 = [];
      for (var q = 0; q < 9; q++) {
        var x2 = 230 + q * 40, r2 = sv("rect", { x: x2, y: 60, width: 36, height: 36, class: "pix" }), t2 = sv("text", { x: x2 + 18, y: 83, "text-anchor": "middle" }, "");
        s.appendChild(r2); s.appendChild(t2); srt.push(r2); st2.push(t2);
      }
      var box5 = sv("rect", { x: 230 + 4 * 40 - 4, y: 56, width: 44, height: 44, class: "ink", "stroke-width": 2.5 }); s.appendChild(box5);
      var res = sv("text", { x: 230, y: 130, class: "big" }, ""); s.appendChild(res);
      return function (i) {
        var w = h.in[i], so = h.sorted[i];
        for (var k = 0; k < 9; k++) {
          if (w) { g[k].style.fill = "rgb(" + w[k] + "," + w[k] + "," + w[k] + ")"; gt[k].textContent = w[k]; gt[k].setAttribute("class", w[k] > 127 ? "dark" : "light"); }
          else { g[k].style.fill = "none"; gt[k].textContent = ""; }
          if (so) { srt[k].style.fill = "rgb(" + so[k] + "," + so[k] + "," + so[k] + ")"; st2[k].textContent = so[k]; st2[k].setAttribute("class", so[k] > 127 ? "dark" : "light"); }
          else { srt[k].style.fill = "none"; st2[k].textContent = ""; }
        }
        box5.style.opacity = so ? 1 : .2; res.textContent = so ? "median " + so[4] : "no result this clock";
      };
    },
    c14_systolic_matmul: function (box, T) {
      var h = T.hero, W = 600, n = h.rows.length, L = h.lat, s = sv("svg", { viewBox: "0 0 " + W + " 190", width: "100%", role: "img", "aria-label": "Rows entering, in flight for the latency, and results leaving, from the model" });
      box.appendChild(s);
      s.appendChild(sv("text", { x: 10, y: 16 }, "rows waiting"));
      s.appendChild(sv("text", { x: 170, y: 16 }, "in flight for " + L + " clocks"));
      s.appendChild(sv("text", { x: 170, y: 34 }, "(each row times the 4 x 4 weights)"));
      s.appendChild(sv("text", { x: 480, y: 16 }, "results out"));
      var slots = [];
      for (var k = 0; k < L; k++) { var r = sv("rect", { x: 170 + k * 38, y: 70, width: 34, height: 34, class: "ink", "stroke-width": 1 }); s.appendChild(r); slots.push([r, sv("text", { x: 170 + k * 38 + 17, y: 92, "text-anchor": "middle" }, "")]); s.appendChild(slots[k][1]); }
      var waiting = sv("text", { x: 10, y: 92 }, ""), done = sv("text", { x: 480, y: 92 }, ""), last = sv("text", { x: 170, y: 150 }, "");
      s.appendChild(waiting); s.appendChild(done); s.appendChild(last);
      return function (i) {
        var nextIn = 0; for (var t = 0; t <= i; t++) if (h.in[t] != null) nextIn = h.in[t] + 1;
        var outN = 0; for (var t2 = 0; t2 <= i; t2++) if (h.out[t2] != null) outN = h.out[t2] + 1;
        waiting.textContent = nextIn < n ? (n - nextIn) + " rows" : "none";
        done.textContent = outN + " of " + n + " rows";
        slots.forEach(function (sl, k) {
          var row = i - k >= 0 && h.in[i - k] != null ? h.in[i - k] : null;
          sl[0].setAttribute("class", row != null ? "fillink" : "ink"); sl[1].textContent = row != null ? "r" + row : ""; sl[1].setAttribute("class", row != null ? "inv" : "");
        });
        var o = h.out[i]; last.textContent = o != null ? "row " + o + " x W = " + h.C[o].join("  ") : "";
      };
    }
  };
  function mountTrace(root) {
    var T = D.trace; if (!T) return;
    var heroFn = null, art = root.querySelector(".hero-art"), id = root.getAttribute("data-hero");
    if (art && HEROES[id]) { heroFn = HEROES[id](art, T); var hs = art.querySelector("svg"); if (hs) hs.style.maxWidth = id === "t1_elevator_fsm" ? "400px" : "680px"; }
    var wv = mountWave(root.querySelector(".wave"), T);
    Player(root, T.x.length, function (i) { if (heroFn) heroFn(i); wv(i); return T.captions[i]; }, { autoplay: !!heroFn, interval: 900 });
  }
  var tr = document.getElementById("trace"); if (tr) mountTrace(tr);

  /* ---------- problems index: filter by domain, tier, board (the list is complete without script) ---------- */
  (function () {
    var sels = document.querySelectorAll(".filters select"); if (!sels.length) return;
    var cards = document.querySelectorAll(".pcard"), secs = document.querySelectorAll("details.dom"), cnt = document.getElementById("f-count");
    function apply() {
      var f = {}; sels.forEach(function (s) { f[s.dataset.f] = s.value; });
      var shown = 0;
      cards.forEach(function (c) { var ok = (!f.domain || c.dataset.domain === f.domain) && (!f.tier || c.dataset.tier === f.tier) && (!f.board || c.dataset.board === f.board); c.hidden = !ok; if (ok) shown++; });
      secs.forEach(function (s) { s.hidden = !s.querySelector(".pcard:not([hidden])"); if (f.domain || f.tier || f.board) s.open = !s.hidden; });
      if (cnt) cnt.textContent = shown + " of " + cards.length + " shown";
    }
    sels.forEach(function (s) { s.addEventListener("change", apply); });
    document.querySelectorAll(".dombars a.dl").forEach(function (a) {
      a.addEventListener("click", function (e) { var d = document.getElementById("f-domain"); if (!d || !d.querySelector('option[value="' + a.dataset.dom + '"]')) return; e.preventDefault(); d.value = a.dataset.dom; apply(); document.querySelector(".filters").scrollIntoView(); });
    });
    apply();
  })();
  var h = document.getElementById("hero-player"); if (h) mountReplay(h, "hero");
  var r = document.getElementById("replay"); if (r) mountReplay(r, "full");
  var ila = document.getElementById("ila"); if (ila) mountILA(ila);

  /* ---------- flow notes: a bus crossing a two-flop synchroniser (frames from site/flow_model.py) ---------- */
  function mountTear(root) {
    var T = D.flow_notes && D.flow_notes.tear; if (!T) return;
    var bus = "binary", extra = true, Fr = T.configs.binary_extra, p;
    var tog = el("div", { class: "tog" });
    function group(label, opts, cur, set) {
      var g = el("div", { class: "grp", role: "group", "aria-label": label }, [el("span", { text: label })]), bs = [];
      opts.forEach(function (o) {
        var b = el("button", { type: "button", text: o[1], "aria-pressed": String(o[0] === cur) });
        b.onclick = function () { set(o[0]); bs.forEach(function (x, k) { x.setAttribute("aria-pressed", String(opts[k][0] === o[0])); }); };
        bs.push(b); g.appendChild(b);
      });
      tog.appendChild(g);
    }
    group("Bus", [["binary", "Binary counter"], ["gray", "Gray counter"]], bus, function (v) { bus = v; reload(); });
    group("Extra cycle", [[false, "Off"], [true, "On"]], extra, function (v) { extra = v; reload(); });
    root.appendChild(tog);
    var W = 400, svg = sv("svg", { viewBox: "0 0 400 190", role: "img", "aria-label": "Source bus, first flop and second flop of the synchroniser" });
    var defs = sv("defs"); var pat = sv("pattern", { id: "hatchhold", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
    pat.appendChild(sv("rect", { width: 5, height: 5, fill: "var(--bg)" })); pat.appendChild(sv("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: "var(--ink)", "stroke-width": 2 }));
    defs.appendChild(pat); svg.appendChild(defs);
    var rowY = [14, 74, 134], names = ["source bus", "flop 1", "flop 2"], cells = [];
    names.forEach(function (n, r) {
      svg.appendChild(sv("text", { x: 6, y: rowY[r] + 23 }, n));
      var row = [];
      for (var j = 0; j < 4; j++) {
        var g = sv("g"), x = 150 + j * 60;
        var rc = sv("rect", { x: x, y: rowY[r], width: 40, height: 36, class: "bit0" });
        var tx = sv("text", { x: x + 16, y: rowY[r] + 23, class: "big" }, "0");
        g.appendChild(rc); g.appendChild(tx); svg.appendChild(g); row.push([rc, tx]);
      }
      cells.push(row);
    });
    [0, 1].forEach(function (r) { for (var j = 0; j < 4; j++) { var x = 170 + j * 60; svg.appendChild(sv("path", { class: "ink", d: "M" + x + " " + (rowY[r] + 36) + " L" + x + " " + (rowY[r + 1]) })); } });
    root.appendChild(svg);
    var cap = el("p", { class: "cap", "aria-live": "polite" }); root.appendChild(cap);
    var ch = sv("svg", { viewBox: "0 0 400 132", role: "img", "aria-label": "Source value and sampled value over the cycles" });
    var X0 = 34, DX = 360 / T.frames, Y = function (v) { return 108 - v * 6; };
    ch.appendChild(sv("text", { x: 6, y: 10 }, "value, 0 to 15"));
    var cursor = sv("rect", { class: "cursor", x: X0, y: 14, width: DX, height: 96 }); ch.appendChild(cursor);
    ch.appendChild(sv("line", { class: "rule", x1: X0, y1: 108, x2: 394, y2: 108 }));
    ch.appendChild(sv("text", { x: 290, y: 126 }, "destination cycle"));
    var lSrc = sv("path", { class: "line-ink" }), lSeen = sv("path", { class: "line-seen" }); ch.appendChild(lSrc); ch.appendChild(lSeen);
    var marks = sv("g"); ch.appendChild(marks);
    ch.appendChild(sv("text", { x: 6, y: 126 }, "cycle 0 at left"));
    root.appendChild(ch);
    var leg = el("p", { class: "small muted", text: "Chart: solid line is the source value, dashed line is the value the destination sees, a ringed point is a torn value." });
    root.appendChild(leg);
    function path(vals) {
      var d = ""; vals.forEach(function (v, t) { var x = X0 + t * DX; d += (t ? "L" : "M") + x.toFixed(1) + " " + Y(v) + " L" + (x + DX).toFixed(1) + " " + Y(v) + " "; });
      return d;
    }
    function reload() {
      Fr = T.configs[bus + "_" + (extra ? "extra" : "plain")];
      lSrc.setAttribute("d", path(Fr.map(function (f) { return f.cur; })));
      lSeen.setAttribute("d", path(Fr.map(function (f) { return f.seen; })));
      while (marks.firstChild) marks.removeChild(marks.firstChild);
      Fr.forEach(function (f, t) { if (f.torn) marks.appendChild(sv("circle", { class: "torn", cx: (X0 + t * DX + DX / 2).toFixed(1), cy: Y(f.seen), r: 5 })); });
      if (p) p.goto(0);
    }
    function draw(rowI, bits, held) {
      for (var j = 0; j < 4; j++) {
        var c = cells[rowI][j], b = bits[j];
        var isHeld = held && held[j];
        c[0].setAttribute("class", isHeld ? "held" : (b ? "bit1" : "bit0"));
        c[1].textContent = b; c[1].setAttribute("class", "big" + (b && !isHeld ? " b1" : ""));
      }
    }
    function frame(i) {
      var f = Fr[i];
      draw(0, f.src); draw(1, f.f1, f.held); draw(2, f.f2);
      cursor.setAttribute("x", (X0 + i * DX).toFixed(1));
      var h = []; f.held.forEach(function (x, k) { if (x) h.push(k + 1); });
      var code = bus === "gray" ? "Gray code" : "binary";
      var c = "Cycle " + i + ": the source value is " + f.cur + " (" + code + " bits " + f.src.join("") + ")" +
        (i % T.hold === 0 && i ? ", just changed from " + f.prev : "") + ". ";
      c += h.length ? "Flop 1 keeps its old value for bit" + (h.length > 1 ? "s " : " ") + h.join(" and ") + " (counting from the left). " : "";
      c += "The destination sees " + f.seen + (f.torn ? ", which is neither " + f.cur + " nor " + f.prev + ": a torn value." : (f.seen === f.cur ? "." : ", the previous value."));
      return c;
    }
    p = Player(root, T.frames, frame, { interval: 700 });
    reload();
  }
  var tr = document.getElementById("tear"); if (tr) mountTear(tr);

  /* ---------- the agent page (brief 43): a recorded run through the live figure; frames from agent_graph.json ---------- */
  var PH = ["work", "gate", "review", "advance"];
  var RL = { clarify: "Clarifier", model: "Modeller", tests: "Verifier", rtl: "Designer" };
  function agFrames(R) {
    var F = [];
    R.visits.forEach(function (v, i) { PH.forEach(function (ph) { F.push({ v: v, i: i, ph: ph }); }); });
    var last = R.visits[R.visits.length - 1];
    if (last.next.kind === "end") F.push({ v: last, i: R.visits.length - 1, ph: "end" });
    return F;
  }
  function wrapTxt(t, n) {
    var out = [], line = "";
    String(t).split(/\s+/).forEach(function (w) { if (line && (line + " " + w).length > n) { out.push(line); line = w; } else line = (line ? line + " " : "") + w; });
    if (line) out.push(line);
    return out;
  }
  function mountAgent(root) {
    var A = D.agent_graph; if (!A) return;
    var S = A.stages, host0 = root.querySelector(".phost"), tmpl = host0.innerHTML, sel = root.querySelector(".runsel"), info = root.querySelector(".runinfo");
    var lab = {}; S.forEach(function (s) { lab[s.n] = s.label; });
    var cur = 0, btns = [], raf = null;
    A.replays.forEach(function (R, k) {
      var b = el("button", { type: "button", "aria-pressed": String(k === 0), text: R.title + " (" + (R.harness === "deepagents" ? "Deep Agents" : "Claude Code") + ")" });
      b.onclick = function () { cur = k; btns.forEach(function (x, j) { x.setAttribute("aria-pressed", String(j === k)); }); start(); };
      btns.push(b); sel.appendChild(b);
    });
    function start() {
      var R = A.replays[cur], F = agFrames(R);
      var host = root.querySelector(".phost"), fresh = el("div", { class: "phost" }); fresh.innerHTML = tmpl;
      host.parentNode.replaceChild(fresh, host); host = fresh;
      info.textContent = R.task + ", run " + R.run + ", " + R.date + ". Harness: " + (R.harness === "deepagents" ? "Deep Agents" : "Claude Code " + (R.claude_code || "")) +
        "; model " + R.model + "; customer played by " + R.oracle + ". " + R.turns + " model turns, " + R.wall_h + " h. Source: " + R.source + ".";
      var svgs = host.querySelectorAll("svg.live");
      function all(q) { var o = []; svgs.forEach(function (s) { s.querySelectorAll(q).forEach(function (e) { o.push(e); }); }); return o; }
      function cls(e, c, on) { if (on) e.classList.add(c); else e.classList.remove(c); }
      function animAll(key, animate) {
        if (raf) cancelAnimationFrame(raf);
        var items = [];
        svgs.forEach(function (s) {
          var tok = s.querySelector("[data-tok]"), path = s.querySelector('[data-e="' + key + '"]');
          if (tok && path) { tok.classList.remove("idle"); items.push([tok, path, path.getTotalLength()]); }
        });
        function put(e) { items.forEach(function (it) { var q = it[1].getPointAtLength(it[2] * e); it[0].setAttribute("cx", q.x.toFixed(1)); it[0].setAttribute("cy", q.y.toFixed(1)); }); }
        if (!animate) { put(1); return; }
        var t0 = null, dur = 560;
        function step(ts) {
          if (t0 === null) t0 = ts;
          var u = Math.min(1, (ts - t0) / dur), e = u < .5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
          put(e); if (u < 1) raf = requestAnimationFrame(step);
        }
        put(0); raf = requestAnimationFrame(step);
      }
      function arcTo(from, to) {
        svgs.forEach(function (s) {
          var a = s.querySelector("[data-rarc]"), c1 = s.querySelector('[data-st="' + from + '"] rect'), c2 = to == null ? null : s.querySelector('[data-st="' + to + '"] rect');
          if (!a) return;
          if (!c1 || !c2) { a.setAttribute("d", ""); return; }
          var x1 = +c1.getAttribute("x") + c1.getAttribute("width") / 2, x2 = +c2.getAttribute("x") + c2.getAttribute("width") / 2, y = +c1.getAttribute("y");
          var d = from === to ? "M" + (x1 - 6) + " " + y + " C" + (x1 - 16) + " " + (y - 18) + ", " + (x1 + 16) + " " + (y - 18) + ", " + (x1 + 6) + " " + (y - 1)
            : "M" + x1 + " " + y + " C" + x1 + " " + (y - 22) + ", " + x2 + " " + (y - 22) + ", " + x2 + " " + (y - 1);
          a.setAttribute("d", d);
        });
      }
      function setText(q, rows) { svgs.forEach(function (s) { var g = s.querySelectorAll(q + " text"), bx = s.querySelector(q + " rect"), n = Math.floor((+bx.getAttribute("width") - 28) / 6.1);
        var flat = []; rows.forEach(function (r, k) { if (k === 0) flat.push(r); else wrapTxt(r, n).forEach(function (x) { flat.push(x); }); });
        g.forEach(function (t, k) { t.textContent = flat[k] || ""; if (k === g.length - 1 && flat.length > g.length) t.textContent += " ..."; }); }); }
      function frame(i) {
        var f = F[i], v = f.v, ph = f.ph, R2 = R;
        var passed = {}; R2.visits.forEach(function (w, j) { if (j < f.i || (j === f.i && PH.indexOf(ph) >= 1 && ph !== "work")) { if (w.gate.pass) passed[w.stage] = 1; } });
        all("[data-st]").forEach(function (g) { var n = +g.dataset.st; cls(g, "cur", n === v.stage && ph !== "end"); cls(g, "done", !!passed[n] && n !== v.stage); cls(g, "bad", n === v.stage && ph !== "work" && v.gate.pass === false); });
        all("[data-n]").forEach(function (g) { cls(g, "on", g.dataset.n === (ph === "end" ? "__end__" : ph)); });
        var key = ph === "work" ? (f.i === 0 ? "__start__~work" : "advance~work") : ph === "gate" ? "work~gate" : ph === "review" ? "gate~review" : ph === "advance" ? "review~advance" : "advance~__end__";
        all("path.ed[data-e]").forEach(function (p) { cls(p, "on", p.dataset.e === key); });
        animAll(key, !reduce);
        var on = {}; v.roles.forEach(function (r) { on[r.role] = 1; });
        all("[data-r]").forEach(function (g) { cls(g, "on", ph === "work" && !!on[g.dataset.r]); });
        var called = {}, offered = {};
        if (ph === "work") v.roles.forEach(function (r) { Object.keys(r.tools || {}).forEach(function (t) { called[t] = (called[t] || 0) + r.tools[t]; }); (r.offered || []).forEach(function (t) { offered[t] = 1; }); });
        if (ph === "end" && !R2.per_visit_tools) called = R2.tool_totals || {};
        all("[data-t]").forEach(function (g) { var t = g.dataset.t; cls(g, "called", !!called[t]); cls(g, "offer", !!offered[t]); g.querySelector(".tc").textContent = called[t] ? called[t] : ""; });
        var gh = ["", "", ""], gcl = "";
        if (ph === "work") gh = ["Waiting for the gate", "The role agents are working; the gate runs when they finish."];
        else { gh = [v.gate.pass === true ? "Passed" : v.gate.pass === false ? "Failed" : (v.roles.length ? "Stopped" : "No work"), v.gate.text]; gcl = v.gate.pass === true ? "pass" : v.gate.pass === false ? "fail" : ""; }
        all("[data-gate]").forEach(function (g) { cls(g, "pass", gcl === "pass"); cls(g, "fail", gcl === "fail"); });
        setText("[data-gate]", gh);
        var nh = ["", ""];
        if (ph === "advance" || ph === "end") {
          var nx = v.next;
          nh = nx.kind === "next" ? ["Next stage: " + nx.to + ", " + lab[nx.to], "The gates passed, so the controller moves on."]
            : nx.kind === "repair" ? ["Repair: back to stage " + nx.to + ", " + lab[nx.to], "The stage that owns the failure gets another visit."]
            : ["End", nx.text.charAt(0).toUpperCase() + nx.text.slice(1) + "."];
          arcTo(v.stage, nx.kind === "end" ? null : nx.to);
        } else arcTo(v.stage, null);
        all("[data-next]").forEach(function (g) { cls(g, "on", ph === "advance" || ph === "end"); });
        setText("[data-next]", nh);
        var head = "Stage " + v.stage + ", " + lab[v.stage] + ", visit " + v.visit + " of " + v.visits + ". ";
        if (ph === "work") {
          if (!v.roles.length) return head + "Work: nothing runs; the stage has used its visits.";
          return head + "Work: " + v.roles.map(function (r) {
            var t = Object.keys(r.tools || {}).map(function (k) { return k + " " + r.tools[k]; }).join(", ");
            var rf = Object.keys(r.refused || {}).map(function (k) { return k + " " + r.refused[k]; }).join(", ");
            return "the " + RL[r.role] + (r.repair ? " repairs its own files" : "") + (r.turns != null ? " (" + r.turns + " of " + r.allowed + " turns" + (r.ended === "stage_budget" ? ", its whole budget" : "") + ")" : "") +
              (t ? "; tool calls: " + t : "") + (rf ? "; refused by the jail or the schema: " + rf : "");
          }).join("; ") + (R2.per_visit_tools ? "." : ". This run's record does not keep tool calls per visit; the tools offered are outlined.");
        }
        if (ph === "gate") return head + "Gate: " + v.gate.text;
        if (ph === "review") return head + "Review: " + v.review + ".";
        if (ph === "advance") return head + "Advance: " + (v.next.kind === "end" ? "end the run (" + v.next.text + ")." : v.next.kind === "repair" ? "go back to stage " + v.next.to + " for a repair." : "move on to stage " + v.next.to + ".");
        return "End of the run. " + (R2.result ? R2.result : "Hidden tests passed: " + R2.hidden + ".") + (R2.per_visit_tools ? "" : " Tool calls over the whole run are shown on the tool layer.");
      }
      Player(host, F.length, frame, { autoplay: true, interval: 1000 });
    }
    start();
  }
  /* ---------- the home page's feedback loop (brief 47): a recorded run travels the bench; frames from loop.json ---------- */
  function mountLoop(root) {
    var L = D.loop; if (!L) return;
    var host = root.querySelector(".phost"), svgs = host.querySelectorAll("svg.loop"), F = L.tour, raf = null;
    function all(q) { var o = []; svgs.forEach(function (s) { s.querySelectorAll(q).forEach(function (e) { o.push(e); }); }); return o; }
    function cls(e, c, on) { if (on) e.classList.add(c); else e.classList.remove(c); }
    function anchor(s, at) {                       /* where the token rests at a station: off the text */
      var p = at === "agents" ? s.querySelector('[data-p^="r-"]') : s.querySelector('[data-p="o-' + at + '"]');
      if (!p) return null;
      var n = p.getTotalLength(), q = p.getPointAtLength(at === "agents" ? n : 0);
      return [q.x, q.y];
    }
    function move(f, animate) {
      if (raf) cancelAnimationFrame(raf);
      var items = [];
      svgs.forEach(function (s) {
        var tok = s.querySelector("[data-tok]"), segs = [], tot = 0;
        f.path.forEach(function (pp) { var el = s.querySelector('[data-p="' + pp[0] + '"]'); if (el) { var n = el.getTotalLength(); segs.push([el, n, pp[1]]); tot += n; } });
        items.push([tok, segs, tot, s]);
        tok.classList.remove("idle");
      });
      function put(e) {
        items.forEach(function (it) {
          var tok = it[0], segs = it[1], d = it[2] * e, q = null;
          if (!segs.length) { var a = anchor(it[3], f.at); if (a) { tok.setAttribute("cx", a[0].toFixed(1)); tok.setAttribute("cy", a[1].toFixed(1)); } return; }
          for (var k = 0; k < segs.length; k++) {
            if (d <= segs[k][1] || k === segs.length - 1) { var u = Math.min(d, segs[k][1]); q = segs[k][0].getPointAtLength(segs[k][2] ? segs[k][1] - u : u); break; }
            d -= segs[k][1];
          }
          tok.setAttribute("cx", q.x.toFixed(1)); tok.setAttribute("cy", q.y.toFixed(1));
        });
      }
      if (!animate || !f.path.length) { put(1); return; }
      var t0 = null, dur = 520 + 140 * Math.max(0, f.path.length - 1);
      function step(ts) {
        if (t0 === null) t0 = ts;
        var u = Math.min(1, (ts - t0) / dur), e = u < .5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
        put(e); if (u < 1) raf = requestAnimationFrame(step);
      }
      put(0); raf = requestAnimationFrame(step);
    }
    function frame(i) {
      var f = F[i], on = {};
      f.path.forEach(function (pp) { on[pp[0]] = 1; });
      all("[data-s]").forEach(function (g) { cls(g, "on", g.dataset.s === f.at || (f.ph === "work" && g.dataset.s === "agents")); });
      all("[data-fb]").forEach(function (g) { cls(g, "on", g.dataset.fb === f.fb); });
      all("[data-g]").forEach(function (g) { var me = f.ph === "decide" && g.dataset.g === f.at; cls(g, "pass", me && f.gate === "pass"); cls(g, "fail", me && f.gate === "fail"); });
      all("path[data-p]").forEach(function (p) { cls(p, "on", !!on[p.dataset.p]); cls(p, "fail", !!on[p.dataset.p] && f.rail === "fail");
        if (on[p.dataset.p]) p.parentNode.insertBefore(p, p.parentNode.querySelector("[data-tok]")); });   /* lit paths drawn over the shared rail */
      all("[data-person]").forEach(function (g) { cls(g, "on", g.dataset.person === f.person); });
      move(f, !reduce);
      if (strip) { var vi = vOf[i]; vbox.forEach(function (b, k) { cls(b, "now", k === vi); cls(b, "past", vi != null && k < vi); }); }
      return f.cap;
    }
    /* the run's stage visits in order, one box each; a repair (a visit to the same or an earlier stage, as loop.py counts it) is hatched */
    var V = [], vOf = [], key = null;
    F.forEach(function (f, i) {
      if (f.stage == null) { vOf.push(V.length ? V.length - 1 : null); return; }
      var k = f.stage + "/" + f.visit;
      if (k !== key) { V.push({ stage: f.stage, visit: f.visit, visits: f.visits, rep: V.length > 0 && f.stage <= V[V.length - 1].stage }); key = k; }
      vOf.push(V.length - 1);
    });
    var strip = null, vbox = [];
    if (V.length > 1) {
      var nrep = V.filter(function (v) { return v.rep; }).length;
      strip = el("div", { class: "visits", role: "img", "aria-label": "Stage visits in this run: " + V.length + ", of them " + nrep + " repairs" });
      strip.appendChild(el("span", { class: "vlab small muted", text: V.length + " stage visits by stage number; hatched, the " + nrep + " repairs:" }));
      V.forEach(function (v) { var b = el("span", { class: "vb" + (v.rep ? " rep" : ""), text: String(v.stage), title: "stage " + v.stage + ", visit " + v.visit + " of " + v.visits + (v.rep ? ", a repair" : "") }); vbox.push(b); strip.appendChild(b); });
      host.insertBefore(strip, host.querySelector(".cap"));
    }
    Player(host, F.length, frame, { autoplay: true, interval: 1150 });
  }
  /* ---------- showcase graphics kit (brief 61): a hero replayed from a project's committed data ----------
     Contract: docs/showcase_pages.md. Each kind returns {n, frame(i) -> caption}; the Player gives play, step, scrub,
     speed and reset; under reduced motion nothing plays and the last frame (the whole result) is shown. */
  /* wave with stages (docs/showcase_pages.md, "wave" options): a strip of the run's stages above the plot, the samples
     revealed as the capture runs, marks (trigger, a change) that appear when the reveal reaches them. Frames: one per
     stage caption before the capture, one per sample while the "during" stage is lit, one per caption after it. The last
     frame shows everything, so reduced motion (which jumps to it) loses nothing. Text in the plot is at least 11 units in
     a 360-unit-wide drawing, so it stays legible at 390 px. */
  function stagedWave(art, T) {
    var staged = !!T.stages;
    /* the drawing is as wide as its box (360 to 720 units), so 13-unit text is about 12 to 13 px from a phone to a desktop;
       below 520 units the signal names sit above their traces and the traces get the full width */
    var n = T.x.length, W = Math.max(360, Math.min(720, Math.round(art.clientWidth || 360))), narrow = W < 520;
    var LW = narrow ? 0 : 76, RH = narrow ? 52 : 44, marksIn = T.marks || [];
    var ROWH = narrow ? 22 : 16;                     /* a mark-label row: the text size (16 or 13 units) plus a gap */
    var MB = marksIn.length ? ROWH * Math.min(2, marksIn.length) + 4 : 0;    /* a band above the axis for the mark labels */
    var AX = 24 + MB, H = AX + T.signals.length * RH + 6, MINV = Math.min(n, 6);
    var frames = [];
    if (!staged) for (var q = 0; q < n; q++) frames.push({ stage: -1, show: q, m: n, ghost: false, cap: (T.captions && T.captions[q]) || null });
    (T.stages || []).forEach(function (st, si) {
      var caps = st.captions || [];
      if (st.phase === "before") caps.forEach(function (c) { frames.push({ stage: si, show: -1, m: n, ghost: true, cap: c }); });
      if (st.phase === "during") {
        caps.forEach(function (c) { frames.push({ stage: si, show: -1, m: 0, ghost: false, cap: c }); });
        for (var k = 0; k < n; k++) frames.push({ stage: si, show: k, m: k + 1, ghost: false, cap: (T.captions && T.captions[k]) || null });
      }
      if (st.phase === "after") caps.forEach(function (c) { frames.push({ stage: si, show: n - 1, m: n, ghost: false, cap: c }); });
    });
    var items = [];
    if (staged) {
      var strip = el("ol", { class: "stagestrip", "aria-label": "Stages of the run" });
      items = T.stages.map(function (st) {
        var li = el("li", {}, [el("span", { class: "sn", text: st.name }), el("span", { class: "sf", text: st.fact || "" })]);
        strip.appendChild(li); return li;
      });
      art.appendChild(strip);
    }
    var label = T.alt || ("Waveform of " + T.signals.map(function (g) { return g.name; }).join(", ") + " over " + n + " " + T.unit + "s");
    var s = sv("svg", { viewBox: "0 0 " + W + " " + H, width: "100%", role: "img", class: "kitsvg stagedwave" + (narrow ? " narrow" : ""), "aria-label": label });
    art.appendChild(s);
    if (T.key) art.appendChild(el("p", { class: "small muted wavekey", text: T.key }));
    if (T.alt) art.appendChild(el("p", { class: "visually-hidden", text: T.alt }));
    var step = T.tick || Math.max(1, Math.ceil(n / 6));
    /* one frame of the drawing: samples 0..m-1 on an axis sized to what has been revealed (at least MINV samples), the
       whole capture faint before the capture stage starts (never an empty grid), marks once the reveal reaches them */
    function render(m, ghost) {
      while (s.firstChild) s.removeChild(s.firstChild);
      s.appendChild(sv("title", {}, label));
      var vis = staged ? Math.max(m, MINV) : n, CW = (W - LW - 4) / vis;
      function X(i) { return LW + i * CW; }
      s.appendChild(sv("text", { x: 0, y: AX - 9, class: "kt" }, T.unit));
      for (var i = 0; i < vis; i++) if (T.x[i] % step === 0 && X(i) + CW / 2 > (narrow ? 44 : LW)) {
        s.appendChild(sv("line", { x1: X(i) + CW / 2, x2: X(i) + CW / 2, y1: AX - 6, y2: AX - 2, class: "rule" }));
        s.appendChild(sv("text", { x: X(i) + CW / 2, y: AX - 9, "text-anchor": "middle", class: "kt" }, T.x[i]));
      }
      var plot = sv("g", ghost ? { class: "ghost", opacity: ".3" } : {});
      T.signals.forEach(function (g, r) {
        var y0 = AX + r * RH, top = y0 + (narrow ? 20 : 8), bot = y0 + RH - 9, mid = (top + bot) / 2;
        s.appendChild(sv("text", narrow ? { x: 0, y: y0 + 14, class: "kl" } : { x: 0, y: mid + 4, class: "kl" },
                         !narrow && g.name.length > 9 ? g.name.slice(0, 8) + "." : g.name));
        s.appendChild(sv("line", { x1: LW, x2: W - 4, y1: y0 + RH - 1, y2: y0 + RH - 1, class: "rule" }));
        if (g.kind === "bit") {
          var d = "";
          for (var k = 0; k < m; k++) { var y = g.v[k] ? top : bot; d += (k ? "L" : "M") + X(k).toFixed(1) + " " + y + " L" + X(k + 1).toFixed(1) + " " + y + " "; }
          if (d) plot.appendChild(sv("path", { d: d, class: "ink", "stroke-width": 1.6 }));
        } else if (g.kind === "wave") {
          var lo = g.lo != null ? g.lo : Math.min.apply(null, g.v), hi = g.hi != null ? g.hi : Math.max.apply(null, g.v); if (hi === lo) hi = lo + 1;
          var dw = "";
          for (var k2 = 0; k2 < m; k2++) { var yv = bot - (bot - top) * (g.v[k2] - lo) / (hi - lo); dw += (k2 ? "L" : "M") + (X(k2) + CW / 2).toFixed(1) + " " + yv.toFixed(1) + " "; }
          if (dw) plot.appendChild(sv("path", { d: dw, class: "ink", "stroke-width": 1.6 }));
        } else {
          var a = 0;
          for (var k3 = 1; k3 <= m; k3++) {
            if (k3 === m || g.v[k3] !== g.v[a]) {
              var x1 = X(a), x2 = X(k3), txt = g.kind === "text" ? String(g.v[a]) : fmtv(g, g.v[a]);
              plot.appendChild(sv("path", { d: "M" + x1.toFixed(1) + " " + mid + " L" + (x1 + 3).toFixed(1) + " " + top + " L" + (x2 - 3).toFixed(1) + " " + top + " L" + x2.toFixed(1) + " " + mid + " L" + (x2 - 3).toFixed(1) + " " + bot + " L" + (x1 + 3).toFixed(1) + " " + bot + " Z", class: "ink", "stroke-width": 1.2 }));
              if (x2 - x1 > txt.length * 8 + 8) plot.appendChild(sv("text", { x: x1 + 5, y: mid + 4, class: "kv" }, txt));
              a = k3;
            }
          }
        }
      });
      s.appendChild(plot);
      if (!staged && frames.length) {            /* plain: a cursor band on the current sample */
        var kc = Math.max(0, curShow);
        s.appendChild(sv("rect", { x: X(kc), y: AX - 2, width: CW, height: T.signals.length * RH + 2, class: "cursor" }));
      }
      /* marks: a vertical line at the sample, its label in the band above the axis (two rows, so labels never overprint);
         a mark on a signal also rings that signal's change */
      marksIn.forEach(function (mk, j) {
        var k = T.x.indexOf(mk.x);
        if (k < 0 || (staged && !ghost && k >= m) || ghost) return;
        var r = mk.signal ? T.signals.map(function (q) { return q.name; }).indexOf(mk.signal) : -1;
        var x = r >= 0 ? X(k) : X(k) + CW / 2, ly = (narrow ? 16 : 13) + (j % 2) * ROWH;
        var g = sv("g", { class: "kmarkg" });
        g.appendChild(sv("line", { x1: x, x2: x, y1: ly + 3, y2: AX + T.signals.length * RH, class: "kmark" }));
        if (r >= 0) g.appendChild(sv("rect", { x: x - 4, y: AX + r * RH + (narrow ? 17 : 5), width: 8, height: RH - (narrow ? 24 : 12), class: "kring" }));
        var right = x > W * 0.6;
        g.appendChild(sv("text", { x: right ? x - 3 : x + 3, y: ly, class: "kt kml", "text-anchor": right ? "end" : "start" }, mk.label));
        s.appendChild(g);
      });
    }
    var curShow = 0;
    return { n: frames.length, interval: 650, frame: function (i) {
      var F = frames[i];
      curShow = F.show;
      items.forEach(function (li, j) { li.classList.toggle("on", j === F.stage); li.classList.toggle("done", j < F.stage); });
      render(F.m, F.ghost);
      if (F.cap) return F.cap;
      var k = Math.max(0, F.show);
      var vals = T.signals.map(function (g) { return g.name + " " + fmtv(g, g.v[k]); }).join(", ");
      return T.unit + " " + T.x[k] + ": " + vals + ".";
    } };
  }
  function nf(v) { return Math.abs(v) >= 100 ? String(Math.round(v)) : String(+v.toPrecision(3)); }
  var KIT = {
    wave: function (art, T) {
      return stagedWave(art, T);        /* with or without stages: the legible kit plot (docs/showcase_pages.md) */
    },
    hist: function (art, H) {
      var xs = H.samples, N = xs.length, B = H.bins;
      var lo = H.lo != null ? H.lo : Math.min.apply(null, xs), hi = H.hi != null ? H.hi : Math.max.apply(null, xs); if (hi === lo) hi = lo + 1;
      function bin(v) { return Math.min(B - 1, Math.max(0, Math.floor((v - lo) / (hi - lo) * B))); }
      var full = new Array(B).fill(0); xs.forEach(function (v) { full[bin(v)]++; });
      var top = Math.max.apply(null, full);
      /* the running count has its own row (y 12) above the mark labels (y T0 - 10), so the two never overprint */
      var W = 360, Ht = 224, L = 34, R = 10, T0 = 40, Bo = 188, bw = (W - L - R) / B;
      var s = sv("svg", { viewBox: "0 0 " + W + " " + Ht, width: "100%", role: "img", class: "kitsvg",
        "aria-label": "Histogram of " + N + " " + (H.label || "samples") + " in " + H.unit + ", from " + nf(lo) + " to " + nf(hi) });
      s.appendChild(sv("line", { x1: L, x2: W - R, y1: Bo, y2: Bo, class: "ink" }));
      [lo, (lo + hi) / 2, hi].forEach(function (v, k) { s.appendChild(sv("text", { x: L + (W - L - R) * k / 2, y: Bo + 15, "text-anchor": ["start", "middle", "end"][k] }, nf(v))); });
      s.appendChild(sv("text", { x: (W + L) / 2, y: Bo + 31, "text-anchor": "middle" }, (H.label || "value") + " (" + H.unit + ")"));
      s.appendChild(sv("text", { x: L - 4, y: T0 + 4, "text-anchor": "end" }, String(top)));
      s.appendChild(sv("text", { x: L - 4, y: Bo, "text-anchor": "end" }, "0"));
      var bars = full.map(function (_, k) { var r = sv("rect", { x: (L + k * bw + .5).toFixed(1), width: Math.max(1, bw - 1).toFixed(1), y: Bo, height: 0, class: "kbar" }); s.appendChild(r); return r; });
      (H.marks || []).forEach(function (m) {
        var x = L + (W - L - R) * (m.v - lo) / (hi - lo);
        s.appendChild(sv("line", { x1: x, x2: x, y1: T0 - 8, y2: Bo, class: "kmark" }));
        s.appendChild(sv("text", { x: x + 3, y: T0 - 10 }, m.label));
      });
      var head = sv("text", { x: W - R, y: 12, "text-anchor": "end", class: "kcount" }, "");
      s.appendChild(head); art.appendChild(s);
      var steps = Math.min(N, 60);
      return { n: steps, interval: 260, frame: function (i) {
        var m = Math.ceil((i + 1) * N / steps), c = new Array(B).fill(0), seen = xs.slice(0, m);
        seen.forEach(function (v) { c[bin(v)]++; });
        c.forEach(function (v, k) { var h = (Bo - T0) * v / top; bars[k].setAttribute("y", (Bo - h).toFixed(1)); bars[k].setAttribute("height", h.toFixed(1)); });
        var last = xs[m - 1]; bars.forEach(function (b, k) { b.classList.toggle("now", k === bin(last)); });
        var srt = seen.slice().sort(function (a, b) { return a - b; });
        head.textContent = m + " of " + N;
        return m + " of " + N + " " + (H.label || "samples") + " so far; median " + nf(srt[Math.floor((m - 1) / 2)]) + " " + H.unit +
          ", largest " + nf(srt[m - 1]) + " " + H.unit + "; latest " + nf(last) + " " + H.unit + ".";
      } };
    },
    shmoo: function (art, S) {
      var xv = S.x.values, yv = S.y.values, P = S.points, nx = xv.length, ny = yv.length;
      var L = 58, T0 = 10, W = 360, cw = (W - L - 8) / nx, ch = Math.min(26, Math.max(12, 200 / ny)), Ht = T0 + ny * ch + 44;
      var s = sv("svg", { viewBox: "0 0 " + W + " " + Ht, width: "100%", role: "img", class: "kitsvg",
        "aria-label": "Shmoo plot: " + S.y.label + " against " + S.x.label + ", " + P.length + " points measured" });
      function X(v) { return L + xv.indexOf(v) * cw; }
      function Y(v) { return T0 + (ny - 1 - yv.indexOf(v)) * ch; }
      for (var a = 0; a < nx; a++) for (var b = 0; b < ny; b++) s.appendChild(sv("rect", { x: L + a * cw + .5, y: T0 + b * ch + .5, width: cw - 1, height: ch - 1, class: "kcell" }));
      var lab = Math.max(1, Math.ceil(nx / 6));
      xv.forEach(function (v, k) { if (k % lab === 0 || k === nx - 1) s.appendChild(sv("text", { x: L + k * cw + cw / 2, y: T0 + ny * ch + 14, "text-anchor": "middle" }, String(v))); });
      var laby = Math.max(1, Math.ceil(ny / 8));
      yv.forEach(function (v, k) { if (k % laby === 0 || k === ny - 1) s.appendChild(sv("text", { x: L - 5, y: Y(v) + ch / 2 + 4, "text-anchor": "end" }, String(v))); });
      s.appendChild(sv("text", { x: (W + L) / 2, y: T0 + ny * ch + 32, "text-anchor": "middle" }, S.x.label));
      s.appendChild(sv("text", { x: 2, y: T0 - 0, class: "kaxis" }, S.y.label));
      function pass(p) { return p.v === "pass" || p.v === 0; }
      var cells = P.map(function (p) { var r = sv("rect", { x: X(p.x) + 1.5, y: Y(p.y) + 1.5, width: cw - 3, height: ch - 3, class: pass(p) ? "kpass" : "kfail" }); r.style.display = "none"; s.appendChild(r); return r; });
      var cur = sv("rect", { x: 0, y: 0, width: cw, height: ch, class: "kcur" }); s.appendChild(cur); art.appendChild(s);
      return { n: P.length, interval: 300, frame: function (i) {
        cells.forEach(function (c, k) { c.style.display = k <= i ? "" : "none"; });
        var p = P[i]; cur.setAttribute("x", X(p.x)); cur.setAttribute("y", Y(p.y));
        var np = 0; for (var k = 0; k <= i; k++) if (pass(P[k])) np++;
        return "Point " + (i + 1) + " of " + P.length + ": " + S.x.label + " " + p.x + ", " + S.y.label + " " + p.y + ": " +
          (pass(p) ? "pass" : "fail" + (typeof p.v === "number" ? " (" + p.v + " " + (S.unit || "errors") + ")" : "")) + ". " + np + " passed so far.";
      } };
    }
  };
  function mountKit(root) {
    var kind = root.getAttribute("data-kit"), d = D[root.getAttribute("data-key")], art = root.querySelector(".kitart");
    if (!d || !KIT[kind] || !art) return;
    var k = KIT[kind](art, d);
    var pl = Player(root, k.n, k.frame, { autoplay: true, interval: k.interval });
    if (reduce) pl.goto(k.n - 1);
  }
  document.querySelectorAll(".kit[data-kit]").forEach(mountKit);
  /* ---------- every development run, by outcome (home): squares added in the order of the run records ---------- */
  var LANES = [["pass", "passed"], ["caught_and_repaired", "gate failed, repaired, passed"], ["internal_stop_hidden_pass", "stopped early, hidden tests pass"],
    ["escape", "escape: own checks passed, hidden failed"], ["fail", "failed"]];
  function mountRuns(root) {
    var d = D.dev, host = root.querySelector(".lanes"); if (!d || !host) return;
    var R = d.runs_list, lanes = {};
    LANES.forEach(function (l) {
      var marks = el("div", { class: "marks" }), cnt = el("span", { class: "cnt" });
      host.appendChild(el("div", { class: "lane" }, [el("span", { class: "lab", text: l[1] }), marks, cnt]));
      lanes[l[0]] = { marks: marks, cnt: cnt };
    });
    var sq = R.map(function (r) {
      var m = el("span", { class: "m " + r.outcome, title: r.task + " run " + r.run + ": hidden tests " + r.tests_passed + " of " + r.tests_total });
      (lanes[r.outcome] || lanes.fail).marks.appendChild(m); return m;
    });
    function frame(i) {
      var c = {};
      sq.forEach(function (m, k) { m.style.visibility = k <= i ? "visible" : "hidden"; m.classList.toggle("now", k === i); if (k <= i) c[R[k].outcome] = (c[R[k].outcome] || 0) + 1; });
      LANES.forEach(function (l) { lanes[l[0]].cnt.textContent = String(c[l[0]] || 0); });
      var r = R[i];
      return "Run " + (i + 1) + " of " + R.length + ": " + r.task + ", attempt " + r.run + ", hidden tests " + r.tests_passed + " of " + r.tests_total + ".";
    }
    var pl = Player(root, R.length, frame, { autoplay: true, interval: 450 });
    if (reduce) pl.goto(R.length - 1);
  }
  /* brief 414: one request's path through the stages, step by step; the captions are the steps written out under the picture */
  function mountJourney(fig) {
    var tabs = fig.querySelector(".jtabs"), runs = Array.prototype.slice.call(fig.querySelectorAll(".jrun")), btns = [];
    runs.forEach(function (root, r) {
      var words = Array.prototype.map.call(root.querySelectorAll(".jsteps li"), function (l) { return l.textContent; });
      var parts = root.querySelectorAll("[data-k]"), more = root.querySelector("details.more");
      var pl = Player(root, words.length, function (i) {
        parts.forEach(function (g) { var k = +g.getAttribute("data-k"); g.style.display = k <= i ? "" : "none"; g.classList.toggle("now", k === i && g.classList.contains("jdot")); });
        return words[i];
      }, { autoplay: r === 0, interval: 1700 });
      if (reduce) pl.goto(words.length - 1);
      root.appendChild(more);
      var b = el("button", { type: "button", "aria-pressed": r === 0 ? "true" : "false", text: root.querySelector("h3").textContent });
      b.onclick = function () {
        runs.forEach(function (o, k) { o.hidden = k !== r; btns[k].setAttribute("aria-pressed", k === r ? "true" : "false"); });
        var pb = root.querySelector('.ctl button[aria-label="Play"]');        // absent while it is already playing
        if (pb && !reduce) pb.click();
      };
      btns.push(b); tabs.appendChild(b);
      if (r) root.hidden = true;
    });
    fig.classList.add("js"); tabs.hidden = false;
  }
  var jf = document.getElementById("journey-fig"); if (jf) mountJourney(jf);
  /* brief 417: the job picture plays the recorded run that reached the board. A step whose check did not pass draws the ring hollow and a little
     way back towards the box before it; the next step is the other try. Everything is drawn and labelled before it starts. */
  function mountJob(root) {
    var steps = JSON.parse(root.getAttribute("data-steps")), marks = Array.prototype.slice.call(root.querySelectorAll(".marker"));
    var pl = Player(root, steps.length, function (i) {
      var row = steps[i][0], ok = steps[i][1];
      marks.forEach(function (m) {
        var at = JSON.parse(m.getAttribute("data-at")), p = at[row], was = at[Math.max(0, row - 1)], x = p[0], y = p[1];
        if (!ok) { x += row ? (was[0] - x) * 0.35 : -24; y += row ? (was[1] - y) * 0.35 : 0; }
        m.style.transform = "translate(" + x + "px," + y + "px)";
        m.classList.toggle("fail", !ok);
      });
      return steps[i][2];
    }, { autoplay: true, interval: 1600 });
    if (reduce) pl.goto(steps.length - 1);
  }
  var jp = document.getElementById("job-play"); if (jp) mountJob(jp);
  var hr = document.getElementById("home-runs"); if (hr) mountRuns(hr);
  var lpr = document.getElementById("loop-player"); if (lpr) mountLoop(lpr);
  var agr = document.getElementById("agent-replay"); if (agr) mountAgent(agr);
  /* pipeline: a focused or clicked stage shows where its failures go back to */
  document.querySelectorAll("svg.pipe").forEach(function (s) {
    function show(n) { s.querySelectorAll(".arc").forEach(function (a) { a.classList.toggle("show", n != null && a.dataset.arc.split("~")[0] === String(n)); });
      s.querySelectorAll(".stg").forEach(function (g) { g.classList.toggle("sel", g.dataset.s === String(n)); }); }
    s.querySelectorAll(".stg").forEach(function (g) {
      g.addEventListener("focus", function () { show(g.dataset.s); });
      g.addEventListener("click", function () { show(g.dataset.s); });
      g.addEventListener("mouseenter", function () { show(g.dataset.s); });
    });
    show(2);
  });
  /* block-design viewer: level tabs and the per-block details panel, from the graph in a data block */
  function mountBlockDesign(sec) {
    var g = D[sec.dataset.key]; if (!g) return;
    var drawer = sec.querySelector(".bddrawer"), blocks = {};
    Object.keys(g.levels).forEach(function (k) { g.levels[k].blocks.forEach(function (b) { blocks[b.id] = b; }); });
    function fmt(v) { return v == null ? "" : (typeof v === "number" && !Number.isInteger(v) ? String(+v.toFixed(3)) : String(v)); }
    function hex(v) { return "0x" + v.toString(16).toUpperCase().padStart(8, "0"); }
    function kv(rows) { var dl = el("dl", {"class": "kv"}); rows.forEach(function (r) { if (r[1] === "" || r[1] == null) return; dl.appendChild(el("dt", {text: r[0]})); dl.appendChild(el("dd", {text: String(r[1])})); }); return dl; }
    function tbl(head, rows) {
      var t = el("table"), th = el("tr"); head.forEach(function (h) { th.appendChild(el("th", {text: h})); });
      t.appendChild(el("thead", {}, [th])); var tb = el("tbody"); t.appendChild(tb);
      rows.forEach(function (r) { var tr = el("tr"); r.forEach(function (c) { tr.appendChild(el("td", {text: fmt(c)})); }); tb.appendChild(tr); });
      return el("div", {"class": "tablewrap", tabindex: "0"}, [t]);
    }
    function ptable(rows) {
      var t = el("table", {"class": "bdparams"}), th = el("tr"); ["Name", "Value", "Where the value came from"].forEach(function (h) { th.appendChild(el("th", {text: h})); });
      t.appendChild(el("thead", {}, [th])); var tb = el("tbody"); t.appendChild(tb);
      rows.forEach(function (p) { var tr = el("tr"); tr.appendChild(el("td", {"class": "nm", text: p.name})); tr.appendChild(el("td", {"class": "vl", text: fmt(p.shown != null ? p.shown : p.value)})); tr.appendChild(el("td", {"class": "og", text: p.origin})); tb.appendChild(tr); });
      return el("div", {"class": "tablewrap", tabindex: "0"}, [t]);
    }
    var sheet = function () { return window.matchMedia && window.matchMedia("(max-width: 640px)").matches; };
    var beside = function () { return window.matchMedia && window.matchMedia("(min-width: 1900px)").matches; };
    var cur = null;
    function showLevel(k) {
      sec.querySelectorAll(".bdlevel").forEach(function (d) { d.hidden = d.dataset.level !== k; });
      sec.querySelectorAll(".bdtab").forEach(function (t) { t.setAttribute("aria-pressed", t.dataset.level === k ? "true" : "false"); });
    }
    sec.querySelectorAll(".bdtab").forEach(function (t) { t.addEventListener("click", function () { showLevel(t.dataset.level); }); });
    function show(id, opt) {
      var b = blocks[id]; if (!b) return;
      opt = opt || {}; cur = id;
      if (opt.open && sheet()) drawer.classList.add("open");
      sec.querySelectorAll(".bdblk").forEach(function (x) { x.classList.toggle("sel", x.dataset.id === id); x.setAttribute("aria-pressed", x.dataset.id === id ? "true" : "false"); });
      drawer.textContent = "";
      var back = el("button", {type: "button", "class": "bdback", text: "Back to diagram"});
      back.addEventListener("click", function () { drawer.classList.remove("open"); focusBlock(id); });
      drawer.appendChild(back);
      var kind = {block: "block", hierarchy: "hierarchy", interconnect: "generated interconnect", reset: "generated reset synchroniser"}[b.kind] || b.kind;
      drawer.appendChild(el("h3", {text: b.id + " "}, [el("span", {"class": "tag", text: kind})]));
      if (b.summary) drawer.appendChild(el("p", {text: b.summary}));
      if (b.note) drawer.appendChild(el("p", {"class": "muted", text: b.note}));
      drawer.appendChild(kv([
        ["Component", b.kind === "hierarchy" ? b.component + ".yaml" : b.component + (b.source === "ip_lib" ? " (ip_lib)" : b.source === "flow" ? " (flow component)" : "")],
        ["Variant", b.variant ? b.variant + (b.variants && b.variants.length > 1 ? " (of " + b.variants.join(", ") + ")" : "") : ""],
        ["Module", b.module], ["Instance in the RTL", b.rtl_path],
        ["Wrapper", b.wrapper ? (b.wrapper.kind === "window" ? "generated AXI4-Lite window adapter" : "generated AXI4-Lite register bank") + ": " + b.wrapper.inner.join(", ") : ""],
        ["Clock domain", b.domain ? b.domain + (b.freq_mhz ? ", " + b.freq_mhz + " MHz" : "") : ""]]));
      if (b.kind === "hierarchy") {
        var ob = el("button", {type: "button", text: "Open this hierarchy"});
        ob.addEventListener("click", function () { showLevel(b.id); var f = sec.querySelector('.bdlevel[data-level="' + b.id + '"]'); if (f) f.scrollIntoView({block: "nearest"}); });
        drawer.appendChild(ob);
      }
      if (b.params && b.params.length) { drawer.appendChild(el("h4", {text: "Parameters"})); drawer.appendChild(ptable(b.params)); }
      if (b.ifaces && b.ifaces.length) { drawer.appendChild(el("h4", {text: "Bus interfaces"})); drawer.appendChild(tbl(["Name", "Type", "Role", "Data bits", "Address bits"], b.ifaces.map(function (i) { return [i.name, i.kind, i.role, i.data_w || "", i.addr_w || ""]; }))); }
      if (b.ports && b.ports.length) { drawer.appendChild(el("h4", {text: "Other ports"})); drawer.appendChild(tbl(["Name", "Direction", "Bits", "Kind"], b.ports.map(function (p) { return [p.name + (p.async_ok ? " (own synchroniser)" : ""), p.dir, p.width, p.kind]; }))); }
      var rg = (g.address_map.ranges || []).filter(function (r) { return r.slave.split(".")[0] === id; });
      rg.forEach(function (r) {
        drawer.appendChild(el("h4", {text: "Address range " + r.slave}));
        drawer.appendChild(el("p", {text: hex(r.base) + " to " + hex(r.base + r.size - 1) + ", " + (r.fixed ? "fixed in the design" : "placed by the address editor")}));
        var regs = (r.registers || []).filter(function (x) { return x.name !== "WINDOW"; });
        if (regs.length) drawer.appendChild(tbl(["Offset", "Register", "Access", "What"], regs.map(function (x) { return ["0x" + x.offset.toString(16).toUpperCase(), x.name, x.access, x.doc]; })));
      });
      var c = b.cost;
      if (c) {
        drawer.appendChild(el("h4", {text: "Cost of the variant"}));
        var m = c.measured;
        if (m) drawer.appendChild(el("p", {text: (m.exact ? "Measured out of context at this parameter point" : "Measured out of context at the nearest characterised point") +
          " (" + m.tool + ", " + m.clock_ns + " ns target): " + m.lut + " LUT, " + m.ff + " FF, " + m.bram_tiles + " block RAM tiles, " + m.dsp + " DSP; Fmax estimate " + m.fmax_mhz + " MHz."}));
        else drawer.appendChild(el("p", {"class": "muted", text: c.note}));
        if (c.alternatives && c.alternatives.length > 1) drawer.appendChild(tbl(["Variant", "In its space here", "DSP", "Block RAM tiles", "LUT"], c.alternatives.map(function (a) { return [a.variant + (a.variant === b.variant ? " (chosen)" : ""), a.valid ? "yes" : "no", a.cost.dsp, a.cost.bram_tiles, a.cost.lut]; })));
      }
      if (b.build) {
        var bb = b.build;
        drawer.appendChild(el("h4", {text: "From the build"}));
        drawer.appendChild(kv([["Logic", bb.lut + " LUT, " + bb.ff + " FF, " + bb.bram + " block RAM tiles, " + bb.dsp + " DSP"],
          ["Worst setup slack", bb.wns_ns == null ? "no timed path ends inside it" : (bb.wns_ns >= 0 ? "+" : "") + bb.wns_ns.toFixed(3) + " ns"],
          ["Paths ending inside", bb.endpoints == null ? "" : bb.endpoints]]));
      }
      if (opt.open && !sheet() && !beside() && drawer.getBoundingClientRect().top > window.innerHeight * 0.85) drawer.scrollIntoView({block: "nearest"});
      else if (opt.open && sheet()) {
        drawer.scrollTop = 0;
        // keep the chosen block in the strip of diagram the sheet leaves visible
        var bx = Array.prototype.find.call(sec.querySelectorAll('.bdblk[data-id="' + id + '"]'),
                                           function (x) { return x.getBoundingClientRect().height > 0; });   // the drawn layout
        if (bx) {
          var r = bx.getBoundingClientRect(), free = window.innerHeight - drawer.getBoundingClientRect().height;
          if (r.top < 8 || r.bottom > free - 8) window.scrollBy(0, r.top - Math.max(8, (free - r.height) / 2));
        }
      }
    }
    function focusBlock(id) { var x = sec.querySelector('.bdblk[data-id="' + id + '"]'); if (x && x.getBoundingClientRect().width) x.focus(); }
    function visibleBlocks() { return Array.prototype.filter.call(sec.querySelectorAll(".bdblk"), function (x) { return x.getBoundingClientRect().width > 0; }); }
    var first = g.levels[""].blocks.filter(function (b) { return b.kind === "interconnect"; })[0] || g.levels[""].blocks[0];
    sec.querySelectorAll(".bdblk").forEach(function (x) {
      x.setAttribute("aria-pressed", "false");
      x.addEventListener("click", function () { show(x.dataset.id, {open: true}); });
      x.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); show(x.dataset.id, {open: true}); return; }
        var d = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[ev.key];
        if (!d) return;
        var vs = visibleBlocks(), i = vs.indexOf(x); if (i < 0) return;
        ev.preventDefault(); var n = vs[(i + d + vs.length) % vs.length]; n.focus(); show(n.dataset.id, {});
      });
    });
    sec.addEventListener("keydown", function (ev) {
      if (ev.key !== "Escape") return;
      if (sheet()) { if (drawer.classList.contains("open")) { drawer.classList.remove("open"); if (cur) focusBlock(cur); } }
      else if (first && cur !== first.id) { showLevel(""); show(first.id, {}); focusBlock(first.id); }
    });
    if (first) show(first.id, {});
  }
  document.querySelectorAll("section.bd[data-key]").forEach(mountBlockDesign);
  mountDev(); mountEval1();
})();


/* drawers: expand all / collapse all (shown only with script); a URL hash that points at a drawer, or at anything inside one, opens it
   and the drawers around it (briefs 23 and 237) */
(function () {
  var ctl = document.getElementById("areactl");
  if (ctl) {
    ctl.hidden = false;
    var all = function () { return document.querySelectorAll("details.area"); };
    document.getElementById("expand-all").addEventListener("click", function () { all().forEach(function (d) { d.open = true; }); });
    document.getElementById("collapse-all").addEventListener("click", function () { all().forEach(function (d) { d.open = false; }); });
  }
  /* brief 417: sections that left the home page keep their old addresses */
  var MOVED = { loop: "how.html#loop", evidence: "worked-example.html#evidence", hardware: "worked-example.html#hardware", today: "story.html#today", stand: "results.html#stand" };
  function moved() {
    var id = (location.hash || "").slice(1), to = MOVED[id] || (/^stand-/.test(id) ? "results.html#" + id : "");
    if (to && /(\/|\/index(\.html)?)$/.test(location.pathname) && !document.getElementById(id)) location.replace(to);
  }
  moved();
  window.addEventListener("hashchange", moved);
  function openHash() {
    var id = decodeURIComponent((location.hash || "").slice(1)), t = id && document.getElementById(id);
    if (!t) return;
    var changed = false;
    for (var n = t; n; n = n.parentElement) { if (n.tagName === "DETAILS" && !n.open && !n.closest(".navgroup")) { n.open = true; changed = true; } }
    if (changed || t.tagName === "DETAILS") t.scrollIntoView();
  }
  openHash();
  window.addEventListener("hashchange", openHash);
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a && a.getAttribute("href") === location.hash) openHash();
  });
})();

// brief 81: replay of a recorded counterexample: the slider hides the steps after the chosen one
(function () {
  document.querySelectorAll('.cexfig').forEach(function (f) {
    var r = f.querySelector('input[type=range]'), fut = f.querySelector('.cxfut'), pos = f.querySelector('.cexpos'), lab = f.querySelector('.cxstep');
    var n = +f.dataset.cycles, lx = +f.dataset.lx, cw = +f.dataset.cw, w = +f.dataset.w;
    function set() {
      var k = +r.value, x = lx + (k + 1) * cw;
      fut.setAttribute('x', x); fut.setAttribute('width', Math.max(0, w - x));
      pos.textContent = k; if (lab) lab.textContent = 'step ' + k;
    }
    r.addEventListener('input', set); set();
  });
})();

/* brief 117: the home page's evidence matrix: replay lights each kind of evidence in turn (a table is already complete without script) */
(function () {
  "use strict";
  var t = document.getElementById("evm"), b = document.getElementById("evm-replay");
  if (!t || !b) return;
  var rm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var timers = [];
  b.hidden = false;
  function end() { t.classList.remove("replaying"); t.querySelectorAll("td.ev.lit").forEach(function (c) { c.classList.remove("lit"); }); b.textContent = "Replay"; }
  b.addEventListener("click", function () {
    timers.forEach(clearTimeout); timers = [];
    if (rm) { return; }
    t.classList.add("replaying");
    t.querySelectorAll("td.ev").forEach(function (c) { c.classList.remove("lit"); });
    b.textContent = "Replaying";
    for (var k = 0; k < 5; k++) (function (k) {
      timers.push(setTimeout(function () { t.querySelectorAll('td.ev[data-order="' + k + '"]').forEach(function (c) { c.classList.add("lit"); }); }, 500 + k * 900));
    })(k);
    timers.push(setTimeout(end, 500 + 5 * 900 + 1500));
  });
})();
