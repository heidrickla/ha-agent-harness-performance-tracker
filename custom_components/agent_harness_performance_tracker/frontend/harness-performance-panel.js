// Agent Harness Performance panel. Labels are text, and all assets are served locally.
// The shared Airgap stylesheet is vendored unchanged; selectors are scoped to this shadow root.
const moduleUrl = new URL(import.meta.url);
const inputRevision = moduleUrl.searchParams.get("rev");
const revision = /^[0-9a-f]{16}$/.test(inputRevision ?? "") ? inputRevision : null;
const themeUrl = new URL("./airgap-theme/theme.css", moduleUrl);
if (revision) themeUrl.searchParams.set("rev", revision);
const themeResponse = await fetch(themeUrl);
if (!themeResponse.ok) throw new Error("The shared dashboard theme could not be loaded.");
// Element selectors only: a hyphen before the word marks a name such as --ha-font-family-body.
const AIRGAP_CSS = (await themeResponse.text()).replaceAll(":root", ":host").replace(/(?<![\w-])body\b/g, ".wrap").replace(/(?<![\w-])html\b/g, ":host");

const STYLE = `
:host{display:block;height:100%;overflow-y:auto;-webkit-overflow-scrolling:touch}
.wrap{--card:var(--panel);--muted:var(--dim);--s1:var(--violet);--s2:var(--teal);--s3:var(--ok);--s4:var(--attention);--s5:var(--pink);--s6:var(--blue);--good:var(--ok);--crit:var(--bad);
min-height:100%;max-width:none;isolation:isolate;font:var(--fs-base)/1.45 var(--sans)}
.wrap::before{position:absolute}.scan{position:absolute}
main{position:relative;z-index:1;max-width:80rem;margin:0 auto}
button{white-space:normal}
button:hover{border-color:var(--s1)}button:focus-visible,[tabindex]:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid var(--s1);outline-offset:2px}
button:disabled{opacity:.55;cursor:default}
.top{display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin-bottom:16px}.top h1{margin:1px 0 0;font-size:1.25rem;line-height:1.35}
.brand{display:flex;align-items:center;gap:12px}.brand svg{flex:none}.eyebrow{display:block;color:var(--dim);font:var(--fs-sm) var(--mono);text-transform:uppercase;letter-spacing:.12em}.lede{margin:4px 0 0;color:var(--muted);font-size:.88rem}
.statusline{display:flex;align-items:center;gap:14px;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 16px;margin-bottom:16px}
.status{display:flex;gap:8px;flex-wrap:wrap;color:var(--muted);font-size:.85rem;align-items:center}
.actions{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap}
.tiles{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:12px}.tiles>.tile{grid-column:span 2}
.tile{padding:16px 18px;display:flex;flex-direction:row;gap:12px;align-items:center;min-width:0}
.tile .v{font-size:1.6rem;font-weight:700;letter-spacing:-.04em;line-height:1.15;font-variant-numeric:tabular-nums}
.tile .sub{color:var(--muted);font-size:.78rem;overflow-wrap:anywhere}
.tile .verification-breakdown{margin-top:5px}
.tile .txt{min-width:0;flex:1}.tile .ico{display:none}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}.grid>*{grid-column:auto}
.card{padding:20px 22px;min-width:0}.card.wide{grid-column:1/-1}
.card h2{margin-bottom:10px;flex-wrap:wrap}.card h2>span{flex:1}.card h2 small{margin-left:auto;letter-spacing:0;text-transform:none}
.card h2 small{color:var(--muted);font-weight:400;font-size:.8rem}
.muted{color:var(--muted)}.small{font-size:.82rem}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;flex:none;background:var(--faint)}
.chip{display:inline-flex;align-items:center;gap:5px;padding:1px 8px;border-radius:10px;background:var(--track);font-size:.78rem;max-width:100%;overflow:hidden;text-overflow:ellipsis}
.chip.preview{border:1px solid var(--warn);color:var(--text)}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px;font-size:.8rem;color:var(--muted)}.legend span{display:inline-flex;align-items:center;gap:6px}.legend b{color:var(--text);font-weight:600}
.gate-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr) minmax(0,1.4fr);gap:8px 16px;padding:10px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
.gate-row strong,.gate-row small{display:block}.gate-row small{color:var(--muted);font-size:.8rem}.gate-alert{color:var(--crit)}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;flex:none}
.hatchsw{background:repeating-linear-gradient(135deg,var(--s4) 0 2px,transparent 2px 5px);box-shadow:inset 0 0 0 1px var(--s4)}
.seg{display:inline-flex;flex-wrap:wrap;background:var(--sunken);border:1px solid var(--line);border-radius:var(--r-pill);padding:3px;gap:3px;margin-top:0}
.seg button{border:0;background:transparent;border-radius:var(--r-pill);padding:5px 11px;color:var(--dim);font-size:var(--fs-xs)}.seg button[aria-pressed=true]{background:rgba(var(--cyan-rgb),.14);color:var(--cyan);box-shadow:inset 0 0 0 1px var(--line2),0 0 12px rgba(var(--cyan-rgb),calc(.12*var(--glow)))}
.seg b{font-weight:600;margin-left:4px;color:var(--text)}
.plot{display:block;border-radius:8px;touch-action:pan-y;position:relative}.plot svg{display:block;max-width:100%}
.plot text{fill:var(--muted);font-size:11px}.plot .grid line{stroke:var(--line)}.plot .axis{stroke:var(--line)}
.plot circle[tabindex]:focus-visible,.plot g[tabindex]:focus-visible{outline:3px solid var(--s1);outline-offset:2px}
.series-line{filter:drop-shadow(0 0 3px color-mix(in srgb,currentColor calc(100%*var(--glow)),transparent))}
.cur{pointer-events:none}.cur line{stroke:var(--faint);stroke-dasharray:3 3}
.bars{display:grid;gap:7px}.brow{display:grid;grid-template-columns:minmax(6rem,11rem) 1fr 3rem;gap:10px;align-items:center;font-size:.84rem;border-radius:6px;padding:1px 4px;margin:0 -4px}
.brow:hover,.brow:focus-visible{background:var(--hover)}.brow .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.brow .t{text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
.track{height:12px;background:var(--track);border-radius:4px;overflow:hidden}.stack{display:flex;gap:2px;height:100%}.stack>i{display:block;height:100%;min-width:3px;border-radius:var(--r-pill)}
.effgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.eff{background:var(--track);border:1px solid var(--line);border-radius:10px;padding:12px 14px;min-width:0;container-type:inline-size}
.eff .k{color:var(--faint);font-size:.72rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase}
.eff .row{display:flex;flex-wrap:nowrap;gap:8px;align-items:baseline;margin-top:4px}
.eff .row :is(.n,.v,.c){min-width:0;overflow-wrap:anywhere}
.eff .row .n{flex:1}.eff .row .v{font-weight:700;font-size:1.15rem;font-variant-numeric:tabular-nums}.eff .row .c{color:var(--muted);font-size:.74rem;margin-left:auto;text-align:right}
@container (max-width:15rem){
  .eff .row{display:grid;grid-template-columns:auto minmax(0,2fr) minmax(0,1fr);gap:2px 8px;margin-top:8px}
  .eff .row .n{grid-column:2/-1}
  .eff .row .v{grid-column:2}
}
.empty{display:grid;place-items:center;text-align:center;padding:24px 12px;color:var(--muted);gap:8px;font-size:.84rem}
.empty.big{padding:36px 12px}
.tip{position:fixed;z-index:10;pointer-events:none;background:var(--card);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:6px 9px;font-size:.8rem;
box-shadow:0 6px 18px rgba(0,0,0,.35);max-width:min(22rem,calc(100vw - 36px));white-space:pre-line}.tip b{display:block}.tip span{display:flex;gap:6px;align-items:center}
.commandline{display:flex;gap:8px;margin:4px 0 12px}.commandline input{flex:1;min-width:0;font-family:var(--mono);font-size:var(--fs-sm)}
.commandline input,.commandline button{padding:9px 12px;border:1px solid var(--line);border-radius:10px;background:var(--sunken);color:var(--text)}.commandline button{flex:none}
.computers{width:100%;border-collapse:collapse;font-size:.9rem}.computers :is(th,td){text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.computers th{color:var(--muted);font-weight:400;font-size:.78rem}.computers td:last-child{text-align:right}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.err{border-color:var(--crit)}
[data-theme=default] :is(.eyebrow,.eff .k){font-family:var(--sans);letter-spacing:0;text-transform:none}
@media (max-width:1100px){.tile .ico{display:none}}
@media (max-width:900px){.tiles>.tile{grid-column:span 4}.grid{grid-template-columns:minmax(0,1fr)}.effgrid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:640px){.wrap{padding:14px}.tiles>.tile{grid-column:span 6}.tile{padding:12px}.tile .ico{display:none}.tile .v{font-size:1.5rem}.card{padding:16px}.brow{grid-template-columns:minmax(5rem,8rem) 1fr 2.4rem}.top{align-items:flex-start}.gate-row{grid-template-columns:repeat(2,minmax(0,1fr))}.gate-row>strong{grid-column:1/-1}}
@media (max-width:420px){.top h1{font-size:1.6rem}.actions{margin-left:0}.effgrid{grid-template-columns:minmax(0,1fr)}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
`;

