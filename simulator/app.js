/* NOTAM SoS Simulator — UI. Every number comes from SimEngine (engine.js) run on the
 * BTS legs in data/, or from the observed / reference files, and carries its data-class tag. */
(function () {
"use strict";
const { useState, useEffect, useMemo, useRef, useCallback } = React;
const html = htm.bind(React.createElement);
const E = window.SimEngine, DMV = E.DMV, OFF = 300;           // ET = UTC - 5 h (minutes)
const T0 = 240, T1 = 1680;                                      // 04:00 -> 04:00 next day (ET minutes)
const fmt = (m) => { if (m == null || !isFinite(m)) return "—"; m = Math.round(m); const d = Math.floor(m / 1440); m = ((m % 1440) + 1440) % 1440; return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0") + (d > 0 ? " +1" : ""); };
const nf = (x, d = 0) => (x == null || !isFinite(x)) ? "—" : Number(x).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
const hrs = (x) => (x == null || !isFinite(x)) ? "censored" : nf(x, 2) + " h";
const Tag = ({ k }) => { const m = { obs: ["t-obs", "observed Jan 11"], sim: ["t-sim", "simulation"], base: ["t-base", "Jan 18 schedule"], ref: ["t-ref", "PD-3 reference"], asm: ["t-asm", "assumption"], nyc: ["t-nyc", "NYC proxy"], der: ["t-base", "derived from BTS"] }[k]; return html`<span className=${"tag " + m[0]}>${m[1]}</span>`; };
const COL = { normal: "var(--blue)", delayed: "var(--orange)", severe: "var(--red)", rec: "var(--green)", shared: "var(--purple)" };
const delayCol = (x) => x > 60 ? COL.severe : x > 15 ? COL.delayed : COL.normal;

/* ---------------- data loading ---------------- */
async function loadAll() {
  const f = (n) => fetch("data/" + n).then((r) => { if (!r.ok) throw new Error(n); return r.json(); });
  const [base, obs, prm, observed, ref, geo] = await Promise.all([f("legs_base_2023-01-18.json"), f("legs_obs_2023-01-11.json"), f("params.json"), f("observed.json"), f("reference.json"), f("geo.json")]);
  return { base, obs, P: prm.params, t100: prm.t100, observed, ref, geo };
}

/* ---------------- derived results for one run ---------------- */
function trAirport(L, run, base, apt, stopEnd, gridEnd, start) {
  const idx = []; for (let i = 0; i < L.n; i++) if (L.o[i] === apt) idx.push(i);
  const grid = []; for (let t = start - 60; t <= gridEnd; t += 15) grid.push(t);
  const md = (r) => grid.map((t) => { let s = 0, c = 0; for (const i of idx) { const d = r.dep[i]; if (d > t - 60 && d <= t) { s += r.delay[i]; c++; } } return c ? s / c : NaN; });
  const a = md(run), b = md(base);
  const ok = grid.map((_, k) => { const x = a[k] - b[k]; return (isNaN(x) ? 0 : x) <= 15; });
  for (let k = 0; k < grid.length; k++) if (grid[k] >= stopEnd && ok.slice(k).every(Boolean)) return (grid[k] - stopEnd) / 60;
  return NaN;
}
function derive(D, L, res, cfg) {
  const { run, base, start, end } = res, n = L.n;
  const dl = new Float64Array(n), gen = new Int8Array(n);
  const stopped = new Set(cfg.airports);
  for (let i = 0; i < n; i++) dl[i] = run.delay[i] - base.delay[i];
  for (let i = 0; i < n; i++) {
    if (dl[i] <= 15) { gen[i] = 0; continue; }
    const qd = run.waitQ[i] - base.waitQ[i];
    const directHere = (E.isDMV(L.o[i]) && (stopped.has(L.o[i]) || qd > 0.5)) || (cfg.national && qd > 0.5);
    if (directHere && qd > 0.5) gen[i] = 1;
    else if (L.prev[i] >= 0 && gen[L.prev[i]] > 0) gen[i] = Math.min(gen[L.prev[i]] + 1, 4);
    else gen[i] = 1;
  }
  const g0 = T0 + OFF, g1 = T1 + OFF;
  const ser = E.backlogSeries(L, run, g0, g1, 15), bser = E.backlogSeries(L, base, g0, g1, 15);
  const ex = E.extraMetrics(L, run, base, D.geo);
  const stab = E.stabilisation(L, run, base, end, g1);
  const tr = {}; for (const a of DMV) tr[a] = cfg.airports.includes(a) || cfg.national ? trAirport(L, run, base, a, end, g1, start) : NaN;
  let maxB = 0, maxBA = "", maxBT = 0; for (const a of DMV) ser[a].forEach((v, k) => { if (v > maxB) { maxB = v; maxBA = a; maxBT = ser.t[k]; } });
  // affected airports over time (final denominator: all departures of that airport)
  const nAp = new Map(); for (let i = 0; i < n; i++) nAp.set(L.o[i], (nAp.get(L.o[i]) || 0) + 1);
  const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => run.dep[a] - run.dep[b]);
  const cum = new Map(), affT = [], firstCross = new Map(); let k = 0;
  for (let t = g0; t <= g1; t += 15) {
    while (k < n && run.dep[order[k]] <= t) { const i = order[k++]; if (!E.isDMV(L.o[i])) { const a = L.o[i]; cum.set(a, (cum.get(a) || 0) + Math.max(dl[i], 0)); if (!firstCross.has(a) && cum.get(a) / nAp.get(a) > 15) firstCross.set(a, t); } }
    let c = 0; for (const [a, v] of cum) if (v / nAp.get(a) > 15) c++; affT.push(c);
  }
  const genCount = [0, 0, 0, 0, 0]; for (let i = 0; i < n; i++) genCount[gen[i]]++;
  return { dl, gen, ser, bser, ex, stab, tr, maxB, maxBA, maxBT, affT, firstCross, nAp, genCount };
}

/* ---------------- small SVG chart ---------------- */
function useWidth(ref) {
  const [w, setW] = useState(600);
  useEffect(() => { if (!ref.current) return; const ro = new ResizeObserver(() => setW(ref.current ? ref.current.clientWidth : 600)); ro.observe(ref.current); return () => ro.disconnect(); }, []);
  return w;
}
function LineChart({ series, x, height = 220, marker, shade, yLabel, xFmt = fmt }) {
  const ref = useRef(null), W = useWidth(ref), H = height, pl = 46, pr = 10, pt = 10, pb = 26;
  const all = series.flatMap((s) => s.v.filter((v) => v != null && isFinite(v)));
  const ymax = Math.max(1, ...all) * 1.08, x0 = x[0], x1 = x[x.length - 1];
  const sx = (t) => pl + (t - x0) / (x1 - x0) * (W - pl - pr), sy = (v) => pt + (1 - v / ymax) * (H - pt - pb);
  const ticks = []; for (let t = Math.ceil(x0 / 240) * 240; t <= x1; t += 240) ticks.push(t);
  const yt = [0, ymax / 2, ymax].map((v) => Math.round(v / 1.08));
  return html`<div className="fig" ref=${ref} style=${{ height: H + "px" }}><svg role="img" aria-label=${yLabel}>
    ${shade && html`<rect x=${sx(shade[0])} y=${pt} width=${Math.max(0, sx(shade[1]) - sx(shade[0]))} height=${H - pt - pb} fill="var(--red)" opacity="0.12"/>`}
    ${yt.map((v) => html`<g key=${"y" + v}><line x1=${pl} x2=${W - pr} y1=${sy(v)} y2=${sy(v)} stroke="var(--line)"/><text x=${pl - 6} y=${sy(v) + 4} fontSize="11" textAnchor="end" fill="var(--muted)">${nf(v)}</text></g>`)}
    ${W > 420 && ticks.map((t) => html`<text key=${"x" + t} x=${sx(t)} y=${H - 8} fontSize="11" textAnchor="middle" fill="var(--muted)">${xFmt(t)}</text>`)}
    ${series.map((s) => html`<polyline key=${s.name} fill="none" stroke=${s.c} strokeWidth=${s.w || 2} strokeDasharray=${s.dash || ""} points=${s.v.map((v, j) => (v == null || !isFinite(v)) ? "" : sx(x[j]) + "," + sy(v)).filter(Boolean).join(" ")}/>`)}
    ${marker != null && html`<line x1=${sx(marker)} x2=${sx(marker)} y1=${pt} y2=${H - pb} stroke="var(--ink)" strokeDasharray="3 3"/>`}
    <text x=${pl} y=${pt + 10} fontSize="11" fill="var(--muted)">${yLabel}</text>
  </svg></div>
  <div className="tags" style=${{ margin: "2px 0 6px" }}>${series.map((s) => html`<span key=${"l" + s.name} className="small"><span style=${{ color: s.c }}>${s.dash ? "┅" : "━"}</span> ${s.name}</span>`)}</div>`;
}
const HBar = ({ rows, unit = "", max }) => { const m = max || Math.max(1, ...rows.map((r) => Math.abs(r.v) || 0)); return html`<div>${rows.map((r) => html`<div className="hbar" key=${r.l}><span>${r.l}</span><div className="tr"><i style=${{ width: Math.max(0, Math.min(100, (r.v || 0) / m * 100)) + "%", background: r.c || "var(--blue)" }}></i></div><b>${r.txt != null ? r.txt : nf(r.v, r.d || 0) + unit}</b></div>`)}</div>`; };

/* ---------------- map ---------------- */
const VIEWS = { dmv: [815.5, 256.2, 22, 16.5], east: [700, 150, 300, 230], us: [-10, -10, 995, 630] };
function bez(a, b, f, bend = 0.12) { const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, dx = b[0] - a[0], dy = b[1] - a[1], c = [mx - dy * bend, my + dx * bend], g = 1 - f; return [g * g * a[0] + 2 * g * f * c[0] + f * f * b[0], g * g * a[1] + 2 * g * f * c[1] + f * f * b[1], Math.atan2(2 * g * (c[1] - a[1]) + 2 * f * (b[1] - c[1]), 2 * g * (c[0] - a[0]) + 2 * f * (b[0] - c[0])) * 180 / Math.PI]; }
const PLANE = "M11 0C11 .8 10 1.3 9 1.3L3 1.6-3 9.5H-5.5L-1.5 1.7-7 1.9-9.5 5H-11L-9.6 0-11-5H-9.5L-7-1.9-1.5-1.7-5.5-9.5H-3L3-1.6 9-1.3C10-1.3 11-.8 11 0Z";
function MapView({ D, view, planes, airports, route, ring, onAirport, onPlane, legend, showCty }) {
  const box = useRef(null), W = useWidth(box);
  const [vb, setVb] = useState(VIEWS[view]); const [tip, setTip] = useState(null);
  useEffect(() => setVb(VIEWS[view]), [view]);
  const H = box.current ? box.current.clientHeight : 500, u = Math.max(vb[2] / W, vb[3] / H);
  const states = useMemo(() => D.geo.states.map((d, i) => html`<path key=${i} d=${d} fill="var(--land)" stroke="var(--line)" strokeWidth="1" vectorEffect="non-scaling-stroke"/>`), []);
  const cty = useMemo(() => D.geo.cty.map((c) => html`<path key=${c.id} d=${c.d} fill=${c.id === "11001" ? "color-mix(in srgb,var(--blue) 18%,var(--land2))" : "var(--land2)"} stroke="var(--line)" strokeWidth="1" vectorEffect="non-scaling-stroke"/>`), []);
  const zoom = (f, cx, cy) => setVb((v) => { const w = Math.min(1100, Math.max(6, v[2] * f)), k = w / v[2]; if (cx == null) { cx = v[0] + v[2] / 2; cy = v[1] + v[3] / 2; } return [cx - (cx - v[0]) * k, cy - (cy - v[1]) * k, w, v[3] * k]; });
  const svgRef = useRef(null), drag = useRef(null);
  useEffect(() => { const s = svgRef.current; if (!s) return; const h = (e) => { e.preventDefault(); const p = s.createSVGPoint(); p.x = e.clientX; p.y = e.clientY; const q = p.matrixTransform(s.getScreenCTM().inverse()); zoom(Math.exp(e.deltaY * 0.0015), q.x, q.y); }; s.addEventListener("wheel", h, { passive: false }); return () => s.removeEventListener("wheel", h); }, []);
  const onDown = (e) => { if (e.pointerType !== "mouse" || e.target.dataset.hit) return; drag.current = { x: e.clientX, y: e.clientY, v: vb }; };
  const onMove = (e) => { if (drag.current) { const d = drag.current, uu = Math.max(d.v[2] / W, d.v[3] / H); setVb([d.v[0] - (e.clientX - d.x) * uu, d.v[1] - (e.clientY - d.y) * uu, d.v[2], d.v[3]]); } };
  const showTip = (e, t) => { const r = box.current.getBoundingClientRect(); setTip({ x: Math.min(e.clientX - r.left + 12, r.width - 270), y: e.clientY - r.top + 12, t }); };
  const detail = vb[2] < 80, zoomed = vb[2] < 500;
  return html`<div className="map" ref=${box}>
    <svg ref=${svgRef} viewBox=${vb.join(" ")} onPointerDown=${onDown} onPointerMove=${onMove} onPointerUp=${() => (drag.current = null)} onPointerLeave=${() => { drag.current = null; setTip(null); }} role="img" aria-label="Map of airports and flights">
      <g>${states}</g>${(showCty || detail) && html`<g opacity=${detail ? 1 : 0.5}>${cty}</g>`}
      ${ring && html`<circle cx=${ring.x} cy=${ring.y} r=${ring.r} fill="var(--purple)" fillOpacity="0.06" stroke="var(--purple)" strokeDasharray="6 6" strokeWidth="1.5" vectorEffect="non-scaling-stroke"/>`}
      ${route && html`<polyline points=${route.map((p) => p.join(",")).join(" ")} fill="none" stroke="var(--purple)" strokeWidth="3" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>`}
      ${airports.map((a) => html`<g key=${a.code}>
        ${a.ring > 0 && html`<circle cx=${a.x} cy=${a.y} r=${a.ring * u} fill="none" stroke="var(--muted)" strokeDasharray="3 3" strokeWidth="1.2" vectorEffect="non-scaling-stroke"/>`}
        <circle cx=${a.x} cy=${a.y} r=${Math.max(a.r, 2) * u} fill=${a.c} fillOpacity=${a.op != null ? a.op : 0.55} stroke=${a.c} strokeWidth="1.2" vectorEffect="non-scaling-stroke" data-hit="1" style=${{ cursor: onAirport ? "pointer" : "default" }}
          onClick=${() => onAirport && onAirport(a.code)} onPointerMove=${(e) => a.tip && showTip(e, a.tip)} onPointerLeave=${() => setTip(null)}/>
        ${(a.label || (zoomed && a.minor)) && html`<text x=${a.x + (Math.max(a.r, 2) + 4) * u} y=${a.y - 4 * u} fontSize=${(a.label ? 14 : 11) * u} fill=${a.label ? "var(--ink)" : "var(--muted)"} stroke="var(--bg)" strokeWidth=${3 * u} paintOrder="stroke">${a.code}${a.sub ? " · " + a.sub : ""}</text>`}
      </g>`)}
      ${planes.map((p) => html`<g key=${p.i}>
        ${p.trail && html`<polyline points=${p.trail} fill="none" stroke=${p.c} strokeOpacity="0.45" strokeWidth="1.6" vectorEffect="non-scaling-stroke"/>`}
        <path d=${PLANE} fill=${p.c} stroke="var(--bg)" strokeWidth=${0.8} transform=${`translate(${p.x},${p.y}) rotate(${p.a}) scale(${(detail ? 0.75 : 0.42) * u})`} data-hit="1" style=${{ cursor: "pointer" }}
          onClick=${() => onPlane && onPlane(p.i)} onPointerMove=${(e) => showTip(e, p.tip)} onPointerLeave=${() => setTip(null)}/></g>`)}
    </svg>
    <div className="mapctl"><button aria-label="Zoom in" onClick=${() => zoom(1 / 1.6)}>+</button><button aria-label="Zoom out" onClick=${() => zoom(1.6)}>−</button><button aria-label="Reset view" onClick=${() => setVb(VIEWS[view])}>⟲</button></div>
    ${legend && html`<div className="maplegend">${legend}</div>`}
    ${tip && html`<div className="tip" style=${{ display: "block", left: tip.x + "px", top: tip.y + "px" }} dangerouslySetInnerHTML=${{ __html: tip.t }}></div>`}
  </div>`;
}
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function planesAt(D, L, depA, arrA, colorOf, tipOf, tU, filter) {
  const out = [];
  for (let i = 0; i < L.n; i++) {
    const d0 = depA(i), a1 = arrA(i); if (!(tU >= d0 && tU <= a1)) continue;
    if (filter && !filter(i)) continue;
    const A = D.geo.air[L.o[i]], B = D.geo.air[L.d[i]]; if (!A || !B) continue;
    const f = (tU - d0) / Math.max(1, a1 - d0), p = bez([A.x, A.y], [B.x, B.y], f);
    const tr = []; for (let j = 0; j <= 5; j++) { const q = bez([A.x, A.y], [B.x, B.y], Math.max(0, f - 0.08 + j * 0.016)); tr.push(q[0] + "," + q[1]); }
    out.push({ i, x: p[0], y: p[1], a: p[2], c: colorOf(i), tip: tipOf(i), trail: tr.join(" ") });
  }
  return out;
}

/* ---------------- control panel ---------------- */
function Controls({ cfg, setCfg, preset, run, busy }) {
  const set = (k, v) => setCfg({ ...cfg, [k]: v });
  const tog = (a) => { const s = new Set(cfg.airports); s.has(a) ? s.delete(a) : s.add(a); set("airports", DMV.filter((x) => s.has(x))); };
  const starts = []; for (let m = 300; m <= 720; m += 15) starts.push(m);
  return html`<div>
    <h2>Scenario</h2>
    <div className="btns" style=${{ marginBottom: "8px" }}>
      <button onClick=${() => preset("S1")}>S1 shared</button><button onClick=${() => preset("S2")}>S2 DCA only</button>
      <button onClick=${() => preset("S3")}>S3 national</button><button onClick=${() => preset("S4")}>S4 slack + metering</button>
      <button onClick=${() => preset("VAL")} title="National pause over the observed 06:00–09:00 departure gap">Validation</button><button onClick=${() => preset("NORMAL")}>Normal day</button>
    </div>
    <fieldset><legend>Disruption</legend>
      <div className="btns" role="group" aria-label="Stopped airports">${DMV.map((a) => html`<button key=${a} aria-pressed=${cfg.airports.includes(a)} onClick=${() => tog(a)}>${a}</button>`)}</div>
      <label className="row">Shared regional stop<input type="checkbox" checked=${cfg.airports.length === 3} onChange=${(e) => set("airports", e.target.checked ? DMV.slice() : ["DCA"])}/></label>
      <label className="row">Stop length<select value=${cfg.duration} onChange=${(e) => set("duration", +e.target.value)}>${[60, 105, 180, 240].map((d) => html`<option key=${d} value=${d}>${d} min</option>`)}</select></label>
      <label className="row">Start (ET)<select value=${cfg.startET} onChange=${(e) => set("startET", +e.target.value)}>${starts.map((m) => html`<option key=${m} value=${m}>${fmt(m)}</option>`)}</select></label>
      <label className="row">National pause<input type="checkbox" checked=${cfg.national} onChange=${(e) => set("national", e.target.checked)}/></label>
    </fieldset>
    <fieldset><legend>Aircraft</legend>
      <label className="row">Minimum turn time<select value=${cfg.mtt} onChange=${(e) => set("mtt", +e.target.value)}>${[20, 30, 45].map((d) => html`<option key=${d} value=${d}>${d} min</option>`)}</select></label>
      <label className="row">Rotation propagation<input type="checkbox" checked=${cfg.propagation} onChange=${(e) => set("propagation", e.target.checked)}/></label>
      <label className="row">Schedule slack<select value=${cfg.slack} onChange=${(e) => set("slack", +e.target.value)}><option value="0">0 min</option><option value="15">+15 min</option></select></label>
    </fieldset>
    <fieldset><legend>Recovery strategy</legend>
      <label className="row">Restart metering<input type="checkbox" checked=${cfg.metering} onChange=${(e) => set("metering", e.target.checked)}/></label>
      ${DMV.map((a) => html`<label className="row" key=${a}>${a} capacity +25%<input type="checkbox" checked=${!!cfg.capUp[a]} onChange=${(e) => set("capUp", { ...cfg.capUp, [a]: e.target.checked })}/></label>`)}
      <label className="row">PCT capacity<select value=${cfg.pctMode} onChange=${(e) => set("pctMode", e.target.value)}><option value="base">baseline 92/h</option><option value="up">+25% (115/h)</option><option value="custom">custom</option></select></label>
      ${cfg.pctMode === "custom" && html`<label className="row">PCT ${cfg.pctCustom}/h<input type="range" min="50" max="120" step="1" value=${cfg.pctCustom} onChange=${(e) => set("pctCustom", +e.target.value)}/></label>`}
    </fieldset>
    <div className="btns"><button className="pri" onClick=${run}>${busy ? "Running…" : "Run simulation"}</button></div>
    <p className="small">Every control feeds the engine; results recompute on Run (and on presets). Baseline for each run = the same levers with no stop.</p>
  </div>`;
}
const cfgToScenario = (P, cfg) => ({ airports: cfg.airports, duration: cfg.duration, startET: cfg.startET, national: cfg.national, slack: cfg.slack, metering: cfg.metering, propagation: cfg.propagation, capUp: cfg.capUp, cpct: cfg.pctMode === "custom" ? cfg.pctCustom : P.C_PCT * (cfg.pctMode === "up" ? 1.25 : 1) });
const cfgLabel = (cfg) => { if (!cfg.airports.length) return "Normal day"; const s = [`${cfg.national ? "National pause" : cfg.airports.length === 3 ? "S1 shared" : "S2 " + cfg.airports.join("+")} ${cfg.duration} min @${fmt(cfg.startET)}`]; if (cfg.mtt !== 30) s.push("MTT " + cfg.mtt); if (!cfg.propagation) s.push("no rotations"); if (cfg.slack) s.push("slack +15"); if (cfg.metering) s.push("metering"); for (const a of DMV) if (cfg.capUp[a]) s.push(a + " +25%"); if (cfg.pctMode !== "base") s.push("PCT " + (cfg.pctMode === "up" ? "+25%" : cfg.pctCustom + "/h")); return s.join(" · "); };

/* ---------------- tabs ---------------- */
function Overview({ D, L, Lobs, res, dv, cfg, T, mode, setMode, sel, setSel }) {
  const tU = T + OFF, i15 = Math.max(0, Math.min(96, Math.floor((T - T0) / 15)));
  const obs = mode === "obs";
  const st = (a) => {
    if (obs) { const b = D.observed.backlog15[a]; return { B: b.ev[i15], Bb: b.bs[i15] }; }
    const k = Math.max(0, Math.min(dv.ser.t.length - 1, Math.floor((tU - dv.ser.t[0]) / 15)));
    return { B: dv.ser[a][k], Bb: dv.bser[a][k], served: dv.ser["served" + a][k], sched: dv.ser["sched" + a][k] };
  };
  const airportStats = (a) => {
    const s = st(a); if (obs) return s;
    let delayed = 0, held = 0;
    for (let i = 0; i < L.n; i++) if (L.o[i] === a) { if (res.run.dep[i] <= tU && dv.dl[i] > 15) delayed++; if (res.run.ready[i] <= tU && tU < res.run.dep[i]) held++; }
    const mu = res.mu[a], rho = s.served / mu, inStop = cfg.airports.includes(a) && tU >= res.start && tU < res.end;
    const rec = isFinite(dv.tr[a]) ? res.end + dv.tr[a] * 60 : NaN;
    const status = inStop ? "Ground stop" : (cfg.airports.includes(a) || cfg.national) && (!isFinite(rec) || tU < rec) && tU >= res.start ? "Recovering" : "Normal";
    return { ...s, delayed, held, rho, status, rec, mu };
  };
  const stats = Object.fromEntries(DMV.map((a) => [a, airportStats(a)]));
  const aps = DMV.map((a) => { const A = D.geo.air[a], s = stats[a]; const c = s.status === "Ground stop" ? COL.severe : s.status === "Recovering" ? COL.delayed : obs ? COL.delayed : COL.rec;
    return { code: a, x: A.x, y: A.y, r: Math.max(4, Math.sqrt(s.B) * 5), ring: Math.sqrt(Math.max(s.Bb, 0.3)) * 5, c: obs ? COL.delayed : c, label: true, sub: `${nf(s.B)} waiting`, tip: `<b>${a}</b> ${fmt(T)}<br>${nf(s.B)} flights waiting (normal ${nf(s.Bb)})` }; });
  const planes = obs
    ? planesAt(D, Lobs, (i) => Lobs.sched[i] + Lobs.dd[i] - 1440 * 0, (i) => Lobs.sched[i] + Lobs.dd[i] + Lobs.block[i] + Lobs.air[i], (i) => delayCol(Lobs.dd[i]), (i) => `<b>${esc(Lobs.car[i])} ${esc(Lobs.tail[i])}</b> ${esc(Lobs.o[i])} → ${esc(Lobs.d[i])}<br>observed departure delay ${nf(Lobs.dd[i])} min`, tU, (i) => E.isDMV(Lobs.o[i]) || E.isDMV(Lobs.d[i]))
    : planesAt(D, L, (i) => res.run.dep[i], (i) => res.run.arr[i], (i) => delayCol(dv.dl[i]), (i) => `<b>${esc(L.car[i])} ${esc(L.tail[i])}</b> ${esc(L.o[i])} → ${esc(L.d[i])}<br>extra delay ${nf(dv.dl[i])} min (sim)`, tU, (i) => E.isDMV(L.o[i]) || E.isDMV(L.d[i]));
  const pct = D.geo.places.pct, ring = { x: pct[0], y: pct[1], r: Math.hypot(D.geo.air.BWI.x - pct[0], D.geo.air.BWI.y - pct[1]) * 1.08 };
  const a = sel.airport || "DCA", s = stats[a];
  const x = dv.ser.t.map((t) => t - OFF);
  const ob = D.observed.backlog15[a];
  return html`<div>
    <div className="btns" style=${{ marginBottom: "8px" }} role="group" aria-label="Data shown on the map">
      <button aria-pressed=${!obs} onClick=${() => setMode("sim")}>Simulation run</button>
      <button aria-pressed=${obs} onClick=${() => setMode("obs")}>Observed Jan 11 replay</button>
      <span style=${{ alignSelf: "center" }}>${obs ? html`<${Tag} k="obs"/>` : html`<${Tag} k="sim"/> <${Tag} k="base"/>`}</span>
    </div>
    <div className="grid2">
      <div><${MapView} D=${D} view="dmv" planes=${planes} airports=${aps} ring=${ring} showCty=${true} onAirport=${(c) => setSel({ ...sel, airport: c })} onPlane=${(i) => !obs && setSel({ ...sel, leg: i })}
        legend=${html`<span>circle = flights waiting · dashed ring = normal day · purple ring = Potomac TRACON (shared) · planes: <span style=${{ color: COL.normal }}>on time</span> / <span style=${{ color: COL.delayed }}>15–60 min</span> / <span style=${{ color: COL.severe }}>${'>'}1 h</span> extra delay</span>`}/></div>
      <div className="card">
        <h2>${a} at ${fmt(T)} ${obs ? html`<${Tag} k="obs"/>` : html`<${Tag} k="sim"/>`}</h2>
        <div className="btns" style=${{ marginBottom: "6px" }}>${DMV.map((c) => html`<button key=${c} aria-pressed=${a === c} onClick=${() => setSel({ ...sel, airport: c })}>${c}</button>`)}</div>
        ${obs ? html`<table><tbody>
            <tr><td>Flights waiting (backlog B(t))</td><td className="n">${nf(s.B)}</td></tr><tr><td>Normal weekday</td><td className="n">${nf(s.Bb, 1)}</td></tr>
            <tr><td>TSA screened this hour</td><td className="n">${nf(D.observed.tsa_hourly[a].ev[Math.floor(T / 60) % 24])} <span className="small">(normal ${nf(D.observed.tsa_hourly[a].bs[Math.floor(T / 60) % 24])})</span></td></tr>
            <tr><td>Backlog cleared (backlog rule)</td><td className="n">${D.observed.recovery_backlog_rule.find((r) => r.airport === a).recovered_at.slice(11)}</td></tr></tbody></table>
            <p className="small">Observed from BTS on-time data, TSA FOIA throughput. Planes are real Jan 11 flights at their real departure times and delays; their paths are drawn as curves, not radar tracks.</p>`
        : html`<table><tbody>
            <tr><td>Status</td><td className="n" style=${{ color: s.status === "Ground stop" ? COL.severe : s.status === "Recovering" ? COL.delayed : COL.rec }}>${s.status}</td></tr>
            <tr><td>Backlog B(t) <span className="small">(sched ≤ t ${'<'} dep)</span></td><td className="n">${nf(s.B)} <span className="small">normal ${nf(s.Bb)}</span></td></tr>
            <tr><td>Departures with extra delay ${'>'} 15 min so far</td><td className="n">${nf(s.delayed)}</td></tr>
            <tr><td>Aircraft ready but held (grounded)</td><td className="n">${nf(s.held)}</td></tr>
            <tr><td>Utilisation ρ(t) = departures last 60 min ÷ μ</td><td className="n">${nf(s.rho, 2)} <span className="small">μ = ${nf(s.mu, 1)}/h</span></td></tr>
            <tr><td>Recovery (TR, airport rule)</td><td className="n">${isFinite(s.rec) ? fmt(s.rec - OFF) + " (" + nf(dv.tr[a], 2) + " h)" : cfg.airports.includes(a) || cfg.national ? "not by 04:00" : "not stopped"}</td></tr></tbody></table>`}
        <h3>Backlog timeline</h3>
        <${LineChart} x=${x} yLabel="flights waiting" marker=${T} shade=${obs ? [360, 540] : cfg.airports.length ? [res.start - OFF, res.end - OFF] : null} series=${[
          ...(!obs ? [{ name: "simulation", v: dv.ser[a], c: COL.delayed }, { name: "no-stop run (Jan 18)", v: dv.bser[a], c: "var(--muted)", dash: "4 4" }] : []),
          { name: "observed Jan 11", v: ob.ev, c: COL.rec, w: obs ? 2 : 1.4 }]}/>
      </div>
    </div>
    <details><summary>Maths for this view</summary>
      <div className="eq">${`B_a(t) = #{ departures i at a : sched_i ≤ t ${'<'} Dep_i }        (same rule as the observed series)
slot rule: airport a releases ≤ ⌊μ_a·15/60⌋ per 15-min slot (DCA 10, IAD 6, BWI 7); all three ≤ ⌊C_PCT·15/60⌋ = 23
fluid form: B(t+Δ) = max(0, B(t) + A(t) − S(t)),  S(t) = 0 during a stop
ρ_a(t) = departures in (t−60, t] ÷ μ_a`}</div>
      <p className="small">μ = highest rolling 60-min departures on 5 normal comparison days (derived from BTS). Observed backlog grid 04:00–04:00, 15-min.</p></details>
  </div>`;
}

function Queue({ D, L, res, dv, cfg, P, T }) {
  const [m0, setM0] = useState(null);
  useEffect(() => { setM0(null); const id = setTimeout(() => setM0(E.runScenario(L, P, { ...cfgToScenario(P, cfg), propagation: false })), 30); return () => clearTimeout(id); }, [res]);
  const x = dv.ser.t.map((t) => t - OFF);
  const mm = D.P.mm1.filter((r) => r.mu_scenario === "rolling60_max" && (r.lambda_window === "baseline ops-hour average" || r.lambda_window === "baseline peak hour"));
  return html`<div>
    <div className="kpis">
      <div className="kpi"><b>${hrs(res.m.TR_h_after_restart)}</b><span>TR with aircraft rotations (M1) <${Tag} k="sim"/></span></div>
      <div className="kpi"><b>${m0 ? hrs(m0.m.TR_h_after_restart) : "…"}</b><span>TR, rotations off (single queues, M0) <${Tag} k="sim"/></span></div>
      <div className="kpi"><b>15.5 h</b><span>Jan 11 TR, same rule, after 09:00 <${Tag} k="obs"/></span></div>
      <div className="kpi"><b>${nf(dv.maxB)}</b><span>max backlog (${dv.maxBA} at ${fmt(dv.maxBT - OFF)})</span></div>
    </div>
    <p>Turning rotations off makes each airport an independent queue: flights only wait for a slot. The queue then empties in a few hours. With rotations on, aircraft that leave late arrive late and come back late, so delay keeps returning to the DMV long after the queue itself has cleared. That is why a single M/M/1 server cannot explain a 14–15 hour recovery.</p>
    ${DMV.map((a) => html`<div className="card" key=${a} style=${{ marginBottom: "10px" }}><h3>${a}: demand, service and backlog (per hour, rolling 60 min) <${Tag} k="sim"/></h3>
      <${LineChart} x=${x} height=${180} marker=${T} shade=${cfg.airports.includes(a) ? [res.start - OFF, res.end - OFF] : null} yLabel="flights" series=${[
        { name: "scheduled demand λ(t)", v: dv.ser["sched" + a], c: COL.normal },
        { name: "served S(t)", v: dv.ser["served" + a], c: COL.rec },
        { name: "backlog B(t)", v: dv.ser[a], c: COL.delayed },
        { name: "capacity μ", v: dv.ser.t.map(() => res.mu[a]), c: "var(--muted)", dash: "2 4", w: 1 }]}/></div>`)}
    <div className="card"><h3>M/M/1 benchmark (Winston ch. 20) <${Tag} k="der"/></h3>
      <div className="scroll"><table><thead><tr><th>Airport</th><th>λ window</th><th className="n">λ/h</th><th className="n">μ/h</th><th className="n">ρ</th><th className="n">L</th><th className="n">Lq</th><th className="n">W (min)</th><th className="n">Wq (min)</th></tr></thead>
      <tbody>${mm.map((r, k) => html`<tr key=${k}><td>${r.airport}</td><td>${r.lambda_window}</td><td className="n">${nf(r.lambda_per_hr, 1)}</td><td className="n">${nf(r.mu_per_hr, 1)}</td><td className="n">${nf(r.rho, 3)}</td><td className="n">${nf(r.L, 2)}</td><td className="n">${nf(r.Lq, 2)}</td><td className="n">${nf(r.W_min, 1)}</td><td className="n">${nf(r.Wq_min, 1)}</td></tr>`)}</tbody></table></div>
      <div className="eq">${`ρ = λ/μ   L = ρ/(1−ρ)   Lq = ρ²/(1−ρ)   W = 1/(μ−λ)   Wq = λ/(μ(μ−λ))   Little: L = λW
DCA peak hour: λ = 38, μ = 42 → ρ = 0.905 → L = 9.5 flights; a short stop near ρ → 1 builds a large queue.`}</div></div>
  </div>`;
}

function Rotations({ D, L, res, dv, cfg, sel, setSel }) {
  const [q, setQ] = useState("");
  const top = useMemo(() => { const a = []; for (let i = 0; i < L.n; i++) if (dv.dl[i] > 15) a.push(i); a.sort((x, y) => dv.dl[y] - dv.dl[x]); const s2 = a.filter((i) => dv.gen[i] >= 2).slice(0, 12); return [...new Set([...a.slice(0, 13), ...s2])]; }, [dv]);
  const sec = top.find((i) => dv.gen[i] >= 2); let leg = sel.leg != null ? sel.leg : (sec != null ? sec : top[0]);
  if (q) { const i = L.tail.findIndex((t) => t.toUpperCase() === q.toUpperCase()); if (i >= 0) { let j = i; let best = i; while (j < L.n && L.tail[j] === L.tail[i]) { if (dv.dl[j] > dv.dl[best]) best = j; j++; } leg = best; } }
  if (leg == null) return html`<p>No flight has more than 15 minutes of extra delay in this run. Choose a disruption in the controls.</p>`;
  const tail = L.tail[leg]; const seq = []; for (let i = 0; i < L.n; i++) if (L.tail[i] === tail) seq.push(i);
  const tr = E.trace(L, res.run, leg);
  const route = []; seq.forEach((i, k) => { const A = D.geo.air[L.o[i]], B = D.geo.air[L.d[i]]; if (k === 0 && A) route.push([A.x, A.y]); if (B) route.push([B.x, B.y]); });
  const genName = ["not delayed", "direct (held by the stop / queue)", "secondary (late inbound aircraft)", "tertiary", "further cascade"];
  const aps = [...new Set(seq.flatMap((i) => [L.o[i], L.d[i]]))].filter((a) => D.geo.air[a]).map((a) => ({ code: a, x: D.geo.air[a].x, y: D.geo.air[a].y, r: 4, c: E.isDMV(a) ? COL.shared : "var(--muted)", label: true }));
  const s = tr[0], p = tr[1];
  return html`<div>
    <div className="kpis">${[1, 2, 3, 4].map((g) => html`<div className="kpi" key=${g}><b>${nf(dv.genCount[g])}</b><span>legs: ${genName[g]} <${Tag} k="sim"/></span></div>`)}</div>
    <div className="grid2">
      <div><${MapView} D=${D} view="us" planes=${[]} airports=${aps} route=${route} legend=${html`<span>Tail ${tail}: whole day's rotation (Jan 18 schedule, simulated times)</span>`}/>
        <div className="card" style=${{ marginTop: "10px" }}><h3>Tail ${tail} (${L.car[leg]}) — every leg <${Tag} k="sim"/></h3><div className="scroll"><table>
          <thead><tr><th>Leg</th><th className="n">Sched</th><th className="n">Ready</th><th className="n">Dep</th><th className="n">Arr</th><th className="n">Extra delay</th><th className="n">Inbound</th><th className="n">Queue</th><th>Cause</th></tr></thead>
          <tbody>${seq.map((i) => html`<tr key=${i} style=${{ background: i === leg ? "color-mix(in srgb,var(--blue) 14%,transparent)" : "" }} onClick=${() => setSel({ ...sel, leg: i })}>
            <td>${L.o[i]} → ${L.d[i]}</td><td className="n">${fmt(L.sched[i] - OFF)}</td><td className="n">${fmt(res.run.ready[i] - OFF)}</td><td className="n">${fmt(res.run.dep[i] - OFF)}</td><td className="n">${fmt(res.run.arr[i] - OFF)}</td>
            <td className="n" style=${{ color: delayCol(dv.dl[i]) }}>${nf(dv.dl[i])}</td><td className="n">${nf(res.run.waitIn[i])}</td><td className="n">${nf(res.run.waitQ[i])}</td><td>${genName[dv.gen[i]]}</td></tr>`)}</tbody></table></div>
          <p className="small">Times in ET. Click a row to see its calculation. Extra delay = delay in this run − delay in the no-stop run.</p></div></div>
      <div>
        <div className="card"><h3>Why ${L.o[leg]} → ${L.d[leg]} left at ${fmt(s.dep - OFF)}</h3>
          <div className="eq">${`Ready_i = max(Sched_i + own_i, Arr_prev + max(MTT_i − slack, 0))
Sched_i          = ${fmt(s.sched - OFF)}
own_i            = ${nf(s.own, 1)} min   (base-day delay not caused by the inbound)
Arr_prev         = ${s.prevArr != null ? fmt(s.prevArr - OFF) : "— (first leg of the day)"}
MTT_i            = min(${cfg.mtt}, scheduled turn) = ${nf(s.turn, 1)} min;  slack = ${cfg.slack}
Ready_i          = max(${fmt(s.sched + s.own - OFF)}, ${s.prevArr != null ? fmt(s.prevArr + Math.max(s.turn - cfg.slack, 0) - OFF) : "—"}) = ${fmt(s.ready - OFF)}
Dep_i            = first free slot ≥ Ready_i${E.isDMV(L.o[leg]) ? " at " + L.o[leg] + " and PCT, outside the stop" : " (no capacity limit outside the DMV)"} = ${fmt(s.dep - OFF)}
Delay_i          = Dep_i − Sched_i = ${nf(s.delay)} min  → inbound ${nf(s.waitIn)} + queue ${nf(s.waitQ)} (+ own ${nf(s.own)})`}</div>
          <h3>Trace back to the origin of the delay</h3>
          <ol className="small" style=${{ paddingLeft: "18px" }}>${tr.map((t, k) => html`<li key=${k}>${t.o} → ${t.d}, sched ${fmt(t.sched - OFF)}, left ${fmt(t.dep - OFF)}: ${t.waitIn > 0 ? html`waited <b>${nf(t.waitIn)} min</b> for the inbound aircraft` : t.waitQ > 0.5 ? html`waited <b>${nf(t.waitQ)} min</b> for a slot ${E.isDMV(t.o) && cfg.airports.includes(t.o) ? "(held by the stop at " + t.o + ")" : cfg.national ? "(national pause)" : ""}` : "on time (no inbound wait)"}</li>`)}</ol>
          <p className="small">No aircraft swaps or spares: each tail flies only its own chain.</p></div>
        <div className="card" style=${{ marginTop: "10px" }}><h3>Most delayed legs in this run</h3>
          <label className="row">Find a tail number<input value=${q} onChange=${(e) => setQ(e.target.value)} placeholder="e.g. ${L.tail[top[0] || 0]}" style=${{ font: "inherit", width: "9em", background: "var(--panel2)", color: "var(--ink)", border: "1px solid var(--line)", borderRadius: "6px", padding: "4px" }}/></label>
          <div className="scroll" style=${{ maxHeight: "300px", overflowY: "auto" }}><table><tbody>${top.map((i) => html`<tr key=${i} onClick=${() => { setQ(""); setSel({ ...sel, leg: i }); }} style=${{ cursor: "pointer" }}><td>${L.tail[i]}</td><td>${L.o[i]} → ${L.d[i]}</td><td className="n">${nf(dv.dl[i])} min</td><td>${genName[dv.gen[i]]}</td></tr>`)}</tbody></table></div></div>
      </div></div>
  </div>`;
}

function National({ D, L, res, dv, cfg, T }) {
  const tU = T + OFF; const [pick, setPick] = useState(null);
  const cum = new Map();
  for (let i = 0; i < L.n; i++) if (res.run.dep[i] <= tU) cum.set(L.o[i], (cum.get(L.o[i]) || 0) + Math.max(dv.dl[i], 0));
  const aps = Object.entries(D.geo.air).filter(([a]) => dv.nAp.has(a)).map(([a, A]) => { const c = cum.get(a) || 0, mean = c / dv.nAp.get(a); const dm = E.isDMV(a);
    return { code: a, x: A.x, y: A.y, r: dm ? 7 : Math.max(2.5, Math.sqrt(c) * 0.3), c: dm ? COL.shared : mean > 15 ? COL.severe : mean > 5 ? COL.delayed : "var(--muted)", op: dm ? 0.5 : 0.6, label: dm || (dv.firstCross.has(a) && dv.firstCross.get(a) <= tU && c > 600), minor: true,
      tip: `<b>${esc(a)}</b> ${esc(A.city || "")}${A.note ? " (" + A.note + ")" : ""}<br>${nf(c)} extra delay-min so far · mean ${nf(mean, 1)} per departure<br>click for the aircraft responsible` }; });
  const planes = planesAt(D, L, (i) => res.run.dep[i], (i) => res.run.arr[i], (i) => delayCol(dv.dl[i]), (i) => `<b>${esc(L.car[i])} ${esc(L.tail[i])}</b> ${esc(L.o[i])} → ${esc(L.d[i])}<br>extra delay ${nf(dv.dl[i])} min`, tU);
  let nowAff = 0; for (const [a, v] of cum) if (!E.isDMV(a) && v / dv.nAp.get(a) > 15) nowAff++;
  const rows = pick ? (() => { const r = []; for (let i = 0; i < L.n; i++) if (L.o[i] === pick && dv.dl[i] > 15) { const tr = E.trace(L, res.run, i); const root = tr[tr.length - 1]; r.push({ i, root }); } return r.sort((a, b) => dv.dl[b.i] - dv.dl[a.i]); })() : [];
  const regions = [...dv.ex.byRegion.entries()].sort((a, b) => b[1] - a[1]);
  const x = []; for (let t = T0; t <= T1; t += 15) x.push(t);
  return html`<div>
    <div className="kpis">
      <div className="kpi"><b>${nowAff} / ${res.m.other_airports_mean_excess_over_15min}</b><span>affected airports now / at end (mean extra ${'>'} 15 min) <${Tag} k="sim"/></span></div>
      <div className="kpi"><b>${nf(res.m.excess_DMV_dep_delay_min)}</b><span>excess DMV delay (min)</span></div>
      <div className="kpi"><b>${nf(res.m.excess_delay_other_airports_min)}</b><span>excess delay elsewhere (min)</span></div>
      <div className="kpi"><b>${nf(dv.ex.delayedLegs)}</b><span>legs with extra delay ${'>'} 15 min</span></div>
      <div className="kpi"><b>${nf(dv.ex.affectedAircraft)}</b><span>aircraft affected</span></div>
      <div className="kpi"><b>${nf(dv.ex.maxDelay)} min</b><span>max extra delay (${dv.ex.maxLeg >= 0 ? L.o[dv.ex.maxLeg] + "→" + L.d[dv.ex.maxLeg] : ""})</span></div>
      <div className="kpi"><b>${fmt(dv.stab - OFF)}</b><span>network stabilises (no airport gains ${'>'} 15 min per 15 min)</span></div>
    </div>
    <div className="grid2">
      <div><${MapView} D=${D} view="us" planes=${planes} airports=${aps} onAirport=${(c) => setPick(c)} legend=${html`<span>Simulation on the Jan 18 schedule, not the observed Jan 11 outcome. Airport colour: mean extra delay so far <span style=${{ color: COL.delayed }}>${'>'} 5</span> / <span style=${{ color: COL.severe }}>${'>'} 15</span> min. Scroll or +/− to zoom.</span>`}/></div>
      <div className="card"><h3>Affected airports over time <${Tag} k="sim"/></h3>
        <${LineChart} x=${x} height=${170} marker=${T} yLabel="airports > 15 min" shade=${cfg.airports.length ? [res.start - OFF, res.end - OFF] : null} series=${[{ name: "affected airports", v: dv.affT, c: COL.severe }]}/>
        <h3>Propagated delay by FAA region</h3>
        <${HBar} rows=${regions.map(([r, v]) => ({ l: r, v: Math.round(v), c: COL.delayed }))} unit=" min"/>
        ${pick && html`<h3>${pick}: aircraft that brought the delay</h3><div className="scroll" style=${{ maxHeight: "240px", overflowY: "auto" }}><table><thead><tr><th>Tail</th><th>Leg</th><th className="n">Extra</th><th>Started at</th></tr></thead><tbody>
          ${rows.length ? rows.slice(0, 30).map((r) => html`<tr key=${r.i}><td>${L.tail[r.i]}</td><td>${L.o[r.i]}→${L.d[r.i]} ${fmt(res.run.dep[r.i] - OFF)}</td><td className="n">${nf(dv.dl[r.i])}</td><td>${r.root.o}→${r.root.d} sched ${fmt(r.root.sched - OFF)}</td></tr>`) : html`<tr><td colSpan="4">No departure here has more than 15 min of extra delay.</td></tr>`}</tbody></table></div>`}
      </div></div>
    <details><summary>How national propagation is computed</summary><div className="eq">${`Only aircraft carry delay outside the DMV: Dep_i = Ready_i at non-DMV airports (no capacity limit there).
Affected airport: mean over its departures of max(0, Delay − Delay_no-stop) ${'>'} 15 min.
Network stabilisation: first time after which no airport gains ${'>'} 15 extra delay-minutes in any 15-min bin.`}</div>
    <p className="small">Includes every leg of the 679 aircraft that touch DCA, IAD or BWI on Jan 18, 2023 (3,065 legs, reporting carriers only). Other aircraft, cancellations and crews are not modelled, so totals are lower bounds.</p></details>
  </div>`;
}

/* ---------- Cost tab: live H4 cost incidence for the current run (port of src/h4_incidence.py rules) ---------- */
// Published inputs (data/external/published_parameters.csv): A4A 2022 block-minute components, DOT VTTS 2023 $, BTS fare.
const CST = { own: 9.97, other: 4.00, crew: 32.68, vtts: [50.0, 66.4, 82.2], meal: [15, 40], hotelPerDisplaced: 0.12 / 1.5 * 150, fare: 277 };
const GATE = [CST.own + CST.other, (2 * (CST.own + CST.other) + CST.crew) / 2, CST.own + CST.other + CST.crew]; // $/min, engines off
function costModel(D, L, res, cfg, P, scope, cancel) {
  const stopped = cfg.national ? DMV.slice() : cfg.airports;
  const loads = []; for (let i = 0; i < L.n; i++) if (E.isDMV(L.o[i])) { const v = D.t100[L.car[i] + "|" + L.o[i] + "|" + L.d[i]]; if (v) loads.push(v[0]); }
  loads.sort((a, b) => a - b); const med = loads.length ? loads[Math.floor(loads.length / 2)] : 80;
  const pax = (i) => { const v = D.t100[L.car[i] + "|" + L.o[i] + "|" + L.d[i]]; return v ? v[0] : med; };
  // Cancellations (assumption): the most-delayed held departures at each stopped airport, at the observed Jan 11 rate (same rule as the switching model).
  const cx = new Set(); let cxPax = 0, waitLo = 0, waitHi = 0;
  if (cancel && stopped.length) {
    for (const a of stopped) {
      const all = []; for (let i = 0; i < L.n; i++) if (L.o[i] === a) all.push(i);
      const k = E.pyRound(P.h3.cancel_rate_obs[a] * all.length);
      all.filter((i) => res.run.delay[i] > 60).sort((x, y) => res.run.delay[y] - res.run.delay[x]).slice(0, k).forEach((i) => cx.add(i));
    }
    for (const i of cx) cxPax += E.pyRound(pax(i));
    const prm = { ...P.h3 };
    const w = [false, true].map((any) => E.switching(L, res.run, stopped, res.start, prm, D.t100, any, P.h3.cancel_rate_obs).cancelled_mean_wait_h_if_staying).filter(isFinite);
    waitLo = w.length ? Math.min(...w) : 0; waitHi = w.length ? Math.max(...w) : 0;
  }
  let gateMin = 0, paxH = 0, legs = 0, paxHelse = 0, gateElse = 0;
  for (let i = 0; i < L.n; i++) {
    if (cx.has(i)) continue;
    const ex = Math.max(0, res.run.delay[i] - res.base.delay[i]); if (!ex) continue;
    const dmv = E.isDMV(L.o[i]);
    if (dmv) { gateMin += ex; paxH += ex * pax(i) / 60; legs++; }
    else { gateElse += ex; paxHelse += ex * med / 60; }
  }
  if (scope === "all") { gateMin += gateElse; paxH += paxHelse; }
  const d = cxPax, hotel = d * CST.hotelPerDisplaced, wm = (waitLo + waitHi) / 2;
  const items = [
    { party: "Airlines", item: "Aircraft held on the ground (engines off)", q: nf(gateMin) + " aircraft-min", v: GATE.map((r) => gateMin * r), tag: "sim", note: "$" + GATE.map((r) => nf(r, 2)).join(" / ") + " per min: ownership + other; high adds crew (A4A)" },
    { party: "Passengers", item: "Time lost on delayed flights", q: nf(paxH) + " pax-hours", v: CST.vtts.map((r) => paxH * r), tag: "sim", note: "T-100 route loads" + (scope === "all" ? "; outside the DMV the median DMV load " + nf(med) + " (assumption)" : "") + " × DOT VTTS $50.0 / $66.4 / $82.2 per h" },
    { party: "Passengers", item: "Cancelled passengers waiting for a seat", q: cancel ? nf(d) + " pax × " + nf(waitLo, 1) + "–" + nf(waitHi, 1) + " h" : "off", v: [d * waitLo * CST.vtts[0], d * wm * CST.vtts[1], d * waitHi * CST.vtts[2]], tag: "asm", note: "rebooking wait from the switching model (same carrier / any carrier)" },
    { party: "Passengers", item: "Meals and lodging paid out of pocket", q: cancel ? nf(d) + " displaced" : "off", v: [d * CST.meal[0] + hotel * 0.5, d * (CST.meal[0] + CST.meal[1]) / 2 + hotel, d * CST.meal[1] + hotel * 2], tag: "asm", note: "$15–40 meals; 12% stay overnight, 1.5 per room, $150 a night. Not airline-paid: the delay was not airline-controllable" },
    { party: "FAA", item: "Payments to airlines or passengers", q: "—", v: [0, 0, 0], tag: "ref", note: "no compensation mechanism exists" },
  ];
  const parties = ["Passengers", "Airlines", "FAA"];
  const tot = [0, 1, 2].map((k) => items.reduce((s, r) => s + r.v[k], 0));
  const share = (p, k) => tot[k] ? 100 * items.filter((r) => r.party === p).reduce((s, r) => s + r.v[k], 0) / tot[k] : 0;
  return { items, tot, parties, share, refund: [0, d * CST.fare / 2, d * CST.fare], gateMin, paxH, legs, cxFlights: cx.size, d, stopped, gateElse, paxHelse, med };
}
function Cost({ D, L, res, cfg, P }) {
  const [scope, setScope] = useState("dmv"); const [cancel, setCancel] = useState(false);
  const c = useMemo(() => costModel(D, L, res, cfg, P, scope, cancel), [res, scope, cancel]);
  const M = (x) => "$" + nf(x / 1e6, 2) + " M";
  const ref = D.ref.h4_shares, refTot = D.ref.h4_incidence.filter((r) => !r.party.startsWith("Transfer")).reduce((s, r) => s + r.central_usd, 0);
  if (!cfg.airports.length && !cfg.national) return html`<div className="card"><p>This is the normal-day run, so there is no excess delay and no cost. Choose a stop scenario and press Run.</p></div>`;
  const pc = (p) => { const a = c.share(p, 0), b = c.share(p, 2); return nf(Math.min(a, b), 0) + "–" + nf(Math.max(a, b), 0) + "%"; };
  return html`<div>
    <div className="kpis">
      <div className="kpi"><b>${M(c.tot[1])}</b><span>total social cost, central (${M(c.tot[0])} – ${M(c.tot[2])}) <${Tag} k="sim"/></span></div>
      <div className="kpi"><b>${nf(c.share("Passengers", 1), 1)}%</b><span>borne by passengers (${pc("Passengers")})</span></div>
      <div className="kpi"><b>${nf(c.share("Airlines", 1), 1)}%</b><span>borne by airlines (${pc("Airlines")})</span></div>
      <div className="kpi"><b>0%</b><span>borne by the FAA, which caused the outage</span></div>
      <div className="kpi"><b>${M(c.refund[1])}</b><span>refund exposure, a transfer from airlines to passengers, not counted in the total</span></div>
    </div>
    <div className="card" style=${{ marginBottom: "10px" }}>
      <div className="btns" role="group" aria-label="Cost scope">
        <button aria-pressed=${scope === "dmv"} onClick=${() => setScope("dmv")}>DMV departures only (PD-3 scope)</button>
        <button aria-pressed=${scope === "all"} onClick=${() => setScope("all")}>Add national spread (all 3,065 legs)</button></div>
      <label className="row" style=${{ marginTop: "6px" }}>Cancel the most-delayed flights at the observed Jan 11 rates (DCA 19.3%, IAD 7.6%, BWI 8.6%) <${Tag} k="asm"/><input type="checkbox" checked=${cancel} onChange=${(e) => setCancel(e.target.checked)}/></label>
      <p className="small">${cancel ? `${nf(c.cxFlights)} flights at ${c.stopped.join(", ")} cancelled, ${nf(c.d)} passengers displaced. Their delay minutes are removed from the gate-hold and passenger-time lines because those flights did not operate.` : "The engine itself has no cancellations, so with this off every delayed flight operates and nobody is displaced."}</p></div>
    <div className="grid2" style=${{ marginBottom: "10px" }}>
      <div className="card"><h3>Who pays (central)</h3>
        <${HBar} rows=${c.parties.map((p) => ({ l: p, v: c.items.filter((r) => r.party === p).reduce((s, r) => s + r.v[1], 0), txt: M(c.items.filter((r) => r.party === p).reduce((s, r) => s + r.v[1], 0)) + " · " + nf(c.share(p, 1), 1) + "%", c: p === "Passengers" ? COL.delayed : p === "Airlines" ? COL.normal : COL.rec }))}/></div>
      <div className="card"><h3>PD-3 reference, observed Jan 11 (national stop, real cancellations) <${Tag} k="ref"/></h3>
        <${HBar} rows=${ref.map((r) => ({ l: r.party.replace(" (originating organization)", ""), v: r.central_usd, txt: nf(r.central_usd, 1) + "% (" + nf(Math.min(r.low_usd, r.high_usd), 0) + "–" + nf(Math.max(r.low_usd, r.high_usd), 0) + ")", c: "var(--muted)" }))} max=${100}/>
        <p className="small">Reference total ${M(refTot)} central. It also counts observed taxi and airborne minutes, which this engine does not model.</p></div></div>
      <div className="card" style=${{ marginBottom: "10px" }}><h3>Cost items</h3><div className="scroll"><table><thead><tr><th>Party</th><th>Item</th><th>Quantity</th><th className="n">Low</th><th className="n">Central</th><th className="n">High</th><th>Data</th></tr></thead><tbody>
        ${c.items.map((r) => html`<tr key=${r.item} title=${r.note}><td>${r.party}</td><td>${r.item}</td><td>${r.q}</td>${r.v.map((x, k) => html`<td className="n" key=${k}>${M(x)}</td>`)}<td><${Tag} k=${r.tag}/></td></tr>`)}
        <tr><td colSpan="3"><b>Total</b></td>${c.tot.map((x, k) => html`<td className="n" key=${k}><b>${M(x)}</b></td>`)}<td></td></tr>
        <tr><td colSpan="3">Refund exposure (transfer, 0–100% refunded)</td>${c.refund.map((x, k) => html`<td className="n" key=${k}>${M(x)}</td>`)}<td><${Tag} k="asm"/></td></tr></tbody></table></div>
        <p className="small">Hover a row for its source. Low, central and high use the low, central and high unit cost together.</p></div>
    <details open><summary>How the cost is computed</summary><div className="eq">${`Excess_i = max(0, Delay_i(stop run) − Delay_i(no-stop run))      over operated legs in scope
Airlines:    gate cost  = Σ Excess_i × g,   g = ${GATE.map((r) => "$" + nf(r, 2)).join(" / ")} per aircraft-minute
             (A4A 2022: ownership $9.97 + other $4.00; high adds crew $32.68; engines off, so no fuel or maintenance)
Passengers:  time cost  = Σ Excess_i × pax_i / 60 × VTTS,   VTTS = $50.0 / $66.4 / $82.2 per hour (DOT 2023 $)
             cancelled  = displaced × rebooking wait (switching model) × VTTS
             meals, lodging = displaced × $15–40 + displaced × 0.12 / 1.5 × $150  (× 0.5 / 1 / 2)
FAA:         0  (no compensation mechanism; DOT airline commitments cover only controllable delays)
Share_p = cost_p / Σ cost.   Refund = displaced × $277 × (0 to 1), a transfer, kept out of the total.`}</div>
      <p className="small">This run: ${nf(c.legs)} DMV departures with excess delay. Outside the DMV the same aircraft add ${nf(c.gateElse)} aircraft-min and ${nf(c.paxHelse)} pax-hours ${scope === "all" ? "(included)" : "(not included; switch the scope to add them)"}. All delay is treated as gate hold because the engine does not split taxi and airborne time. Aircraft are not swapped and cancelled flights do not cut the delay of later legs, so cost with cancellations on is an approximation.</p></details>
  </div>`;
}

const REFSET = (cfg) => [
  ["S1 shared", { airports: DMV.slice() }], ["S2 DCA", { airports: ["DCA"] }], ["S2 IAD", { airports: ["IAD"] }], ["S2 BWI", { airports: ["BWI"] }],
  ["S3 national", { airports: DMV.slice(), national: true }], ["S4 slack +15", { airports: DMV.slice(), slack: 15 }], ["S4 metering", { airports: DMV.slice(), metering: true }],
  ["S4 slack + metering", { airports: DMV.slice(), slack: 15, metering: true }], ["S4 DCA +25%", { airports: DMV.slice(), capUp: { DCA: true } }], ["S4 PCT +25%", { airports: DMV.slice(), pctMode: "up" }],
].map(([l, o]) => [l, { ...cfg, national: false, slack: 0, metering: false, capUp: {}, pctMode: "base", propagation: true, ...o }]);
function summarise(D, L, P, cfg) { const r = E.runScenario(L, P, cfgToScenario(P, cfg)); const ex = E.extraMetrics(L, r.run, r.base, D.geo); const ser = E.backlogSeries(L, r.run, T0 + OFF, T1 + OFF, 15); let mb = 0; for (const a of DMV) mb = Math.max(mb, ...ser[a]);
  return { label: cfgLabel(cfg), excess: r.m.excess_DMV_dep_delay_min, other: r.m.excess_delay_other_airports_min, TR: r.m.TR_h_after_restart, R: r.m.resilience_loss_R_h, maxB: mb, aff: r.m.other_airports_mean_excess_over_15min, aircraft: ex.affectedAircraft, legs: ex.delayedLegs, inbound: r.m.share_after_restart_delay_from_inbound }; }
function Compare({ D, Lget, P, cfg, list, setList }) {
  const [busy, setBusy] = useState(false); const [sweep, setSweep] = useState(null); const [msg, setMsg] = useState("");
  const L = Lget(cfg.mtt);
  const runSet = () => { setBusy(true); setTimeout(() => { setList(REFSET(cfg).map(([l, c]) => ({ ...summarise(D, L, P, c), label: l + " · " + cfg.duration + " min · MTT " + cfg.mtt }))); setBusy(false); }, 20); };
  const runSweep = () => { setBusy(true); setTimeout(() => { const out = []; for (const c of [50, 60, 70, 80, 92, 105, 120]) { const s1 = E.runScenario(L, P, { ...cfgToScenario(P, { ...cfg, airports: DMV.slice(), national: false }), cpct: c }).m.excess_DMV_dep_delay_min; let s2 = 0; for (const a of DMV) s2 += E.runScenario(L, P, { ...cfgToScenario(P, { ...cfg, airports: [a], national: false }), cpct: c }).m.excess_DMV_dep_delay_min; out.push({ c, s1, s2 }); } setSweep(out); setBusy(false); }, 20); };
  const cols = [["excess", "Excess DMV delay (min)"], ["TR", "TR (h)"], ["maxB", "Max backlog"], ["aff", "Affected airports"], ["aircraft", "Affected aircraft"], ["legs", "Delayed legs"], ["other", "Delay spread elsewhere (min)"], ["R", "Resilience loss R (h)"]];
  const csv = () => [["scenario", ...cols.map((c) => c[1])].join(","), ...list.map((r) => ['"' + r.label + '"', ...cols.map((c) => r[c[0]])].join(","))].join("\n");
  const copy = async () => { try { await navigator.clipboard.writeText(csv()); setMsg("Copied as CSV."); } catch (e) { setMsg("Copy was blocked; select the table and copy it instead."); } };
  return html`<div>
    <div className="btns" style=${{ marginBottom: "10px" }}><button className="pri" onClick=${runSet}>${busy ? "Running…" : "Run S1–S4 set at " + cfg.duration + " min, MTT " + cfg.mtt}</button>
      <button onClick=${() => setList([...list, summarise(D, L, P, cfg)])}>Add current scenario</button><button onClick=${() => setList([])}>Clear</button><button onClick=${copy}>Copy results as CSV</button><span className="small" style=${{ alignSelf: "center" }}>${msg}</span></div>
    ${list.length ? html`<div className="card"><h3>Scenario comparison <${Tag} k="sim"/></h3><div className="scroll"><table><thead><tr><th>Scenario</th>${cols.map((c) => html`<th className="n" key=${c[0]}>${c[1]}</th>`)}</tr></thead><tbody>
      ${list.map((r, k) => html`<tr key=${k}><td>${r.label}</td>${cols.map((c) => html`<td className="n" key=${c[0]}>${c[0] === "TR" ? hrs(r.TR) : nf(r[c[0]], c[0] === "R" ? 2 : 0)}</td>`)}</tr>`)}</tbody></table></div>
      <h3>Recovery time TR</h3><${HBar} rows=${list.map((r) => ({ l: r.label.split(" · ")[0], v: isFinite(r.TR) ? r.TR : 15, txt: hrs(r.TR), c: r.label.startsWith("S4") ? COL.rec : r.label.startsWith("S2") ? COL.normal : COL.delayed }))}/>
      <h3>Excess DMV delay</h3><${HBar} rows=${list.map((r) => ({ l: r.label.split(" · ")[0], v: r.excess, c: COL.delayed }))} unit=" min"/>
      ${(() => { const s1 = list.find((r) => r.label.startsWith("S1 shared")), s2 = list.filter((r) => r.label.startsWith("S2")); if (!s1 || s2.length !== 3) return null; const sum = s2.reduce((a, r) => a + r.excess, 0);
        return html`<p><b>Additivity check:</b> S1 = ${nf(s1.excess)} min; S2 DCA + IAD + BWI = ${nf(sum)} min (difference ${nf(s1.excess - sum)}). At the PCT capacity in use, the shared stop costs what the three local stops cost together.</p>`; })()}
    </div>` : html`<p className="muted">Run the S1–S4 set, or add the current scenario, to compare.</p>`}
    <div className="card" style=${{ marginTop: "10px" }}><h3>When does the shared TRACON (PCT) bind?</h3>
      <p>H1 expected the shared stop to be worse than the sum of the local stops because all flights restart through one airspace. That only happens if PCT can release fewer departures than the three airports together. Run the sweep to see the threshold.</p>
      <button onClick=${runSweep}>${busy ? "Running…" : "Run PCT capacity sweep (21 runs)"}</button>
      ${sweep && html`<div className="scroll"><table style=${{ marginTop: "8px" }}><thead><tr><th className="n">C_PCT /h</th><th className="n">S1</th><th className="n">Sum of S2</th><th className="n">S1 − sum (superadditive)</th></tr></thead><tbody>${sweep.map((r) => html`<tr key=${r.c}><td className="n">${r.c}${r.c === 92 ? " (used)" : ""}</td><td className="n">${nf(r.s1)}</td><td className="n">${nf(r.s2)}</td><td className="n" style=${{ color: r.s1 - r.s2 > 500 ? COL.severe : "inherit" }}>${nf(r.s1 - r.s2)}</td></tr>`)}</tbody></table></div>
        <p className="small">92/h is the highest combined departure rate seen on normal days (a lower bound on what PCT can do); per 15-min slot it equals the three airport limits added up (10 + 6 + 7 = 23), so above about 80/h PCT is never the binding constraint.</p>`}
    </div></div>`;
}

function Passengers({ D, L, res, cfg, P }) {
  const [prm, setPrm] = useState({ transfer_factor: 1.0, recheck_min: 60, min_gain_min: 30, any: false, cx: true });
  const stopped = cfg.airports;
  const sw = useMemo(() => stopped.length ? E.switching(L, res.run, stopped, res.start, { ...P.h3, transfer_factor: prm.transfer_factor, recheck_min: prm.recheck_min, min_gain_min: prm.min_gain_min }, D.t100, prm.any, prm.cx ? P.h3.cancel_rate_obs : null) : null, [res, prm]);
  const O = D.observed, hours = Array.from({ length: 24 }, (_, h) => h * 60);
  const wm = O.wmata.filter((r) => String(r.date).startsWith("2023-01-11"));
  const td = O.taxi_daily.filter((r) => String(r.date).startsWith("2023-01-11") && DMV.includes(r.airport));
  const set = (k, v) => setPrm({ ...prm, [k]: v });
  return html`<div>
    <div className="grid2"><div className="card"><h3>TSA checkpoint screenings, Jan 11 vs normal <${Tag} k="obs"/></h3>
      ${DMV.map((a) => html`<div key=${a}><div className="small">${a}</div><${LineChart} x=${hours} height=${120} shade=${[360, 540]} yLabel="passengers / hour" series=${[{ name: "Jan 11", v: O.tsa_hourly[a].ev, c: COL.rec }, { name: "normal (scaled)", v: O.tsa_hourly[a].bs, c: "var(--muted)", dash: "4 4" }]}/></div>`)}
      <p className="small">Share screened 07:00–10:00 was the lowest of 17 weekdays at DCA (16.0%) and BWI (14.2%): passengers waited. DCA kept its usual 34% share of DMV screening, so no measurable switching (95% upper bound ≈ 3,000 passengers).</p></div>
    <div className="card"><h3>Metro and taxi <${Tag} k="obs"/></h3>
      <table><thead><tr><th>Measure (whole day)</th><th className="n">Jan 11</th><th className="n">normal</th><th className="n">z</th></tr></thead><tbody>
        ${wm.map((r, k) => html`<tr key=${"w" + k}><td>Metro entries, ${r.station}</td><td className="n">${nf(r.entries)}</td><td className="n">${nf(r.baseline_mean)}</td><td className="n">${nf(r.z, 1)}</td></tr>`)}
        ${td.map((r, k) => html`<tr key=${"t" + k}><td>DC taxi ${r.direction === "to_airport" ? "drop-offs at" : "pickups at"} ${r.airport}</td><td className="n">${nf(r.trips)}</td><td className="n">${nf(r.baseline_mean, 1)}</td><td className="n">${nf(r.z, 1)}</td></tr>`)}</tbody></table>
      <h3>DC taxis at DCA by hour</h3><${LineChart} x=${hours} height=${140} shade=${[360, 540]} yLabel="trips / hour" series=${[{ name: "to DCA, Jan 11", v: O.taxi_dca_hourly.to_airport.ev, c: COL.rec }, { name: "from DCA, Jan 11", v: O.taxi_dca_hourly.from_airport.ev, c: COL.delayed }, { name: "from DCA, normal", v: O.taxi_dca_hourly.from_airport.bs, c: "var(--muted)", dash: "4 4" }]}/>
      <div className="card" style=${{ background: "var(--panel2)" }}><h3>Rideshare <${Tag} k="nyc"/></h3><p>No public trip data exists for DC rideshare. As a comparison only, New York the same day: LaGuardia taxi pickups −21% and for-hire pickups −19%, JFK about −6%. This is not DMV data.</p></div></div></div>
    <div className="card" style=${{ marginTop: "12px" }}><h3>Would switching airports help? (live switching model on this run) <${Tag} k="sim"/> <${Tag} k="asm"/></h3>
      ${!stopped.length ? html`<p>Choose a stop to run the switching model.</p>` : html`<div className="grid2"><div>
        <label className="row">Drive time factor (×${prm.transfer_factor.toFixed(1)}; DCA–IAD 45, DCA–BWI 55, IAD–BWI 70 min)<input type="range" min="1" max="2" step="0.1" value=${prm.transfer_factor} onChange=${(e) => set("transfer_factor", +e.target.value)}/></label>
        <label className="row">Re-check-in time ${prm.recheck_min} min<input type="range" min="30" max="120" step="5" value=${prm.recheck_min} onChange=${(e) => set("recheck_min", +e.target.value)}/></label>
        <label className="row">Switch only if it saves ≥ ${prm.min_gain_min} min<input type="range" min="15" max="120" step="5" value=${prm.min_gain_min} onChange=${(e) => set("min_gain_min", +e.target.value)}/></label>
        <label className="row">Rebook with any airline<input type="checkbox" checked=${prm.any} onChange=${(e) => set("any", e.target.checked)}/></label>
        <label className="row">Treat the most-delayed flights as cancelled at the observed Jan 11 rates (DCA 19%, IAD 8%, BWI 9%)<input type="checkbox" checked=${prm.cx} onChange=${(e) => set("cx", e.target.checked)}/></label>
        <p className="small">Loads and spare seats: BTS T-100 Jan 2023 route averages. Drive and check-in times are assumptions. The cancellation option belongs to the passenger model only; the delay engine never cancels flights.</p></div>
        <div><div className="kpis"><div className="kpi"><b>${nf(sw.affected_pax)}</b><span>passengers on flights delayed ${'>'} 60 min</span></div><div className="kpi"><b>${nf(sw.share_pct, 1)}%</b><span>for whom switching saves time</span></div>
          ${prm.cx && html`<div className="kpi"><b>${nf(sw.cancelled_share_switch_helps_pct, 1)}%</b><span>of ${nf(sw.cancelled_pax)} cancelled passengers</span></div><div className="kpi"><b>${nf(sw.cancelled_mean_wait_h_if_staying, 1)} h</b><span>wait if they stay</span></div>`}</div>
          <h3>Extra passengers arriving at each airport</h3><${HBar} rows=${DMV.map((a) => ({ l: a, v: sw.receiving[a] || 0, c: COL.shared }))} unit=" pax"/>
          <p className="small">Port of h3_switching_model.py; matches the Python results within 3% in 232 of 240 reference cases (the rest differ only in how ties in departure time are ordered).</p></div></div>`}
    </div></div>`;
}

function Hypotheses({ D, Lget, P, cfg }) {
  const [live, setLive] = useState(null);
  useEffect(() => { setLive(null); const id = setTimeout(() => { const L = Lget(cfg.mtt), c = { ...cfg, national: false, slack: 0, metering: false, capUp: {}, pctMode: "base", propagation: true };
    const R = (o) => E.runScenario(L, P, cfgToScenario(P, { ...c, ...o }));
    const s1 = R({ airports: DMV.slice() }), s2 = DMV.map((a) => R({ airports: [a] }));
    const m0 = R({ airports: DMV.slice(), propagation: false });
    const lev = { base: s1, slack: R({ airports: DMV.slice(), slack: 15 }), met: R({ airports: DMV.slice(), metering: true }), both: R({ airports: DMV.slice(), slack: 15, metering: true }), dca: R({ airports: DMV.slice(), capUp: { DCA: true } }), pct: R({ airports: DMV.slice(), pctMode: "up" }) };
    let paxH = 0; for (let i = 0; i < L.n; i++) if (E.isDMV(L.o[i])) { const v = D.t100[L.car[i] + "|" + L.o[i] + "|" + L.d[i]]; paxH += Math.max(s1.run.delay[i] - s1.base.delay[i], 0) * (v ? v[0] : 80) / 60; }
    setLive({ s1, s2, m0, lev, paxH }); }, 30); return () => clearTimeout(id); }, [cfg.mtt, cfg.duration, cfg.startET]);
  const dc = D.observed.delay_causes.filter((r) => r.period === "event_sched_12_on");
  const ref = D.ref.h4_shares;
  const H = [
    { k: "H1", t: "A shared regional stop (S1) is worse than a local one (S2).", v: ["part", "Partly supported"], exp: "S1 vs each S2 vs the sum of S2; PCT capacity sweep",
      live: live && html`S1 ${nf(live.s1.m.excess_DMV_dep_delay_min)} min vs worst S2 ${nf(Math.max(...live.s2.map((r) => r.m.excess_DMV_dep_delay_min)))}; sum of S2 ${nf(live.s2.reduce((a, r) => a + r.m.excess_DMV_dep_delay_min, 0))}. Affected airports ${live.s1.m.other_airports_mean_excess_over_15min} vs ${Math.max(...live.s2.map((r) => r.m.other_airports_mean_excess_over_15min))}.`,
      int: "Worse in size, but additive: at the observed PCT throughput (92/h) the shared airspace is not the bottleneck; it would be below about 80/h." },
    { k: "H2", t: "Aircraft rotations carry the delay after the stop.", v: ["yes", "Supported"], exp: "Rotations on (M1) vs off (M0); inbound share; observed delay causes",
      live: live && html`TR with rotations ${hrs(live.s1.m.TR_h_after_restart)} vs ${hrs(live.m0.m.TR_h_after_restart)} without; inbound share after restart ${nf(100 * live.s1.m.share_after_restart_delay_from_inbound, 1)}%.`,
      obs: html`Observed after noon on Jan 11, late-aircraft share of delay: ${dc.map((r) => r.Origin + " " + nf(100 * r.LateAircraftDelay_share) + "%").join(", ")}.`, int: "Rotations, not the airport queue, explain the 14–15 h recovery." },
    { k: "H3", t: "Passengers switch airports.", v: ["part", "Half supported"], exp: "TSA tests on Jan 11; switching model on S1 and S2",
      obs: html`No measurable switching away from DCA; morning screening share lowest of 17 weekdays at DCA and BWI.`, live: html`Use the Passengers tab to run the switching model on this scenario.`,
      int: "People waited. Switching helps a minority of cancelled passengers, about equally in S1 and S2." },
    { k: "H4", t: "Costs fall on passengers and airlines, not on the FAA.", v: ["part", "First half supported"], exp: "Cost incidence: live Cost tab for this scenario, plus Jan 11 shares from observed data",
      obs: html`Reference shares (central): ${ref.map((r) => r.party + " " + nf(r.central_usd, 1) + "%").join(", ")}.`, live: live && html`Time cost of this run's DMV delay only: ${nf(live.paxH)} passenger-hours × $66.4 = $${nf(live.paxH * 66.4 / 1e6, 2)} M. Full breakdown by party in the Cost tab.`,
      int: "Passengers 84–92%, airlines 8–16%, FAA 0%. Taxis and Metro did not gain on Jan 11." },
    { k: "H5", t: "Slack and metering beat extra capacity.", v: ["yes", "Supported for long stops"], exp: "S1 with slack, metering, DCA +25%, PCT +25%",
      live: live && html`TR: baseline ${hrs(live.lev.base.m.TR_h_after_restart)}, slack ${hrs(live.lev.slack.m.TR_h_after_restart)}, metering ${hrs(live.lev.met.m.TR_h_after_restart)}, slack + metering ${hrs(live.lev.both.m.TR_h_after_restart)}, DCA +25% ${hrs(live.lev.dca.m.TR_h_after_restart)}, PCT +25% ${hrs(live.lev.pct.m.TR_h_after_restart)}.`,
      int: "For stops of 3 h or more slack + metering roughly halves TR; for short stops single-airport capacity helps more." },
  ];
  const isRef = cfg.duration === 180 && cfg.mtt === 30 && cfg.startET === 435;
  return html`<div>
    <p>Live lines are computed now by the engine for <b>${cfg.duration} min, MTT ${cfg.mtt}, start ${fmt(cfg.startET)}</b> (change them in the controls). ${isRef ? "These are the PD-3 reference settings, so the live numbers should equal the PD-3 tables (TR 9.25 / 6.75 / 9.0 / 4.75 / 9.0 / 9.25 h)." : "These are not the PD-3 reference settings (180 min, MTT 30, 07:15), so numbers differ from the paper."}</p>
    ${!live && html`<p className="muted">Running 11 scenarios…</p>`}
    <div style=${{ display: "grid", gap: "10px" }}>${H.map((h) => html`<div className="card" key=${h.k}><h3>${h.k}: ${h.t} <span className=${"verdict v-" + h.v[0]}>${h.v[1]}</span></h3>
      <p className="small">Experiment: ${h.exp}</p>${h.live && html`<p><${Tag} k="sim"/> ${h.live}</p>`}${h.obs && html`<p><${Tag} k="obs"/> ${h.obs}</p>`}<p className="muted">${h.int}</p></div>`)}</div>
  </div>`;
}

