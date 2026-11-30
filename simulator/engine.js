/* SoS NOTAM simulation engine.
 * A line-by-line port of src/scenario_sim.py (build_chains, simulate, measures) and
 * src/h3_switching_model.py (switching), plus extra metrics defined in
 * docs/PHASE0_readiness_and_simulation_spec.md section 5.7.
 * Deterministic: no random numbers. Times are minutes from 00:00 UTC of the simulated day.
 * Works in the browser (window.SimEngine) and in Node (module.exports) for the parity tests.
 */
(function (root) {
  "use strict";
  const DMV = ["DCA", "IAD", "BWI"];
  const isDMV = (a) => a === "DCA" || a === "IAD" || a === "BWI";
  const BIN = 15.0;

  /* ---------- aircraftModel: tail chains (spec 5.4) ---------- */
  function prepare(legs, mtt) {
    // legs.rows: [tail, carrier, origin, dest, sched, block, air_var, dep_delay], sorted by tail then sched
    const R = legs.rows, n = R.length;
    const L = {
      n, mtt, tail: new Array(n), car: new Array(n), o: new Array(n), d: new Array(n),
      sched: new Float64Array(n), block: new Float64Array(n), air: new Float64Array(n), dd: new Float64Array(n),
      prev: new Int32Array(n), next: new Int32Array(n), schedTurn: new Float64Array(n), turn: new Float64Array(n),
      own: new Float64Array(n), propObs: new Float64Array(n), rem: new Int32Array(n),
    };
    for (let i = 0; i < n; i++) {
      const r = R[i];
      L.tail[i] = r[0]; L.car[i] = r[1]; L.o[i] = r[2]; L.d[i] = r[3];
      L.sched[i] = r[4]; L.block[i] = r[5]; L.air[i] = r[6]; L.dd[i] = r[7];
    }
    for (let i = 0; i < n; i++) {
      L.prev[i] = -1; L.next[i] = -1; L.schedTurn[i] = NaN; L.turn[i] = 0; L.propObs[i] = 0;
      if (i > 0 && L.tail[i - 1] === L.tail[i] && L.d[i - 1] === L.o[i]) {
        const prevArrSched = L.sched[i - 1] + L.block[i - 1];
        const st = L.sched[i] - prevArrSched;
        L.schedTurn[i] = st;
        if (st >= 0 && st <= 1440) {
          L.prev[i] = i - 1;
          L.turn[i] = Math.min(mtt, st);
          const slack = Math.max(st - L.turn[i], 0);
          const prevArrDelay = Math.max(L.dd[i - 1], 0) + L.air[i - 1];
          L.propObs[i] = Math.max(prevArrDelay - slack, 0);
        }
      }
      L.own[i] = Math.max(Math.max(L.dd[i], 0) - L.propObs[i], 0);
    }
    for (let i = 0; i < n; i++) if (L.prev[i] >= 0) L.next[L.prev[i]] = i;
    for (let i = n - 1; i >= 0; i--) L.rem[i] = L.next[i] < 0 ? 0 : 1 + L.rem[L.next[i]];
    return L;
  }

  /* ---------- tiny binary heap ordered by (time, index), like Python heapq on tuples ---------- */
  function Heap() { this.a = []; }
  const lt = (x, y) => x[0] < y[0] || (x[0] === y[0] && x[1] < y[1]);
  Heap.prototype.push = function (v) {
    const a = this.a; a.push(v); let i = a.length - 1;
    while (i > 0) { const p = (i - 1) >> 1; if (lt(a[i], a[p])) { [a[i], a[p]] = [a[p], a[i]]; i = p; } else break; }
  };
  Heap.prototype.pop = function () {
    const a = this.a, top = a[0], last = a.pop();
    if (a.length) {
      a[0] = last; let i = 0;
      for (;;) {
        const l = 2 * i + 1, r = l + 1; let m = i;
        if (l < a.length && lt(a[l], a[m])) m = l;
        if (r < a.length && lt(a[r], a[m])) m = r;
        if (m === i) break; [a[i], a[m]] = [a[m], a[i]]; i = m;
      }
    }
    return top;
  };
  Heap.prototype.peek = function () { return this.a[0]; };
  Heap.prototype.size = function () { return this.a.length; };

  /* ---------- simulationEngine + airportModel (spec 5.3, 5.5) ----------
   * cfg = { mu:{DCA,IAD,BWI} dep/h, cpct dep/h, stop:{apt:[s,e]}, slack (min), metering (bool),
   *         national:[s,e]|null, propagation (bool, default true) } */
  function simulate(L, cfg) {
    const n = L.n, mu = cfg.mu, slackX = cfg.slack || 0, metering = !!cfg.metering, prop = cfg.propagation !== false;
    const stop = cfg.stop || {}, national = cfg.national || null;
    const dep = new Float64Array(n).fill(NaN), arr = new Float64Array(n).fill(NaN);
    const waitIn = new Float64Array(n), waitQ = new Float64Array(n), ready = new Float64Array(n);
    const usedAp = { DCA: new Map(), IAD: new Map(), BWI: new Map() }, usedP = new Map();
    const capAp = {}; for (const a of DMV) capAp[a] = mu[a] * BIN / 60.0;
    const capP = cfg.cpct * BIN / 60.0;
    const heap = new Heap();
    for (let i = 0; i < n; i++) if (L.prev[i] < 0) heap.push([L.sched[i] + L.own[i], i]);
    let held = [];
    let releaseAt = Infinity;
    for (const a in stop) releaseAt = Math.min(releaseAt, stop[a][1]);
    const inStop = (a, t) => stop[a] !== undefined && stop[a][0] <= t && t < stop[a][1];

    function serve(i, tMin) {
      const a = L.o[i]; let t = tMin;
      if (inStop(a, t)) t = stop[a][1];
      let b = Math.floor(t / BIN);
      while ((usedAp[a].get(b) || 0) + 1 > capAp[a] + 1e-9 || (usedP.get(b) || 0) + 1 > capP + 1e-9 ||
             inStop(a, Math.max(t, b * BIN))) b += 1;
      usedAp[a].set(b, (usedAp[a].get(b) || 0) + 1);
      usedP.set(b, (usedP.get(b) || 0) + 1);
      return Math.max(t, b * BIN);
    }
    function finish(i, tDep, tReady) {
      dep[i] = tDep; ready[i] = tReady; waitQ[i] = tDep - tReady;
      arr[i] = tDep + L.block[i] + L.air[i];
      const j = L.next[i];
      if (j >= 0) {
        const base = L.sched[j] + L.own[j];
        const inbound = prop ? arr[i] + Math.max(L.turn[j] - slackX, 0.0) : -Infinity;
        waitIn[j] = Math.max(0.0, inbound - base);
        heap.push([Math.max(base, inbound), j]);
      }
    }
    function flush() {
      const order = held.slice();
      if (metering) order.sort((x, y) => (L.rem[y[1]] - L.rem[x[1]]) || (x[0] - y[0]));
      else order.sort((x, y) => x[0] - y[0]);
      for (const [tReady, i] of order) finish(i, serve(i, Math.max(tReady, releaseAt)), tReady);
      held = []; releaseAt = Infinity;
    }
    while (heap.size() || held.length) {
      if (held.length && (!heap.size() || heap.peek()[0] >= releaseAt)) { flush(); continue; }
      const [tReady, i] = heap.pop();
      const a = L.o[i];
      if (isDMV(a)) {
        if (inStop(a, tReady)) { held.push([tReady, i]); continue; }
        finish(i, serve(i, tReady), tReady);
      } else {
        let t = tReady;
        if (national && national[0] <= t && t < national[1]) t = national[1];
        finish(i, t, tReady);
      }
    }
    const delay = new Float64Array(n);
    for (let i = 0; i < n; i++) delay[i] = dep[i] - L.sched[i];
    return { dep, arr, delay, waitIn, waitQ, ready, cfg };
  }

  /* ---------- metrics (spec 5.7; first block = Python measures) ---------- */
  function roll(L, run, idx, grid) {
    const md = new Float64Array(grid.length), P = new Float64Array(grid.length);
    for (let k = 0; k < grid.length; k++) {
      const t = grid[k]; let sum = 0, cnt = 0, s = 0;
      for (const i of idx) {
        const d = run.dep[i];
        if (d > t - 60 && d <= t) { sum += run.delay[i]; cnt++; }
        const sc = L.sched[i];
        if (sc > t - 60 && sc <= t) s++;
      }
      md[k] = cnt ? sum / cnt : NaN;
      P[k] = s ? Math.min(1.0, cnt / s) : 1.0;
    }
    return { md, P };
  }
  const r2 = (x) => Math.round(x * 100) / 100;
  function pyRound(x) { // numpy/Python round half to even
    const f = Math.floor(x), d = x - f;
    if (Math.abs(d - 0.5) < 1e-9) return f % 2 === 0 ? f : f + 1;
    return Math.round(x);
  }

  function measures(L, run, base, opt) {
    // opt: {start, stopEnd, gridEnd (minutes UTC), etOffset}
    const dmvIdx = []; for (let i = 0; i < L.n; i++) if (isDMV(L.o[i])) dmvIdx.push(i);
    const grid = []; for (let t = opt.start - 60; t <= opt.gridEnd + 1e-9; t += 15) grid.push(t);
    const R = roll(L, run, dmvIdx, grid), B = roll(L, base, dmvIdx, grid);
    const ok = grid.map((_, k) => { const x = R.md[k] - B.md[k]; return (Number.isNaN(x) ? 0 : x) <= 15; });
    let tr = null;
    for (let k = 0; k < grid.length; k++) {
      if (grid[k] >= opt.stopEnd) { let all = true; for (let j = k; j < grid.length; j++) if (!ok[j]) { all = false; break; } if (all) { tr = grid[k]; break; } }
    }
    let Rl = 0; const hi = tr !== null ? tr : grid[grid.length - 1];
    for (let k = 0; k < grid.length; k++) if (grid[k] >= opt.start && grid[k] <= hi) Rl += 1 - R.P[k];
    let ex = 0; for (const i of dmvIdx) ex += run.delay[i] - base.delay[i];
    let nonEx = 0; const byAp = new Map();
    for (let i = 0; i < L.n; i++) {
      if (isDMV(L.o[i])) continue;
      const x = Math.max(run.delay[i] - base.delay[i], 0); nonEx += x;
      const e = byAp.get(L.o[i]) || [0, 0]; e[0] += x; e[1]++; byAp.set(L.o[i], e);
    }
    let affected = 0; for (const [, e] of byAp) if (e[0] / e[1] > 15) affected++;
    let wi = 0, wq = 0;
    for (const i of dmvIdx) if (L.sched[i] >= opt.stopEnd) { wi += run.waitIn[i]; wq += run.waitQ[i]; }
    return {
      TR_h_after_restart: tr !== null ? r2((tr - opt.stopEnd) / 60) : NaN,
      TR_censored: tr === null,
      resilience_loss_R_h: r2(Rl * 0.25),
      excess_DMV_dep_delay_min: pyRound(ex),
      excess_delay_other_airports_min: pyRound(nonEx),
      other_airports_mean_excess_over_15min: affected,
      share_after_restart_delay_from_inbound: Math.round(wi / Math.max(wi + wq, 1) * 1000) / 1000,
      _grid: grid, _md: R.md, _mdBase: B.md, _P: R.P, _tr: tr,
    };
  }

  // Extra metrics defined in Phase 0 spec 5.7 (new, not in the Python tables)
  function extraMetrics(L, run, base, geo) {
    let affectedTails = new Set(), delayedLegs = 0, maxDelay = 0, maxLeg = -1;
    const byAp = new Map(), byRegion = new Map();
    for (let i = 0; i < L.n; i++) {
      const x = run.delay[i] - base.delay[i];
      if (x > 15) { delayedLegs++; affectedTails.add(L.tail[i]); }
      if (x > maxDelay) { maxDelay = x; maxLeg = i; }
      const a = L.o[i];
      const e = byAp.get(a) || { ex: 0, n: 0, pos: 0 }; e.ex += x; e.pos += Math.max(x, 0); e.n++; byAp.set(a, e);
      if (!isDMV(a) && geo && geo.air[a]) { const rg = geo.air[a].region || "Other"; byRegion.set(rg, (byRegion.get(rg) || 0) + Math.max(x, 0)); }
    }
    return { affectedAircraft: affectedTails.size, delayedLegs, maxDelay, maxLeg, byAp, byRegion };
  }

  // Backlog B_a(t) = #{DMV departures at a with sched <= t < dep}; served per 15 min; utilisation
  function backlogSeries(L, run, t0, t1, step) {
    const out = { t: [], DCA: [], IAD: [], BWI: [], servedDCA: [], servedIAD: [], servedBWI: [], schedDCA: [], schedIAD: [], schedBWI: [] };
    for (let t = t0; t <= t1; t += step) {
      out.t.push(t);
      const c = { DCA: 0, IAD: 0, BWI: 0 }, s = { DCA: 0, IAD: 0, BWI: 0 }, q = { DCA: 0, IAD: 0, BWI: 0 };
      for (let i = 0; i < L.n; i++) {
        const a = L.o[i]; if (!isDMV(a)) continue;
        if (L.sched[i] <= t && t < run.dep[i]) c[a]++;
        if (run.dep[i] > t - 60 && run.dep[i] <= t) s[a]++;
        if (L.sched[i] > t - 60 && L.sched[i] <= t) q[a]++;
      }
      for (const a of DMV) { out[a].push(c[a]); out["served" + a].push(s[a]); out["sched" + a].push(q[a]); }
    }
    return out;
  }

  // Network stabilisation: first time after which no airport gains > 15 excess minutes in any 15-min bin
  function stabilisation(L, run, base, t0, t1) {
    const bins = new Map();
    for (let i = 0; i < L.n; i++) {
      const x = Math.max(run.delay[i] - base.delay[i], 0); if (x <= 0) continue;
      const b = Math.floor(run.dep[i] / 15), k = L.o[i] + "|" + b; bins.set(k, (bins.get(k) || 0) + x);
    }
    let last = t0;
    for (const [k, v] of bins) if (v > 15) { const b = +k.split("|")[1] * 15 + 15; if (b > last) last = b; }
    return Math.min(last, t1);
  }

  // Delay trace for one leg: walk back through the tail chain (spec 5.4 worked example)
  function trace(L, run, i) {
    const steps = []; let j = i;
    while (j >= 0 && steps.length < 12) {
      const p = L.prev[j];
      steps.push({
        leg: j, tail: L.tail[j], car: L.car[j], o: L.o[j], d: L.d[j], sched: L.sched[j], own: L.own[j], turn: L.turn[j],
        prevArr: p >= 0 ? run.arr[p] : null, ready: run.ready[j], dep: run.dep[j], arr: run.arr[j], delay: run.delay[j],
        waitIn: run.waitIn[j], waitQ: run.waitQ[j],
      });
      if (run.waitIn[j] <= 0) break;
      j = p;
    }
    return steps;
  }

  /* ---------- passengerModel: port of h3_switching_model.switching ---------- */
  function switching(L, run, stopped, start, prm, t100, anyCarrier, cancelRate) {
    const tt = {}; for (const k in prm.transfer_min) tt[k.split("-").sort().join("-")] = prm.transfer_min[k];
    const F = [];
    for (let i = 0; i < L.n; i++) if (isDMV(L.o[i])) {
      const v = t100[L.car[i] + "|" + L.o[i] + "|" + L.d[i]];
      F.push({ i, o: L.o[i], d: L.d[i], car: L.car[i], sched: L.sched[i], dep: run.dep[i], delay: run.delay[i], pax: v ? v[0] : null, spare: v ? v[1] : 0 });
    }
    const paxKnown = F.filter((f) => f.pax !== null).map((f) => f.pax).sort((a, b) => a - b);
    const med = paxKnown.length ? (paxKnown.length % 2 ? paxKnown[(paxKnown.length - 1) / 2] : (paxKnown[paxKnown.length / 2 - 1] + paxKnown[paxKnown.length / 2]) / 2) : 0;
    for (const f of F) { if (f.pax === null) f.pax = med; f.spareLeft = pyRound(f.spare); }
    const need = F.filter((f) => f.delay > 60 && stopped.includes(f.o)).map((f) => ({ ...f, t0: f.sched > start ? f.sched : start, cancelled: false, moved: 0, saved: 0 }));
    const byI = new Map(F.map((f) => [f.i, f]));
    if (cancelRate) for (const a of stopped) {
      const k = pyRound(cancelRate[a] * F.filter((f) => f.o === a).length);
      need.filter((x) => x.o === a).sort((x, y) => y.delay - x.delay).slice(0, k).forEach((x) => { x.cancelled = true; byI.get(x.i).spareLeft = 0; });
    }
    const canc = new Set(need.filter((x) => x.cancelled).map((x) => x.i));
    need.sort((x, y) => x.t0 - y.t0);
    const recv = {}; const sorted = F.slice().sort((x, y) => x.dep - y.dep);
    for (const x of need) {
      let left = pyRound(x.pax); let xdep = x.dep;
      if (x.cancelled) {
        let placed = 0, first = null;
        for (const y of sorted) {
          if (y.o !== x.o || y.d !== x.d || y.dep < x.t0 || y.spareLeft <= 0 || canc.has(y.i)) continue;
          if (!anyCarrier && y.car !== x.car) continue;
          const k = Math.min(left - placed, y.spareLeft);
          if (k > 0) { if (first === null) first = y.dep; placed += k; }
          if (placed >= left) break;
        }
        let tomorrow = Infinity; for (const y of F) if (y.o === x.o && y.d === x.d) tomorrow = Math.min(tomorrow, y.sched);
        xdep = first !== null ? first : tomorrow + 1440;
        x.cxWait = (xdep - x.sched) / 60;
      }
      for (const y of sorted) {
        if (left === 0) break;
        if (y.d !== x.d || y.o === x.o || y.spareLeft <= 0) continue;
        if (!anyCarrier && y.car !== x.car) continue;
        const reach = x.t0 + tt[[x.o, y.o].sort().join("-")] * prm.transfer_factor + prm.recheck_min;
        const gain = xdep - y.dep;
        if (y.dep >= reach && y.dep >= y.sched && gain >= prm.min_gain_min) {
          const k = Math.min(left, y.spareLeft);
          y.spareLeft -= k; left -= k; x.moved += k; x.saved += k * gain;
          recv[y.o] = (recv[y.o] || 0) + k;
        }
      }
    }
    const aff = need.reduce((s, x) => s + pyRound(x.pax), 0), mv = need.reduce((s, x) => s + x.moved, 0);
    const cx = need.filter((x) => x.cancelled), cxPax = cx.reduce((s, x) => s + pyRound(x.pax), 0);
    const cxW = cx.reduce((s, x) => s + x.cxWait * x.pax, 0) / Math.max(cx.reduce((s, x) => s + x.pax, 0), 1e-9);
    return {
      affected_pax: aff, pax_switch_helps: mv, share_pct: aff ? Math.round(1000 * mv / aff) / 10 : 0,
      mean_time_saved_h: mv ? r2(need.reduce((s, x) => s + x.saved, 0) / mv / 60) : 0,
      cancelled_flights: cx.length, cancelled_pax: cxPax, cancelled_pax_switch_helps: cx.reduce((s, x) => s + x.moved, 0),
      cancelled_mean_wait_h_if_staying: cx.length ? r2(cxW) : NaN,
      cancelled_share_switch_helps_pct: cx.length ? Math.round(1000 * cx.reduce((s, x) => s + x.moved, 0) / cxPax) / 10 : 0,
      receiving: recv,
    };
  }

  /* ---------- scenarioManager helpers ---------- */
  // Builds the paired (run, base) exactly like scenario_sim.main().run(): the baseline gets the same levers.
  function runScenario(L, P, s) {
    const day0 = 0, off = P.ET_OFFSET_h * 60;
    const start = s.startET + off, end = start + s.duration;
    const mu = { ...P.mu }; for (const a of DMV) if (s.capUp && s.capUp[a]) mu[a] *= 1.25;
    const cpct = s.cpct !== undefined ? s.cpct : P.C_PCT * (s.pctUp ? 1.25 : 1.0);
    const common = { mu, cpct, slack: s.slack || 0, metering: !!s.metering, propagation: s.propagation !== false };
    const stop = {}; for (const a of s.airports) stop[a] = [start, end];
    const base = simulate(L, { ...common, stop: {} });
    const run = simulate(L, { ...common, stop, national: s.national ? [start, end] : null });
    const gridEnd = s.gridEnd !== undefined ? s.gridEnd : (24 + 4) * 60 + off; // default horizon 04:00 ET next day
    const m = measures(L, run, base, { start, stopEnd: end, gridEnd });
    return { run, base, m, start, end, mu, cpct };
  }

  const api = { DMV, isDMV, prepare, simulate, measures, extraMetrics, backlogSeries, stabilisation, trace, switching, runScenario, pyRound };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SimEngine = api;
})(typeof window !== "undefined" ? window : globalThis);