const THEME_KEY = "agent-harness-performance-theme";
// The airgap-theme toggle's cycle, names and labels; the first mode is the first-visit default.
const THEMES = ["dark", "light", "default"];
const THEME_NAMES = { dark: "dark", light: "light", default: "Home Assistant default" };
const THEME_LABELS = { dark: "Dark theme", light: "Light theme", default: "HA default" };
const nextTheme = (mode) => THEMES[(THEMES.indexOf(mode) + 1) % THEMES.length];
const API_PATH = "agent_harness_performance_tracker/dashboard";
const COMPUTERS_PATH = "agent_harness_performance_tracker/computers";
const PAGES = [["runs", "Performance"], ["computers", "Computers"]];
const SYSTEMS = ["Linux or macOS", "Windows, in PowerShell"];
const RANGES = [["all", "All history"], ["90d", "90 days"], ["30d", "30 days"]];
const AGENT_COLORS = ["--s1", "--s2", "--s5", "--s6", "--s4", "--lime"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const LOW_RUNS = 10;
const VERIFICATION_COUNTS = [
  ["evidence_verified_runs", "Evidence verified"],
  ["human_confirmed_runs", "Human confirmed"],
  ["self_reported_runs", "Self-reported"],
];
const SVGNS = "http://www.w3.org/2000/svg";

// DOM helpers: strings become text nodes, so untrusted labels stay text.
function put(node, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    node.appendChild(k instanceof Node ? k : document.createTextNode(String(k)));
  }
  return node;
}
function setAttrs(node, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "text") node.textContent = String(v);
    else if (k === "on") for (const [ev, fn] of Object.entries(v)) node.addEventListener(ev, fn);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  return node;
}
const fill = (node, ...kids) => { node.replaceChildren(); return put(node, kids); };
const h = (tag, attrs, ...kids) => put(setAttrs(document.createElement(tag), attrs), kids);
const s = (tag, attrs, ...kids) => put(setAttrs(document.createElementNS(SVGNS, tag), attrs), kids);

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const int = (v) => (num(v) === null ? "–" : Math.round(v).toLocaleString());
function verificationLines(rows) {
  if (!rows.every((row) => VERIFICATION_COUNTS.every(([key]) => num(row[key]) !== null))) return [];
  const counts = [...VERIFICATION_COUNTS];
  for (const [key, label] of [
    ["completed_later_runs", "Completed later"],
    ["owner_accepted_runs", "Accepted by owner"],
    ["verification_failed_runs", "Could not verify"],
  ]) {
    if (rows.some((row) => num(row[key]) > 0)) counts.push([key, label]);
  }
  return counts.map(([key, label]) => `${int(sum(rows, (row) => row[key]))} ${label}`);
}
const pct = (v, d = 1) => (num(v) === null ? "–" : `${v.toFixed(d)}%`);
const pp = (v) => (num(v) === null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)} pp`);
const dec = (v) => (num(v) === null ? "–" : v >= 100 ? Math.round(v).toLocaleString() : v.toFixed(v >= 10 ? 1 : 2));
const dur = (v) => (num(v) === null ? "–" : v < 90 ? `${Math.round(v)} s` : v < 5400 ? `${(v / 60).toFixed(1)} min` : `${(v / 3600).toFixed(1)} h`);
const compact = (v) => (num(v) === null ? "–" : v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}k` : String(Math.round(v)));
const money = (v) => (num(v) === null ? "–" : `$${v.toFixed(v >= 100 ? 0 : 2)}`);
const dayLabel = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return m ? `${MONTHS[+m[2] - 1] || "?"} ${+m[3]}` : "–";
};
const dateLabel = (iso, tz) => {
  const t = Date.parse(iso);
  if (!t) return "–";
  try {
    return new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: tz || undefined });
  } catch (_e) {
    return new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }
};
const stamp = (iso, tz) => {
  const t = Date.parse(iso);
  if (!t) return "";
  try {
    return new Date(t).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: tz || undefined });
  } catch (_e) {
    return new Date(t).toLocaleString();
  }
};
// Coverage values are counts of runs that carried the field.
const covText = (agent, key) => {
  const c = num(agent.summary && agent.summary.coverage && agent.summary.coverage[key]);
  const n = num(agent.summary && agent.summary.runs);
  return c === null || n === null ? "coverage unknown" : `${int(c)} of ${int(n)} runs`;
};
const sum = (arr, f) => arr.reduce((a, x) => a + (num(f(x)) || 0), 0);
const rate = (part, whole) => (whole > 0 ? (part / whole) * 100 : null);

const GLYPH = {
  runs: "M2 12V8m4 4V4m4 8V6m4 6V9",
  pass: "M3 8.5l3 3 7-7",
  split: "M3 4h10M3 8h7M3 12h4",
  verified: "M8 2l5 2v4c0 3-2.2 5-5 6-2.8-1-5-3-5-6V4z",
  issue: "M8 3v6m0 3v.5",
  clock: "M8 4.5V8l2.4 1.6M8 1.8a6.2 6.2 0 1 0 0 12.4 6.2 6.2 0 0 0 0-12.4z",
};
const glyph = (name, color = "currentColor") =>
  s("svg", { width: 16, height: 16, viewBox: "0 0 16 16", "aria-hidden": "true", style: `color:${color};flex:none;display:block` },
    s("path", { d: GLYPH[name], style: "fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round" }));

const LOGO = () =>
  s("svg", { width: 30, height: 30, viewBox: "0 0 32 32", "aria-hidden": "true" },
    s("rect", { x: 3, y: 4, width: 26, height: 24, rx: 5, style: "fill:var(--track);stroke:var(--muted);stroke-width:1.6" }),
    s("path", { d: "M7 21l5-6 4 3 6-8", style: "fill:none;stroke:var(--s1);stroke-width:2;stroke-linecap:round;stroke-linejoin:round" }),
    s("path", { d: "M7 24h18", style: "fill:none;stroke:var(--s2);stroke-width:2;stroke-linecap:round" }));

// ---- Charts: native SVG, sized to their box, with pointer, touch and keyboard scrubbing.
let chartSeq = 0;
const colorOf = (i) => `var(${AGENT_COLORS[i % AGENT_COLORS.length]})`;
const focusWithoutTooltip = new WeakSet();