const SOS = [
  { id: "faa", n: "FAA · Potomac TRACON", x: 150, y: 30, c: "var(--purple)", role: "Issues NOTAMs; the Command Center can pause departures nationally; Potomac TRACON is the one airspace all three DMV airports share.", model: "Stop window [S, E) and national pause (inputs); C_PCT = 92 departures/h shared slot cap." },
  { id: "air", n: "Airports DCA · IAD · BWI", x: 470, y: 30, c: "var(--blue)", role: "Run by MWAA (DCA, IAD) and MAA (BWI); each has its own departure rate.", model: "Per-airport slot capacity μ_a (42, 27, 28 /h) and backlog B_a(t)." },
  { id: "aln", n: "Airlines · aircraft rotations", x: 600, y: 150, c: "var(--orange)", role: "Each aircraft flies a chain of legs across the country; a late arrival delays its next departure.", model: "Ready_i = max(Sched_i + own_i, Arr_prev + MTT − slack); 679 tails, 3,065 legs." },
  { id: "tsa", n: "TSA screening", x: 470, y: 280, c: "var(--green)", role: "Passengers pass security before boarding; counts show when people arrived.", model: "Observed hourly screenings (FOIA); morning-share and share-of-DMV tests (H3)." },
  { id: "pax", n: "Passengers", x: 150, y: 280, c: "var(--ink)", role: "Wait, rebook, or switch airports; bear most of the cost.", model: "Switching model with T-100 loads; cost incidence (H4)." },
  { id: "met", n: "Metro and rail", x: 10, y: 150, c: "var(--green)", role: "Silver Line to IAD, Blue/Yellow to DCA, MARC/Amtrak to BWI.", model: "Observed WMATA station entries (Reagan −20%)." },
  { id: "taxi", n: "Taxi and roads", x: 300, y: 150, c: "var(--green)", role: "Ground access and egress; no public rideshare data for DC.", model: "Observed DC taxi trips by hour; NYC proxy only for comparison." },
];
const EDGES = [["faa", "air", "stop / restart"], ["air", "aln", "slots"], ["aln", "air", "late inbound"], ["faa", "aln", "national pause"], ["tsa", "air", "boarding"], ["pax", "tsa", "arrive"], ["met", "pax", "access"], ["taxi", "pax", "access"], ["aln", "pax", "delays, cancellations"]];
function Architecture() {
  const [s, setS] = useState(SOS[1]); const P = Object.fromEntries(SOS.map((n) => [n.id, n]));
  return html`<div className="grid2"><div className="card"><svg viewBox="0 0 790 340" style=${{ width: "100%", height: "auto" }} role="img" aria-label="System of systems diagram">
    <defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="var(--muted)"/></marker></defs>
    ${EDGES.map(([a, b, t], k) => { const A = P[a], B = P[b], mx = (A.x + B.x) / 2 + 90, my = (A.y + B.y) / 2 + 20 + (k % 2 ? 16 : -16); return html`<g key=${k}><path d=${`M${A.x + 90},${A.y + 20} Q${mx},${my} ${B.x + 90},${B.y + 20}`} fill="none" stroke="var(--muted)" strokeOpacity="0.6" markerEnd="url(#ar)"/><text x=${mx} y=${my} fontSize="11" fill="var(--muted)" textAnchor="middle">${t}</text></g>`; })}
    ${SOS.map((n) => html`<g key=${n.id} className="sosnode" onClick=${() => setS(n)} tabIndex="0" onKeyDown=${(e) => e.key === "Enter" && setS(n)}><rect x=${n.x} y=${n.y} width="180" height="40" rx="8" fill="var(--panel2)" stroke=${n.c} strokeWidth=${s.id === n.id ? 3 : 1.5}/><text x=${n.x + 90} y=${n.y + 25} fontSize="13" textAnchor="middle" fill="var(--ink)">${n.n}</text></g>`)}
  </svg><p className="small">Click a system to see its role and how the model represents it.</p></div>
  <div className="card"><h3>${s.n}</h3><p>${s.role}</p><p><b>In the model:</b> ${s.model}</p>
    <h3>The five SoS characteristics, with evidence</h3><table><tbody>
      <tr><td>Operational independence</td><td>Each airport has its own μ and queue; S1 delay = sum of the three S2 runs (32,753 vs 32,747 min, 180 min).</td></tr>
      <tr><td>Managerial independence</td><td>FAA, MWAA, MAA, each airline, TSA and WMATA have different owners; only the FAA can stop the region at once.</td></tr>
      <tr><td>Geographic distribution</td><td>Three airports, one TRACON, and aircraft that reach over 140 other airports in a day.</td></tr>
      <tr><td>Emergent behaviour</td><td>No airport alone takes more than 1–4 h to drain; linked by aircraft the region needs 14–15 h (rotations on vs off in the Queue tab).</td></tr>
      <tr><td>Evolutionary development</td><td>The Silver Line reached Dulles in Nov 2022, two months before the outage.</td></tr></tbody></table></div></div>`;
}

function DataTab({ D }) {
  const v = D.observed.validation, tt = D.observed.turn_times.filter((r) => String(r.what).startsWith("observed"));
  return html`<div className="grid2"><div>
    <div className="card"><h3>Data classes used on this page</h3><table><tbody>
      <tr><td><${Tag} k="obs"/></td><td>BTS flights of Jan 11 (aircraft that touch the DMV), observed backlog, TSA hourly, WMATA, DC taxi, delay causes.</td></tr>
      <tr><td><${Tag} k="base"/></td><td>BTS schedule of Wednesday Jan 18, 2023: 679 tails, 3,065 legs, block times and own delays. The engine always runs on this day.</td></tr>
      <tr><td><${Tag} k="sim"/></td><td>Any engine output: delays, backlogs, TR, R, affected airports, planes on the maps.</td></tr>
      <tr><td><${Tag} k="ref"/></td><td>PD-3 results not recomputed live (cost incidence, TSA tests, verdicts).</td></tr>
      <tr><td><${Tag} k="asm"/></td><td>Chosen values: MTT range, drive and check-in times, meals and lodging.</td></tr>
      <tr><td><${Tag} k="nyc"/></td><td>New York data, comparison only.</td></tr></tbody></table><p className="small">No synthetic data is used.</p></div>
    <div className="card" style=${{ marginTop: "10px" }}><h3>Validation with one rule for both sides</h3><div className="scroll"><table><thead><tr><th>Case</th><th className="n">TR after 09:00</th><th className="n">Excess DMV delay</th></tr></thead><tbody>
      ${v.map((r, k) => html`<tr key=${k}><td>${r.case}</td><td className="n">${hrs(r["TR_h_after_09:00"])}</td><td className="n">${nf(r.excess_DMV_dep_delay_min)}</td></tr>`)}</tbody></table></div>
      <p className="small">Rule: rolling 60-min mean DMV departure delay back within 15 min of normal and staying there, horizon 04:00. BTS shows DMV departures near zero 06:00–09:00, so the "Validation" preset uses that window.</p></div>
    <div className="card" style=${{ marginTop: "10px" }}><h3>Engine checks</h3><p>The browser engine is a line-by-line port of <code>scenario_sim.py</code>. An automated test reproduces 393 of 393 values in the Python tables (H1/H5 scenarios, MTT sensitivity, PCT sweep) exactly, and 12 of 12 acceptance checks pass (each control changes the result it should; PCT only matters below about 80/h; rotations off removes all delay outside the DMV). A normal-day run gives a mean DMV departure delay of 6.6 min vs 6.1 observed. The Validation preset reproduces 15.0 h vs 15.5 h observed.</p></div></div>
  <div><div className="card"><h3>Minimum turn time from BTS <${Tag} k="der"/></h3><table><thead><tr><th>Airport</th><th className="n">n</th><th className="n">p05</th><th className="n">p10</th><th className="n">p25</th><th className="n">median</th></tr></thead><tbody>
      ${tt.map((r, k) => html`<tr key=${k}><td>${r.airport}</td><td className="n">${nf(r.n)}</td><td className="n">${nf(r.p05, 1)}</td><td className="n">${nf(r.p10, 1)}</td><td className="n">${nf(r.p25, 1)}</td><td className="n">${nf(r.median, 1)}</td></tr>`)}</tbody></table>
      <p className="small">Turns forced short by a late inbound, 5 comparison days. MTT = 30 lies between p10 and p25.</p></div>
    <div className="card warn" style=${{ marginTop: "10px" }}><h3>Model assumptions and limits</h3><ul>
      <li>No capacity limits at airports outside the DMV.</li><li>No cancellations in the delay engine; no passenger re-accommodation inside it.</li>
      <li>No aircraft substitutions or spares; crews stay with their aircraft (no duty limits).</li><li>Airline decisions are not modelled beyond FCFS or metered restart.</li>
      <li>Passenger switching is a rule-based model, not observed behaviour.</li><li>BTS covers reporting carriers only; IAD rotations are under-linked.</li>
      <li>Own (non-propagated) delay is taken from the Jan 18 observed delays, so normal-day noise stays in every run.</li>
      <li>With the observed stop window the model under-predicts Jan 11 delay by about 24% (37% with the 07:15 start); totals are lower bounds.</li></ul></div></div></div>`;
}