// Redraws build(width) whenever the box width changes.
function fit(host, box, build) {
  const draw = () => {
    const w = Math.max(240, Math.floor(box.clientWidth || 560));
    if (box._w === w && box.firstChild) return;
    box._w = w;
    const focused = host.shadowRoot.activeElement;
    const focusIndex = box.contains(focused) ? [...box.querySelectorAll("[tabindex]")].indexOf(focused) : -1;
    const tooltipWasHidden = host._tip.hidden;
    box.replaceChildren(build(w));
    const target = box.querySelectorAll("[tabindex]")[focusIndex];
    if (target) {
      // Restoring focus after a resize should honor a dismissed tooltip.
      if (tooltipWasHidden) focusWithoutTooltip.add(target);
      target.focus({ preventScroll: true });
      focusWithoutTooltip.delete(target);
    }
  };
  draw();
  if (typeof ResizeObserver === "function") {
    const ro = new ResizeObserver(() => requestAnimationFrame(draw));
    ro.observe(box);
    host._observers.push(ro);
  }
}

// Shared pointer/touch/keyboard behaviour for charts with one column per week.
function scrub(host, wrap, svg, o) {
  let idx = null;
  const pick = (e) => {
    const r = svg.getBoundingClientRect();
    const x = ((e.clientX - r.left) / r.width) * o.width;
    let best = 0;
    for (let i = 1; i < o.n; i++) if (Math.abs(o.x(i) - x) < Math.abs(o.x(best) - x)) best = i;
    return best;
  };
  const go = (i, speak) => {
    idx = Math.max(0, Math.min(o.n - 1, i));
    o.draw(idx);
    const t = o.tip(idx);
    const r = svg.getBoundingClientRect();
    host.showTip(t, { x: r.left + (o.x(idx) / o.width) * r.width, y: r.top + 8 });
    if (speak) host.say(`${t.title}. ${t.rows.map((x) => x.text).join(". ")}`);
  };
  const off = () => { idx = null; o.clear(); host.hideTip(); };
  wrap.addEventListener("pointermove", (e) => { if (e.pointerType !== "touch") go(pick(e)); });
  wrap.addEventListener("pointerdown", (e) => go(pick(e)));
  wrap.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") off(); });
  wrap.addEventListener("focus", () => {
    if (!focusWithoutTooltip.has(wrap)) go(idx === null ? o.n - 1 : idx, true);
  });
  wrap.addEventListener("blur", off);
  wrap.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1, PageUp: 4, PageDown: -4 }[e.key];
    if (step) { e.preventDefault(); go((idx === null ? o.n - 1 : idx) + step, true); }
    else if (e.key === "Home") { e.preventDefault(); go(0, true); }
    else if (e.key === "End") { e.preventDefault(); go(o.n - 1, true); }
    else if (e.key === "Escape") off();
  });
}

function legendOf(items) {
  return h("div", { class: "legend" },
    items.map((it) => h("span", {}, h("i", { class: `sw${it.cls ? " " + it.cls : ""}`, style: it.color ? `background:${it.color}` : null }), it.name, it.count !== undefined ? h("b", {}, it.count) : null)));
}

const niceMax = (v) => {
  if (!(v > 0)) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const f = v / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
};

function axes(svg, w, H, m, yMax, fmt, weeks, xAt) {
  const g = s("g", { class: "grid" });
  for (let k = 0; k <= 4; k++) {
    const y = m.t + ((H - m.t - m.b) * (4 - k)) / 4;
    g.appendChild(s("line", { x1: m.l, x2: w - m.r, y1: y, y2: y }));
    g.appendChild(s("text", { x: m.l - 6, y: y + 4, "text-anchor": "end" }, fmt((yMax * k) / 4)));
  }
  svg.appendChild(g);
  const every = Math.max(1, Math.ceil(weeks.length / Math.max(2, Math.floor((w - m.l - m.r) / 62))));
  weeks.forEach((wk, i) => {
    if (i % every === 0) svg.appendChild(s("text", { x: xAt(i), y: H - 6, "text-anchor": "middle" }, dayLabel(wk)));
  });
}

// Monotone cubic curves pass through each value without adding peaks or crossing gaps.
function smoothPath(points) {
  if (!points.length) return "";
  let path = `M${points[0][0]} ${points[0][1]}`;
  if (points.length < 2) return path;
  const slopes = points.slice(1).map((p, i) => (p[1] - points[i][1]) / (p[0] - points[i][0]));
  const tangents = [slopes[0], ...slopes.slice(1).map((s, i) => slopes[i] * s <= 0 ? 0 : 2 * slopes[i] * s / (slopes[i] + s)), slopes[slopes.length - 1]];
  slopes.forEach((s, i) => {
    if (!s) { tangents[i] = 0; tangents[i + 1] = 0; return; }
    const a = tangents[i] / s, b = tangents[i + 1] / s, length = Math.hypot(a, b);
    if (length > 3) { tangents[i] = 3 * a * s / length; tangents[i + 1] = 3 * b * s / length; }
  });
  points.slice(1).forEach((p, i) => {
    const previous = points[i], third = (p[0] - previous[0]) / 3;
    path += ` C${previous[0] + third} ${previous[1] + tangents[i] * third},${p[0] - third} ${p[1] - tangents[i + 1] * third},${p[0]} ${p[1]}`;
  });
  return path;
}

// Line chart over weeks; series = [{name,color,values,runs?}]
function lineChart(host, o) {
  const box = h("div");
  fit(host, box, (w) => {
    const H = o.h || (w < 480 ? 190 : 230), m = { l: o.yWidth || 44, r: 22, t: 12, b: 26 };
    const n = o.weeks.length, yMax = o.yMax;
    const xAt = (i) => (n === 1 ? (m.l + w - m.r) / 2 : m.l + ((w - m.l - m.r) * i) / (n - 1));
    const yAt = (v) => m.t + (H - m.t - m.b) * (1 - Math.min(v, yMax) / yMax);
    const svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.title });
    svg.appendChild(s("title", {}, o.title));
    axes(svg, w, H, m, yMax, o.yFmt, o.weeks, xAt);
    for (const se of o.series) {
      let d = "", points = [];
      const finish = () => { d += smoothPath(points); points = []; };
      se.values.forEach((v, i) => {
        if (num(v) === null) { finish(); return; }
        points.push([xAt(i), yAt(v)]);
      });
      finish();
      if (d) svg.appendChild(s("path", { class: "series-line", d, style: `color:${se.color};fill:none;stroke:${se.color};stroke-width:${o.thick ? 3 : 2.3};stroke-linejoin:round;stroke-linecap:round` }));
      se.values.forEach((v, i) => {
        if (num(v) === null) return;
        const low = se.runs && se.runs[i] < LOW_RUNS;
        svg.appendChild(s("circle", { cx: xAt(i), cy: yAt(v), r: o.thick ? 3 : 3.4, style: `fill:${low ? "var(--card)" : se.color};stroke:${se.color};stroke-width:1.6`, "pointer-events": "none" }));
      });
    }
    const cur = s("g", { class: "cur", visibility: "hidden" }, s("line", { y1: m.t, y2: H - m.b }));
    const marks = o.series.map((se) => { const c = s("circle", { r: 6, style: `fill:none;stroke:${se.color};stroke-width:2.2` }); cur.appendChild(c); return c; });
    svg.appendChild(cur);
    const wrap = h("div", { class: "plot", tabindex: 0, role: "group", "aria-roledescription": "chart", "aria-label": `${o.title}. Use left and right arrow keys to read each week.` }, svg);
    scrub(host, wrap, svg, {
      n, width: w, x: xAt,
      draw: (i) => {
        cur.setAttribute("visibility", "visible");
        cur.firstChild.setAttribute("x1", xAt(i)); cur.firstChild.setAttribute("x2", xAt(i));
        o.series.forEach((se, k) => {
          const v = se.values[i];
          marks[k].setAttribute("visibility", num(v) === null ? "hidden" : "visible");
          if (num(v) !== null) { marks[k].setAttribute("cx", xAt(i)); marks[k].setAttribute("cy", yAt(v)); }
        });
      },
      clear: () => cur.setAttribute("visibility", "hidden"),
      tip: (i) => ({ title: `Week of ${dayLabel(o.weeks[i])}`, rows: o.series.map((se) => ({ color: se.color, text: `${se.name}: ${o.tipText(se, i)}` })) }),
    });
    return wrap;
  });
  return box;
}