/* ---------------- guided demo ---------------- */
const DEMO = [
  ["Normal operations", "A normal Wednesday (Jan 18, 2023 schedule). Each circle is the number of flights waiting at an airport; the dashed ring is the normal level.", { cfg: { airports: [] }, tab: "overview", T: 480 }],
  ["Trigger a 180-minute shared DMV stop", "Departures stop at DCA, IAD and BWI from 07:15 to 10:15. This is scenario S1.", { cfg: { airports: DMV.slice(), duration: 180, startET: 435 }, tab: "overview", T: 450 }],
  ["Backlogs grow", "During the stop nothing leaves, so every scheduled departure adds to the queue.", { T: 600, play: true }],
  ["Operations resume", "At 10:15 departures restart, limited by each airport's slots and the shared PCT cap.", { T: 615 }],
  ["Follow the aircraft", "This is the most delayed flight whose delay was inherited from a late inbound aircraft, not from the queue. The trace walks back to the leg the stop held.", { tab: "rotations", T: 780 }],
  ["Delay spreads across the country", "Aircraft that left late arrive late elsewhere. Watch airports turn orange and red.", { tab: "national", T: 840, play: true }],
  ["Add 15 minutes of schedule slack", "Each turn absorbs up to 15 min of a late arrival.", { cfg: { slack: 15 }, tab: "queue", T: 900 }],
  ["Add metered restart", "At restart, aircraft with the most remaining legs go first.", { cfg: { slack: 15, metering: true }, tab: "queue", T: 900 }],
  ["Compare recovery", "Run the S1–S4 set: slack + metering vs extra capacity.", { tab: "compare", runSet: true }],
  ["Research findings", "Each hypothesis with the live experiment behind it.", { cfg: { slack: 0, metering: false }, tab: "hyp" }],
];