// Stacked outcome columns for one agent: passed, partial, failed.
function outcomeChart(host, o) {
  const box = h("div");
  fit(host, box, (w) => {
    const H = 150, m = { l: 38, r: 10, t: 10, b: 24 }, n = o.weeks.length, id = `hatch${++chartSeq}`;
    const slot = (w - m.l - m.r) / n, bw = Math.max(2, Math.min(28, slot * 0.72));
    const xAt = (i) => m.l + slot * (i + 0.5);
    const yAt = (v) => m.t + (H - m.t - m.b) * (1 - v / o.yMax);
    const svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label": o.title });
    svg.appendChild(s("title", {}, o.title));
    svg.appendChild(s("defs", {}, s("pattern", { id, width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" },
      s("rect", { width: 5, height: 5, style: "fill:var(--card)" }), s("rect", { width: 2, height: 5, style: "fill:var(--s4)" }))));
    axes(svg, w, H, m, o.yMax, (v) => String(Math.round(v)), o.weeks, xAt);
    o.rows.forEach((r, i) => {
      let y0 = H - m.b;
      for (const [v, fill] of [[r.passes, "var(--s3)"], [r.partials, `url(#${id})`], [r.fails, "var(--crit)"]]) {
        const hh = (H - m.t - m.b) * ((num(v) || 0) / o.yMax);
        if (hh <= 0) continue;
        svg.appendChild(s("rect", { x: xAt(i) - bw / 2, y: y0 - hh, width: bw, height: Math.max(1, hh), rx: 1.5, style: `fill:${fill};${fill.startsWith("url") ? "stroke:var(--s4);stroke-width:1" : ""}` }));
        y0 -= hh + 1;
      }
    });
    const cur = s("rect", { class: "cur", visibility: "hidden", y: m.t, height: H - m.t - m.b, style: "fill:var(--hover);opacity:.5" });
    svg.insertBefore(cur, svg.querySelector("rect[rx]"));
    const wrap = h("div", { class: "plot", tabindex: 0, role: "group", "aria-roledescription": "chart", "aria-label": `${o.title}. Use left and right arrow keys to read each week.` }, svg);
    scrub(host, wrap, svg, {
      n, width: w, x: xAt,
      draw: (i) => { cur.setAttribute("visibility", "visible"); cur.setAttribute("x", xAt(i) - slot / 2); cur.setAttribute("width", slot); },
      clear: () => cur.setAttribute("visibility", "hidden"),
      tip: (i) => { const r = o.rows[i]; return { title: `${o.name} · week of ${dayLabel(o.weeks[i])}`, rows: [
        { color: "var(--s3)", text: `Passed ${int(r.passes)}` }, { color: "var(--s4)", text: `Partial ${int(r.partials)}` },
        { color: "var(--crit)", text: `Failed ${int(r.fails)}` }, { text: `${int(r.runs)} runs` }] }; },
    });
    return wrap;
  });
  return box;
}

// Keep every run, combining successive whole harness versions into readable groups.
function versionGroups(versions, minimum = 100) {
  const groups = [];
  let group = null;
  for (const version of [...versions].sort((a, b) => Date.parse(a.first_seen) - Date.parse(b.first_seen))) {
    if (!group) group = { runs: 0, passes: 0, partials: 0, fails: 0, count: 0, first_seen: version.first_seen, last_seen: version.last_seen };
    for (const key of ["runs", "passes", "partials", "fails"]) group[key] += num(version[key]) || 0;
    group.count += 1;
    group.last_seen = version.last_seen;
    if (group.runs >= minimum) { groups.push(group); group = null; }
  }
  if (group && groups.length) {
    const previous = groups[groups.length - 1];
    for (const key of ["runs", "passes", "partials", "fails", "count"]) previous[key] += group[key];
    previous.last_seen = group.last_seen;
  } else if (group) groups.push(group);
  return groups.map((g) => ({ ...g, version: `${g.count} harness versions`, pass_rate: rate(g.passes, g.runs) }));
}

// Whole-version groups by default; individual versions are an optional scatter plot.
function versionChart(host, o) {
  const box = h("div", { class: "plot" });
  fit(host, box, (w) => {
    const H = 230, m = { l: 46, r: 18, t: 18, b: 30 };
    const all = o.agents.flatMap((a, k) => a.versions.map((v) => ({ a, k, v })))
      .sort((x, y) => Date.parse(x.v.first_seen) - Date.parse(y.v.first_seen));
    const maxRuns = Math.max(1, ...all.map((p) => num(p.v.runs) || 0));
    const rOf = (runs) => o.detail ? 2 + 8 * Math.sqrt((num(runs) || 0) / maxRuns) : 3.5;
    const xAt = (i) => (all.length === 1 ? (m.l + w - m.r) / 2 : m.l + 14 + ((w - m.l - m.r - 28) * i) / (all.length - 1));
    const yAt = (v) => m.t + (H - m.t - m.b) * (1 - v / 100);
    const svg = s("svg", { width: w, height: H, viewBox: `0 0 ${w} ${H}`, role: "group", "aria-label": o.title });
    svg.appendChild(s("title", {}, o.title));
    axes(svg, w, H, m, 100, (v) => `${Math.round(v)}%`, [], xAt);
    const ends = [[0, all[0]], [all.length - 1, all[all.length - 1]]];
    for (const [i, p] of ends) if (p && (i === 0 || all.length > 1))
      svg.appendChild(s("text", { x: xAt(i), y: H - 8, "text-anchor": i === 0 && all.length > 1 ? "start" : all.length > 1 ? "end" : "middle" }, o.detail ? dateLabel(p.v.first_seen, o.tz) : i === 0 ? "Oldest" : "Newest"));
    o.agents.forEach((a, k) => {
      const points = all.flatMap((p, i) => p.k === k && num(p.v.pass_rate) !== null ? [[xAt(i), yAt(p.v.pass_rate)]] : []);
      const d = smoothPath(points);
      const color = o.agents[k].color;
      if (d && !o.detail) svg.appendChild(s("path", { class: "series-line", d, style: `color:${color};fill:none;stroke:${color};stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round` }));
    });
    all.forEach((p, i) => {
      if (num(p.v.pass_rate) === null) return;
      const text = `${p.a.name}, version ${p.v.version}: ${pct(p.v.pass_rate)} passed of ${int(p.v.runs)} runs`;
      const show = (e) => {
        const r = e.currentTarget.getBoundingClientRect();
        host.showTip({ title: `${p.a.name} · ${p.v.version}`, rows: [
          { text: `${pct(p.v.pass_rate)} passed · ${int(p.v.runs)} runs` },
          { color: "var(--s3)", text: `Passed ${int(p.v.passes)}` }, { color: "var(--s4)", text: `Partial ${int(p.v.partials)}` }, { color: "var(--crit)", text: `Failed ${int(p.v.fails)}` },
          { text: `${dateLabel(p.v.first_seen, o.tz)} to ${dateLabel(p.v.last_seen, o.tz)}` }] }, { x: r.left + r.width / 2, y: r.top });
        host.say(text);
      };
      svg.appendChild(s("circle", { cx: xAt(i), cy: yAt(p.v.pass_rate), r: rOf(p.v.runs), tabindex: 0, role: "img", "aria-label": text,
        style: `fill:${o.agents[p.k].color};fill-opacity:${o.detail ? .2 : 1};stroke:${o.agents[p.k].color};stroke-width:${o.detail ? 1 : 1.6};cursor:pointer`,
        on: { pointerenter: show, focus: (e) => { if (!focusWithoutTooltip.has(e.currentTarget)) show(e); },
          click: show, pointerleave: () => host.hideTip(), blur: () => host.hideTip(),
          keydown: (e) => { if (e.key === "Escape") host.hideTip(); } } }));
    });
    return svg;
  });
  return box;
}

// Horizontal bars: rows = [{name, total, parts:[{v,color}], label}]
function barList(host, rows, maxTotal) {
  return h("div", { class: "bars" }, rows.map((r) => {
    const tip = () => ({ title: r.name, rows: r.tipRows });
    const el = h("div", { class: "brow", tabindex: 0, role: "group", "aria-label": `${r.name}: ${r.label}` },
      h("span", { class: "n", text: r.name }),
      h("div", { class: "track" }, h("div", { class: "stack", style: `width:${Math.max(2, (r.total / maxTotal) * 100)}%` },
        r.parts.filter((p) => p.v > 0).map((p) => h("i", { style: `flex:${p.v};background:${p.color}` })))),
      h("span", { class: "t", text: r.label }));
    const show = () => { const b = el.getBoundingClientRect(); host.showTip(tip(), { x: b.left + b.width / 2, y: b.top }); host.say(`${r.name}: ${r.label}`); };
    el.addEventListener("pointerenter", show); el.addEventListener("focus", show);
    el.addEventListener("pointerleave", () => host.hideTip()); el.addEventListener("blur", () => host.hideTip());
    return el;
  }));
}

// ---- Panel
class AgentHarnessPerformancePanel extends HTMLElement {
  constructor() {
    super();
    this._data = null;
    this._range = "all";
    this._showVersions = false;
    this._agent = "all";
    this._page = "runs";
    this._computers = null;
    this._error = "";
    this._loading = false;
    this._seq = 0;
    this._observers = [];
    this.previewLabel = "";
    let theme = null;
    try { theme = localStorage.getItem(THEME_KEY); } catch (_e) { /* storage blocked: default */ }
    this._theme = THEMES.includes(theme) ? theme : THEMES[0];
    this.attachShadow({ mode: "open" });
    this._skeleton();
    // HA can assign panel inputs before its lazy module defines this element.
    // Replay those own properties so they do not shadow the setters after upgrade.
    for (const property of ["hass", "narrow", "panel"]) {
      if (!Object.hasOwn(this, property)) continue;
      const value = this[property];
      delete this[property];
      this[property] = value;
    }
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    if (this._wrap) this._renderScheme();
    if (first && this.isConnected) this.load();
  }
  get hass() { return this._hass; }
  set narrow(value) {
    this._narrow = !!value;
    if (this._menu) { this._menu.narrow = this._narrow; this._menu.style.display = this._narrow ? "" : "none"; }
  }
  set panel(_value) {}

  connectedCallback() {
    if (this._hass && !this._loading) this.load();
    this._refreshTimer ??= window.setInterval(() => {
      if (this.isConnected && !document.hidden && !this._loading) this.load();
    }, 60000);
  }
  disconnectedCallback() {
    window.clearInterval(this._refreshTimer);
    this._refreshTimer = null;
    ++this._seq;
    this._loading = false;
    this._unobserve();
    this.hideTip();
  }

  _unobserve() { for (const ro of this._observers) ro.disconnect(); this._observers = []; }

  _skeleton() {
    const root = this.shadowRoot;
    root.replaceChildren(h("style", { text: AIRGAP_CSS + "\n" + STYLE }));
    this._menu = document.createElement("ha-menu-button");
    this._menu.style.display = "none";
    this._themeBtn = h("button", { type: "button", on: { click: () => this._toggleTheme() } });
    this._refreshBtn = h("button", { type: "button", "aria-label": "Refresh data", on: { click: () => this.load() } }, "Refresh");
    this._status = h("div", { class: "status", role: "status" });
    this._controls = h("div", { class: "status" });
    this._content = h("div");
    this._tip = h("div", { class: "tip", hidden: true });
    this._live = h("div", { class: "vh", "aria-live": "polite" });
    this._wrap = h("div", { class: "wrap", "data-theme": this._theme },
      h("div", { class: "scan", "aria-hidden": "true" }),
      h("main", {},
        h("header", { class: "top" }, h("span", {}, this._menu),
          h("div", { class: "brand" }, LOGO(), h("div", {}, h("span", { class: "eyebrow", text: "Agent harness" }), h("h1", { text: "Performance" }),
            h("p", { class: "lede", text: "Pass rate, outcomes and effort for each agent harness" }))),
          h("div", { class: "actions" }, this._refreshBtn, this._themeBtn)),
        h("div", { class: "statusline" }, this._controls, this._status),
        this._content),
      this._tip, this._live);
    root.appendChild(this._wrap);
    root.addEventListener("keydown", (e) => { if (e.key === "Escape") this.hideTip(); });
    root.addEventListener("pointerdown", (e) => { if (e.pointerType === "touch" && !e.target.closest(".plot,circle,.brow")) this.hideTip(); });
    this._renderTheme();
    this._renderControls();
    this._renderBody();
  }

  _renderTheme() {
    const next = nextTheme(this._theme);
    this._wrap.setAttribute("data-theme", this._theme);
    this._themeBtn.textContent = THEME_LABELS[next];
    this._themeBtn.title = `Switch to the ${THEME_NAMES[next]} theme`;
    this._themeBtn.setAttribute("aria-label", `Theme: ${THEME_NAMES[this._theme]}. Switch to the ${THEME_NAMES[next]} theme`);
    this._themeBtn.dataset.themeNext = next;
    this._renderScheme();
  }
  // The default mode paints with the HA variables the panel inherits; HA's dark flag picks the native controls' scheme.
  _renderScheme() {
    const dark = this._hass && this._hass.themes ? this._hass.themes.darkMode : undefined;
    this._wrap.style.colorScheme = this._theme === "default" && dark !== undefined ? (dark ? "dark" : "light") : "";
  }
  _toggleTheme() {
    this._theme = nextTheme(this._theme);
    try { localStorage.setItem(THEME_KEY, this._theme); } catch (_e) { /* storage blocked */ }
    this._renderTheme();
  }

  // Tooltip: rows are {color?, text}; anchor is viewport coordinates.
  showTip(t, at) {
    this._tip.replaceChildren(h("b", { text: t.title }), ...t.rows.map((r) => h("span", {}, r.color ? h("i", { class: "sw", style: `background:${r.color}` }) : null, r.text)));
    this._tip.hidden = false;
    const w = this._tip.offsetWidth, hh = this._tip.offsetHeight;
    const vw = document.documentElement.clientWidth || 800;
    let x = Math.min(Math.max(8, at.x - w / 2), vw - w - 8);
    let y = at.y - hh - 10;
    if (y < 8) y = at.y + 24;
    this._tip.style.left = `${x}px`;
    this._tip.style.top = `${y}px`;
  }
  hideTip() { if (this._tip) this._tip.hidden = true; }
  say(text) { if (this._live) this._live.textContent = text; }

  async load() {
    if (!this._hass || !this._hass.callApi) return;
    const seq = ++this._seq;
    this._loading = true;
    this._error = "";
    this._renderControls();
    try {
      if (this._page === "computers") {
        const computers = await this._hass.callApi("GET", COMPUTERS_PATH);
        if (seq !== this._seq) return;
        this._computers = computers;
      }
      const data = await this._hass.callApi("GET", `${API_PATH}?range=${encodeURIComponent(this._range)}`);
      if (seq !== this._seq) return;
      this._data = data && Array.isArray(data.agents) ? data : { agents: [] };
      if (this._agent !== "all" && !this._data.agents.some((a) => a.entry_id === this._agent)) this._agent = "all";
    } catch (err) {
      if (seq !== this._seq) return;
      this._error = err && err.message ? err.message : String(err || "Request failed");
    }
    this._loading = false;
    this._renderControls();
    this._renderBody();
  }

  _agents() {
    const all = ((this._data && this._data.agents) || []).map((a, k) => ({ ...a, color: colorOf(k) }));
    return this._agent === "all" ? all : all.filter((a) => a.entry_id === this._agent);
  }

  _renderControls() {
    const agents = (this._data && this._data.agents) || [];
    const seg = (label, items, cur, pick) =>
      h("div", { class: "seg", role: "group", "aria-label": label }, items.map(([k, text, n]) =>
        h("button", { type: "button", "aria-pressed": String(cur === k), on: { click: () => pick(k) } }, text, n === undefined ? null : h("b", {}, int(n)))));
    const page = seg("Page", PAGES, this._page, (k) => { if (k !== this._page) this._open(k); });
    if (this._page === "computers") fill(this._controls, page);
    else fill(this._controls, page,
      seg("Time range", RANGES, this._range, (k) => { if (k !== this._range) { this._range = k; this.load(); } }),
      agents.length > 1 || this._agent !== "all"
        ? seg("Agent", [["all", "All agents", sum(agents, (a) => a.summary && a.summary.runs)], ...agents.map((a) => [a.entry_id, a.name, a.summary && a.summary.runs])], this._agent,
          (k) => { this._agent = k; this._renderControls(); this._renderBody(); })
        : null);
    const d = this._data;
    fill(this._status,
      this.previewLabel ? h("span", { class: "chip preview", text: this.previewLabel }) : null,
      this._error ? h("span", { class: "chip err" }, h("i", { class: "dot", style: "background:var(--crit)" }), this._error) : null,
      this._loading ? h("span", { class: "chip" }, h("i", { class: "dot", style: "background:var(--warn)" }), "loading") : null,
      d && d.generated_at ? h("span", { class: "chip", text: `Updated ${stamp(d.generated_at, d.timezone)}${d.timezone ? " · " + d.timezone : ""}` }) : null,
      d && this._page === "runs" ? h("span", { class: "chip", text: "Retained history only" }) : null);
    this._refreshBtn.disabled = this._loading;
  }

  _empty(text, big) { return h("div", { class: `empty${big ? " big" : ""}` }, glyph("clock", "var(--faint)"), h("div", { text })); }

  _card(title, small, ...kids) {
    return h("section", { class: "card" }, h("h2", {}, h("i", { "aria-hidden": "true" }), h("span", { text: title }), small ? h("small", { text: small }) : null), ...kids);
  }

  _open(page) {
    this._page = page;
    this._renderControls();
    this._renderBody();
    this.load();
  }

  async _change(action, fields) {
    try {
      this._computers = await this._hass.callApi("POST", COMPUTERS_PATH, { action, ...fields });
      this._error = "";
    } catch (err) {
      this._error = err?.body?.message || err?.message || "Request failed";
    }
    this._renderControls();
    this._renderBody();
  }

  // The command in a field, so it can be selected by hand where copying is not allowed.
  _command(label, text) {
    const field = h("input", { type: "text", readonly: true, value: text, "aria-label": label, on: { focus: () => field.select() } });
    const button = h("button", { type: "button", on: { click: () => {
      field.select();
      // navigator.clipboard is absent on a page served over plain http.
      button.textContent = document.execCommand("copy") ? "Copied" : "Press Ctrl+C";
    } } }, "Copy");
    return h("div", {}, h("div", { class: "small muted", text: label }), h("div", { class: "commandline" }, field, button));
  }

  _renderComputers() {
    const c = this._content, d = this._computers;
    if (!d) { c.replaceChildren(this._empty(this._error ? "The computers could not be loaded" : "Loading the computers", true)); return; }
    const old = this._address;
    // A refresh must not take away what is being typed.
    const typing = old && this.shadowRoot.activeElement === old;
    const address = h("input", { type: "text", value: typing ? old.value : d.address, "aria-label": "Home Assistant's address on your network", placeholder: "http://ha.example.com:8123" });
    const make = () => this._change("new", { address: address.value });
    address.addEventListener("keydown", (e) => { if (e.key === "Enter") make(); });
    this._address = address;
    const zone = this._data && this._data.timezone;
    const until = d.until ? new Date(d.until * 1000).toLocaleTimeString(undefined, { timeStyle: "short" }) : "";
    const add = this._card("Connect a computer", null,
      h("p", { text: d.connect
        ? `Paste this on the computer. It shows what it will change and asks first. It works once, until ${until}.`
        : "One command sets up the reporter and its hooks for every agent program on a computer that has an agent here. Get it, then paste it on that computer." }),
      d.connect ? d.connect.map((text, i) => this._command(SYSTEMS[i], text)) : null,
      h("div", { class: "small muted", text: "Home Assistant's address on your network" }),
      h("div", { class: "commandline" }, address, h("button", { type: "button", "data-new-command": "", on: { click: make } }, d.connect ? "Get a new command" : "Get the command")));
    const list = this._card("Computers", null,
      d.computers.length
        ? h("table", { class: "computers" }, h("thead", {}, h("tr", {}, ["Computer", "Connected", "Last seen", ""].map((text) => h("th", { text })))),
          h("tbody", {}, d.computers.map((row) => h("tr", {}, h("td", { text: row.name }), h("td", { text: stamp(row.connected, zone) }), h("td", { text: stamp(row.seen, zone) || "never" }),
            h("td", {}, h("button", { type: "button", "aria-label": `Disconnect ${row.name}`, on: { click: () => this._change("disconnect", { id: row.id }) } }, "Disconnect"))))))
        : this._empty("No computer is connected with a command yet."),
      h("p", { class: "small muted", text: "Disconnect ends that computer's access at once. No recorded run is deleted. An agent set up by hand with its webhook address is not listed." }));
    const end = this._card("Disconnect on the computer", null,
      h("p", { text: "This ends the computer's access and takes out of its settings exactly what was added." }),
      d.disconnect.map((text, i) => this._command(SYSTEMS[i], text)));
    for (const card of [add, list, end]) card.classList.add("wide");
    c.replaceChildren(h("div", { class: "grid" }, add, list, end));
    if (typing) address.focus();
  }

  _renderBody() {
    this._unobserve();
    this.hideTip();
    if (this._page === "computers") { this._renderComputers(); return; }
    const c = this._content;
    if (!this._data) { c.replaceChildren(this._empty(this._error ? "Performance data unavailable" : "Loading performance data", true)); return; }
    if (!this._data.agents.length) { c.replaceChildren(this._empty("No tracker entry is loaded. Add one under Settings, Devices & services.", true)); return; }
    const agents = this._agents();
    const total = sum(agents, (a) => a.summary && a.summary.runs);
    const gates = this._gates(agents);
    if (!total) {
      c.replaceChildren(h("div", { class: "grid" }, gates, this._empty("No runs recorded in this range.", true),
        h("div", { class: "empty" }, h("button", { type: "button", on: { click: () => this._open("computers") } }, "Connect a computer"))));
      return;
    }
    const weeks = [...new Set(agents.flatMap((a) => (a.weekly || []).map((w) => w.week)))].sort();
    const at = agents.map((a) => new Map((a.weekly || []).map((w) => [w.week, w])));
    const vals = (k, f) => at[k] && weeks.map((wk) => { const r = at[k].get(wk); return r ? f(r) : null; });
    const series = (f, sampleSize) => agents.map((a, k) => ({
      name: a.name, color: a.color, values: vals(k, f),
      runs: sampleSize && vals(k, sampleSize), count: sum(a.weekly || [], (r) => r.runs) }));
    const runsLegend = (ser) => legendOf(ser.map((x) => ({ name: x.name, color: x.color, count: `${int(x.count)} runs` })));
    const lowNote = h("span", { class: "legend" }, h("span", {}, h("i", { class: "sw", style: "background:var(--card);box-shadow:inset 0 0 0 2px var(--muted)" }), `Hollow: under ${LOW_RUNS} runs`));
    const pass = series((r) => num(r.pass_rate), (r) => r.runs);
    const roll = series((r) => num(r.rolling4_pass_rate), (r) => r.rolling4_runs);
    const passTip = (se, i) => { const r = at[pass.indexOf(se)].get(weeks[i]); return r && num(r.runs) ? `${pct(r.pass_rate)} (${int(r.passes)} of ${int(r.runs)} runs)` : "no runs"; };
    const rollTip = (se, i) => {
      const r = at[roll.indexOf(se)].get(weeks[i]);
      return num(r?.rolling4_pass_rate) !== null
        ? `${pct(r.rolling4_pass_rate)} (${int(r.rolling4_passes)} of ${int(r.rolling4_runs)} runs)`
        : "no runs";
    };

    const tiles = this._tiles(agents);
    const outcome = (a) => {
      const k = agents.indexOf(a), rows = weeks.map((wk) => { const r = at[k].get(wk) || {}; return { passes: r.passes || 0, partials: r.partials || 0, fails: r.fails || 0, runs: r.runs || 0 }; });
      return { a, rows };
    };
    const outs = agents.map(outcome);
    const yMax = niceMax(Math.max(1, ...outs.flatMap((o) => o.rows.map((r) => r.runs))));
    const outcomeCard = this._card("Run verdicts each week", "run volume", ...outs.map((o) => h("div", {},
      agents.length > 1 ? h("div", { class: "small muted", text: `${o.a.name} · ${int(sum(o.rows, (r) => r.runs))} runs` }) : null,
      outcomeChart(this, { title: `${o.a.name} outcomes each week`, name: o.a.name, weeks, rows: o.rows, yMax }))),
      legendOf([{ name: "Passed", color: "var(--s3)", count: int(sum(agents, (a) => a.summary.passes)) },
        { name: "Partial verdicts", cls: "hatchsw", count: int(sum(agents, (a) => a.summary.partials)) },
        { name: "Failed", color: "var(--crit)", count: int(sum(agents, (a) => a.summary.fails)) }]));
    outcomeCard.classList.add("wide");

    const grouped = agents.map((a) => ({ ...a, versions: versionGroups(a.versions || []) }));
    const versionView = this._showVersions ? agents : grouped;
    const ver = this._card("Harness trend", this._showVersions ? "individual versions" : "grouped by runs",
      versionChart(this, { title: this._showVersions ? "Individual harness versions, bubble size is run count" : "Run-weighted harness trend in groups of at least 100 runs", agents: versionView, tz: this._data.timezone, detail: this._showVersions }),
      legendOf(agents.map((a) => ({ name: a.name, color: a.color, count: `${int(a.summary.runs)} runs` }))),
      h("p", { class: "small muted", text: this._showVersions ? "Each bubble is one version. Bubble size shows its number of runs." : "Successive versions are grouped into 100+ runs when available. Every run counts; a small final group joins the one before it." }),
      h("div", { class: "legend" }, ...(this._showVersions ? agents.map((a) => this._compareChip(a)) : grouped.map((a) => this._trendChip(a)))),
      h("div", { style: "display:flex;justify-content:center;margin-top:12px" },
        h("button", { type: "button", "data-version-toggle": "", "aria-pressed": this._showVersions, on: { click: () => {
          this._showVersions = !this._showVersions;
          this._renderBody();
          this.shadowRoot.querySelector("[data-version-toggle]").focus();
        } } }, this._showVersions ? "Show trend" : "Show versions")));
    ver.setAttribute("data-harness-trend", "");

    const verified = series((r) => num(r.verified_rate));
    const verifiedTip = (se, i) => {
      const r = at[verified.indexOf(se)].get(weeks[i]);
      if (!r || !num(r.runs)) return "no runs";
      if (num(r.verified_rate) === null) return "no verification data";
      const share = `${pct(r.verified_rate)} (${int(r.verified_runs)} of ${int(r.runs)} runs)`;
      return [share, ...verificationLines([r])].join("\n");
    };
    const verifiedCard = this._card("Verified share", "evidence or human confirmation",
      lineChart(this, { title: "Verified share of runs each week", weeks, series: verified, yMax: 100, yFmt: (v) => `${Math.round(v)}%`, tipText: verifiedTip }),
      runsLegend(verified));

    const den = series((r) => num(r.denials_per_100_calls));
    const denMax = niceMax(Math.max(0, ...den.flatMap((x) => x.values.map((v) => num(v) || 0))) * 1.1);
    const classes = new Map();
    for (const a of agents) for (const d of a.denial_classes || []) classes.set(d.name, (classes.get(d.name) || 0) + (num(d.count) || 0));
    const classRows = [...classes].sort((a, b) => b[1] - a[1]).slice(0, 8);
    const anyDen = den.some((x) => x.values.some((v) => num(v) !== null));
    const denialTip = (se, i) => {
      const r = at[den.indexOf(se)].get(weeks[i]);
      return num(r?.denials_per_100_calls) !== null
        ? `${dec(r.denials_per_100_calls)} per 100 calls (${int(r.denial_sample?.denials)} denials / ${int(r.denial_sample?.calls)} calls)`
        : "no calls with denial data";
    };
    const denCard = this._card("Denials", "measured calls only",
      anyDen ? lineChart(this, { title: "Denials per 100 tool calls each week", weeks, series: den, yMax: denMax, yFmt: (v) => dec(v), tipText: denialTip })
        : this._empty("No tool calls with denial data in this range."),
      anyDen ? legendOf(agents.map((a) => ({ name: a.name, color: a.color, count: `${covText(a, "denials")} with data` }))) : null,
      classRows.length ? h("div", { style: "margin-top:14px" }, barList(this, classRows.map(([name, n]) => ({ name, total: n, label: int(n), parts: [{ v: n, color: "var(--s2)" }], tipRows: [{ text: `${int(n)} denials` }] })), classRows[0][1])) : null);

    const models = new Map();
    for (const a of agents) for (const m of a.models || []) {
      const x = models.get(m.name) || { runs: 0, passes: 0, partials: 0, fails: 0 };
      for (const k of Object.keys(x)) x[k] += num(m[k]) || 0;
      models.set(m.name, x);
    }
    const modelRows = [...models].sort((a, b) => b[1].runs - a[1].runs);
    const shown = modelRows.slice(0, 8);
    const modelCard = this._card("Models", `${int(modelRows.length)} used`,
      shown.length ? barList(this, shown.map(([name, m]) => ({ name, total: m.runs, label: int(m.runs),
        parts: [{ v: m.passes, color: "var(--s3)" }, { v: m.partials, color: "var(--s4)" }, { v: m.fails, color: "var(--crit)" }],
        tipRows: [{ color: "var(--s3)", text: `Passed ${int(m.passes)}` }, { color: "var(--s4)", text: `Partial ${int(m.partials)}` }, { color: "var(--crit)", text: `Failed ${int(m.fails)}` }, { text: `${pct(rate(m.passes, m.runs))} passed` }] })), shown[0][1].runs) : this._empty("No model names recorded."),
      modelRows.length > shown.length ? h("div", { class: "small muted", style: "margin-top:8px", text: `+${modelRows.length - shown.length} more models` }) : null);

    const eff = this._card("Effort and cost", "reported values");
    eff.classList.add("wide");
    eff.appendChild(h("div", { class: "effgrid" }, [
      ["Median duration", "duration", "median_duration_s", dur], ["Median tool calls", "tool_calls", "median_tool_calls", (v) => dec(v)],
      ["Median tokens", "tokens", "median_tokens", compact], ["Reported cost", "cost", "cost_total", money]].map((spec) => this._effTile(agents, weeks, at, spec))));

    this._content.replaceChildren(
      tiles,
      h("div", { class: "grid" },
        gates,
        (() => { const w = this._card("Pass rate each week", "weekly", lineChart(this, { title: "Pass rate each week", weeks, series: pass, yMax: 100, yFmt: (v) => `${Math.round(v)}%`, tipText: passTip }), runsLegend(pass), lowNote); return w; })(),
        this._card("Pass rate, last 4 weeks", "rolling", lineChart(this, { title: "Pass rate over the last four calendar weeks", weeks, series: roll, yMax: 100, yFmt: (v) => `${Math.round(v)}%`, tipText: rollTip, thick: true }), runsLegend(roll), lowNote.cloneNode(true)),
        outcomeCard, ver, verifiedCard, denCard, modelCard, eff));
  }

  _gates(agents) {
    const measured = agents.filter((a) => a.gate_evidence);
    if (!measured.length) return null;
    const matched = (g) => g.matched_tasks
      ? `${pp(g.change_pp)} across ${int(g.matched_tasks)} matched ${g.matched_tasks === 1 ? "task" : "tasks"}`
      : "No matching task and model settings";
    const denial = (sample) => sample?.calls
      ? `${int(sample.denials)} / ${int(sample.calls)} calls`
      : "no measured calls";
    const card = this._card("Regression checks", "Current · all retained history", measured.map((a) => {
      const { version: v, window: w } = a.gate_evidence;
      const versionDetail = !v.baseline ? "No baseline" : matched(v);
      const windowDetail = w.ready ? matched(w) : `Waiting for ${int(2 * w.size)} runs`;
      return h("div", { class: "gate-row" }, h("strong", { text: a.name }),
        h("div", {}, h("strong", { class: v.regressed ? "gate-alert" : null, text: v.regressed ? "Version regression" : "Version check" }),
          h("small", { text: versionDetail }),
          v.regressed_tasks ? h("small", { text: `${int(v.regressed_tasks)} regressed ${v.regressed_tasks === 1 ? "task" : "tasks"}` }) : null,
          v.current ? h("small", { text: `${int(v.settled_runs)} settled runs${v.confirmed ? "" : " · below confirmation minimum"}` }) : null),
        h("div", {}, h("strong", { class: w.regressed ? "gate-alert" : null, text: w.regressed ? "Window regression" : "Recent window" }),
          h("small", { text: windowDetail }),
          w.ready ? h("small", { text: `Denials: ${denial(w.prior_denials)} → ${denial(w.recent_denials)}` }) : null));
    }));
    card.classList.add("wide");
    card.setAttribute("data-regression-checks", "");
    return card;
  }

  _trendChip(a) {
    const first = a.versions[0], last = a.versions[a.versions.length - 1];
    if (!first || a.versions.length < 2) return h("span", { class: "chip", text: `${a.name}: ${int(a.summary.runs)} runs, one group so far` });
    return h("span", { class: "chip", title: "Descriptive change between the first and latest groups; task mix may differ" },
      `${a.name}: ${pp(last.pass_rate - first.pass_rate)} (${int(first.runs)} → ${int(last.runs)} runs)`);
  }

  _compareChip(a) {
    const c = a.comparison || {};
    if (num(c.change_pp) === null) return h("span", { class: "chip", text: `${a.name}: not enough versions` });
    return h("span", { class: "chip", title: "Descriptive change between the oldest and newest version, not a causal claim" },
      `${a.name} ${c.oldest_version} → ${c.newest_version}: ${pp(c.change_pp)} (${int(c.oldest_runs)} → ${int(c.newest_runs)} runs)`);
  }

  _tile(k, v, sub, ico, detail) {
    return h("div", { class: "tile card stat" }, h("div", { class: "ico" }, glyph(ico)), h("div", { class: "txt" }, h("h2", { class: "card-title" }, h("i", { "aria-hidden": "true" }), k), h("div", { class: "v", text: v }), h("div", { class: "sub", text: sub, title: sub }), detail));
  }
  _tiles(agents) {
    const runs = sum(agents, (a) => a.summary.runs), passes = sum(agents, (a) => a.summary.passes);
    const hasPartialClosures = agents.every((a) => num(a.summary.open_partials) !== null);
    const partials = sum(agents, (a) => hasPartialClosures ? a.summary.open_partials : a.summary.partials);
    const fails = sum(agents, (a) => a.summary.fails);
    const closedPartials = sum(agents, (a) => a.summary.closed_partials);
    const ver = sum(agents, (a) => a.summary.verified_runs);
    const verification = verificationLines(agents.map((a) => a.summary));
    const open = sum(agents, (a) => a.harness_issues && a.harness_issues.open), res = sum(agents, (a) => a.harness_issues && a.harness_issues.resolved);
    const reported = agents.filter((a) => num(a.harness_issues && a.harness_issues.open) !== null).length;
    const lasts = agents.map((a) => Date.parse(a.last_seen)).filter(Boolean);
    return h("section", { class: "tiles" },
      this._tile("Runs", int(runs), `${agents.length} agent${agents.length === 1 ? "" : "s"}`, "runs"),
      this._tile("Passed", pct(rate(passes, runs)), `${int(passes)} of ${int(runs)} runs`, "pass"),
      hasPartialClosures
        ? this._tile("Open partials", int(partials), `${int(closedPartials)} closed · ${int(fails)} failed runs`, "split")
        : this._tile("Partial verdicts · failed", `${int(partials)} · ${int(fails)}`,
          `${pct(rate(partials, runs))} · ${pct(rate(fails, runs))}`, "split"),
      agents.some((a) => num(a.summary.verified_rate) !== null)
        ? this._tile("Verified", pct(rate(ver, runs)), `${int(ver)} of ${int(runs)} runs`, "verified",
          verification.length ? h("div", { class: "sub verification-breakdown" }, verification.map((line) => h("div", { text: line }))) : null)
        : this._tile("Verified", "Not recorded", "no verification data", "verified"),
      reported
        ? this._tile("Harness issues", `${int(open)} open`, `${int(res)} resolved; ${reported} of ${agents.length} agents reported`, "issue")
        : this._tile("Harness issues", "Not reported", "awaiting a harness report", "issue"),
      this._tile("Last run", lasts.length ? dateLabel(new Date(Math.max(...lasts)).toISOString(), this._data.timezone) : "–", "most recent in range", "clock"));
  }

  _effTile(agents, weeks, at, [label, cov, key, fmt]) {
    const rows = agents.map((a) => ({ a, v: num(a.summary[key]) }));
    const ser = agents.map((a, k) => ({ name: a.name, color: a.color, values: weeks.map((wk) => num(at[k].get(wk) && at[k].get(wk)[key])) }));
    const any = ser.some((x) => x.values.filter((v) => v !== null).length >= 2);
    const max = niceMax(Math.max(0, ...ser.flatMap((x) => x.values.map((v) => num(v) || 0))) * 1.1);
    const tile = h("div", { class: "eff" }, h("div", { class: "k", text: label }),
      rows.map((r) => h("div", { class: "row" }, h("i", { class: "dot", style: `background:${r.a.color}` }),
        h("span", { class: "n small muted", text: r.a.name }), h("span", { class: "v", text: r.v === null ? "Not recorded" : fmt(r.v) }), h("span", { class: "c", text: covText(r.a, cov) }))));
    if (any) tile.appendChild(lineChart(this, { h: 130, yWidth: 68, title: `${label} each week`, weeks, series: ser, yMax: max, yFmt: (v) => fmt(v), tipText: (se, i) => (num(se.values[i]) === null ? "not recorded" : fmt(se.values[i])) }));
    return tile;
  }
}

const panelName = revision ? `agent-harness-performance-panel-${revision}` : "agent-harness-performance-panel";
if (!customElements.get(panelName)) {
  customElements.define(panelName, AgentHarnessPerformancePanel);
}