/* ---------------- app ---------------- */
const DEFAULT = { airports: DMV.slice(), duration: 180, startET: 435, national: false, mtt: 30, propagation: true, slack: 0, metering: false, capUp: {}, pctMode: "base", pctCustom: 92 };
function App({ D }) {
  const P = D.P;
  const Lc = useRef({}); const Lget = useCallback((m) => (Lc.current[m] = Lc.current[m] || E.prepare(D.base, m)), []);
  const Lobs = useMemo(() => E.prepare(D.obs, 30), []);
  const [cfg, setCfg] = useState(DEFAULT), [applied, setApplied] = useState(DEFAULT), [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("overview"), [T, setT] = useState(540), [playing, setPlaying] = useState(false), [speed, setSpeed] = useState(15);
  const [mode, setMode] = useState("sim"), [sel, setSel] = useState({ airport: "DCA", leg: null }), [list, setList] = useState([]), [demo, setDemo] = useState(-1);
  const L = Lget(applied.mtt);
  const res = useMemo(() => E.runScenario(L, P, cfgToScenario(P, applied)), [applied]);
  const dv = useMemo(() => derive(D, L, res, applied), [res]);
  const run = (c = cfg) => { setBusy(true); setTimeout(() => { setApplied(c); setSel((s) => ({ ...s, leg: null })); setBusy(false); }, 10); };
  const preset = (k) => { const m = { S1: { airports: DMV.slice(), national: false }, S2: { airports: ["DCA"], national: false }, S3: { airports: DMV.slice(), national: true }, S4: { airports: DMV.slice(), national: false, slack: 15, metering: true },
    VAL: { airports: DMV.slice(), national: true, startET: 360, duration: 180, slack: 0, metering: false }, NORMAL: { airports: [], national: false } }[k];
    const c = { ...cfg, ...(k === "S4" ? {} : { slack: 0, metering: false }), ...m }; setCfg(c); run(c); };
  // playback
  const last = useRef(0);
  useEffect(() => { if (!playing) return; let id; last.current = performance.now(); const step = (n) => { setT((t) => { const nt = Math.min(T1, t + speed * (n - last.current) / 1000); if (nt >= T1) setPlaying(false); return nt; }); last.current = n; id = requestAnimationFrame(step); }; id = requestAnimationFrame(step); return () => cancelAnimationFrame(id); }, [playing, speed]);
  // events (synchronised log)
  const events = useMemo(() => {
    const ev = [];
    if (applied.airports.length) { ev.push([res.start - OFF, `Departures stopped at ${applied.airports.join(", ")} for ${applied.duration} min${applied.national ? " (national pause)" : ""}`, "sim", "Stop"]); ev.push([res.end - OFF, "Restart: departures released into slots", "sim", "Restart"]); }
    for (const a of DMV) { let m = 0, k0 = 0; dv.ser[a].forEach((v, k) => { if (v > m) { m = v; k0 = k; } }); if (m > dv.bser[a][k0] + 3) ev.push([dv.ser.t[k0] - OFF, `${a} backlog peaks at ${m} flights`, "sim", a + " peak"]); }
    const fc = [...dv.firstCross.entries()].sort((a, b) => a[1] - b[1]); if (fc.length) ev.push([fc[0][1] - OFF, `First airport outside the DMV passes 15 min mean extra delay: ${fc[0][0]}`, "sim", "Spread: " + fc[0][0]]);
    if (isFinite(res.m.TR_h_after_restart)) ev.push([res.end - OFF + res.m.TR_h_after_restart * 60, `Regional recovery TR reached (${nf(res.m.TR_h_after_restart, 2)} h after restart)`, "sim", "Recovered"]);
    if (applied.airports.length) ev.push([dv.stab - OFF, "Network stabilises", "sim", "Stable"]);
    ev.push([360, "Jan 11: DMV departures fall to near zero (BTS)", "obs"], [540, "Jan 11: DCA departures resume (BTS)", "obs"], [540, "Jan 11: DCA backlog peaks at 68 flights", "obs"], [1384, "Jan 11: DCA backlog back to normal (backlog rule)", "obs"]);
    return ev.sort((a, b) => a[0] - b[0]);
  }, [res]);
  // demo driver
  const go = (k) => { setDemo(k); if (k < 0 || k >= DEMO.length) return; const s = DEMO[k][2]; if (s.cfg || k === 0) { const c = { ...DEFAULT }; for (let j = 0; j <= k; j++) if (DEMO[j][2].cfg) Object.assign(c, DEMO[j][2].cfg); setCfg(c); run(c); } if (s.tab) setTab(s.tab); if (s.T != null) setT(s.T); setPlaying(!!s.play); if (s.runSet) setTimeout(() => { const c = { ...DEFAULT }; for (let j = 0; j <= k; j++) if (DEMO[j][2].cfg) Object.assign(c, DEMO[j][2].cfg); const Lm = Lget(c.mtt); setList(REFSET(c).map(([l, cc]) => ({ ...summarise(D, Lm, P, cc), label: l + " · " + c.duration + " min · MTT " + c.mtt }))); }, 50); };
  const TABS = [["overview", "DMV overview"], ["queue", "Queue & recovery"], ["rotations", "Aircraft rotations"], ["national", "National spread"], ["compare", "Scenario comparison"], ["pax", "Passengers & ground"], ["cost", "Cost"], ["hyp", "Hypotheses"], ["sos", "SoS architecture"], ["data", "Data & limits"]];
  const dirty = JSON.stringify(cfg) !== JSON.stringify(applied);
  return html`<div>
    <header><div><h1>FAA NOTAM outage · DMV System-of-Systems simulator</h1><div className="small">SYST 733 Group 3 · engine on the BTS schedule of Jan 18, 2023 · observed data from Jan 11, 2023</div></div>
      <div className="tags"><${Tag} k="obs"/><${Tag} k="base"/><${Tag} k="sim"/><${Tag} k="ref"/><${Tag} k="asm"/><${Tag} k="nyc"/></div>
      <div className="btns"><button className="pri" onClick=${() => go(0)}>Guided demo</button></div></header>
    <div className="wrap"><aside><${Controls} cfg=${cfg} setCfg=${setCfg} preset=${preset} run=${() => run()} busy=${busy}/>
      ${dirty && html`<p className="small warn">Settings changed: press Run to update.</p>`}</aside>
    <main>
      <div className="kpis">
        <div className="kpi"><b>${hrs(res.m.TR_h_after_restart)}</b><span>regional recovery TR after restart</span></div>
        <div className="kpi"><b>${nf(res.m.excess_DMV_dep_delay_min)}</b><span>excess DMV delay (min)</span></div>
        <div className="kpi"><b>${nf(dv.maxB)}</b><span>max backlog (${dv.maxBA || "—"})</span></div>
        <div className="kpi"><b>${res.m.other_airports_mean_excess_over_15min}</b><span>other airports affected</span></div>
        <div className="kpi"><b>${nf(dv.ex.affectedAircraft)}</b><span>aircraft affected</span></div>
        <div className="kpi"><b>${nf(res.m.resilience_loss_R_h, 2)} h</b><span>resilience loss R</span></div>
      </div>
      <p className="small">Run: <b>${cfgLabel(applied)}</b> <${Tag} k="sim"/></p>
      <div className="tabs" role="tablist">${TABS.map(([k, l]) => html`<button key=${k} role="tab" aria-selected=${tab === k} onClick=${() => setTab(k)}>${l}</button>`)}</div>
      ${tab === "overview" && html`<${Overview} D=${D} L=${L} Lobs=${Lobs} res=${res} dv=${dv} cfg=${applied} T=${T} mode=${mode} setMode=${setMode} sel=${sel} setSel=${setSel}/>`}
      ${tab === "queue" && html`<${Queue} D=${D} L=${L} res=${res} dv=${dv} cfg=${applied} P=${P} T=${T}/>`}
      ${tab === "rotations" && html`<${Rotations} D=${D} L=${L} res=${res} dv=${dv} cfg=${applied} sel=${sel} setSel=${setSel}/>`}
      ${tab === "national" && html`<${National} D=${D} L=${L} res=${res} dv=${dv} cfg=${applied} T=${T}/>`}
      ${tab === "compare" && html`<${Compare} D=${D} Lget=${Lget} P=${P} cfg=${applied} list=${list} setList=${setList}/>`}
      ${tab === "pax" && html`<${Passengers} D=${D} L=${L} res=${res} cfg=${applied} P=${P}/>`}
      ${tab === "cost" && html`<${Cost} D=${D} L=${L} res=${res} cfg=${applied} P=${P}/>`}
      ${tab === "hyp" && html`<${Hypotheses} D=${D} Lget=${Lget} P=${P} cfg=${applied}/>`}
      ${tab === "sos" && html`<${Architecture}/>`}
      ${tab === "data" && html`<${DataTab} D=${D}/>`}
    </main></div>
    <div className="timeline">
      <div className="tl-row"><button onClick=${() => { if (T >= T1) setT(T0); setPlaying(!playing); }}>${playing ? "Pause" : "Play"}</button>
        <select aria-label="Playback speed" value=${speed} onChange=${(e) => setSpeed(+e.target.value)}><option value="5">0.5×</option><option value="15">1×</option><option value="30">2×</option><option value="60">4×</option></select>
        <span className="clock">${fmt(T)}</span></div>
      <div><input className="slider" type="range" min=${T0} max=${T1} step="1" value=${T} aria-label="Time of day (ET)" onChange=${(e) => setT(+e.target.value)}/>
        <div className="btns" style=${{ gap: "4px" }}>${events.filter((e) => e[2] === "sim").slice(0, 8).map((e, k) => html`<button key=${k} style=${{ minHeight: "28px", padding: "2px 8px", fontSize: "12px" }} onClick=${() => setT(e[0])} title=${e[1]}>${e[3]} ${fmt(e[0])}</button>`)}</div></div>
      <div className="log" aria-live="polite">${events.filter((e) => e[0] <= T).slice(-6).reverse().map((e, k) => html`<div key=${k}><span className="mono">${fmt(e[0])}</span> ${e[1]} <${Tag} k=${e[2]}/></div>`)}</div>
    </div>
    ${demo >= 0 && demo < DEMO.length && html`<div className="demo" role="dialog" aria-label="Guided demo"><div className="small">Step ${demo + 1} of ${DEMO.length}</div><h2>${DEMO[demo][0]}</h2><p>${DEMO[demo][1]}</p>
      <p className="small">Now: TR ${hrs(res.m.TR_h_after_restart)}, excess delay ${nf(res.m.excess_DMV_dep_delay_min)} min, ${res.m.other_airports_mean_excess_over_15min} other airports affected <${Tag} k="sim"/></p>
      <div className="btns"><button onClick=${() => go(demo - 1)} disabled=${demo === 0}>Back</button><button className="pri" onClick=${() => go(demo + 1)}>${demo === DEMO.length - 1 ? "Finish" : "Next"}</button><button onClick=${() => { setDemo(-1); setPlaying(false); }}>Close</button></div></div>`}
  </div>`;
}

loadAll().then((D) => ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} D=${D}/>`))
  .catch((e) => { document.getElementById("root").innerHTML = '<div class="loading">Could not load the data files: ' + String(e.message).replace(/</g, "${'<'}") + "</div>"; });
})();
