// Parity test: the browser engine must reproduce the Python tables before any UI is trusted.
// Run: node tests/parity.test.js
const fs = require("fs"), path = require("path");
const E = require("../engine.js");
const D = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", f)));
const csv = (f) => {
  const [h, ...rows] = fs.readFileSync(f, "utf8").trim().split("\n");
  const H = h.split(",");
  return rows.map((r) => { const v = r.split(","); const o = {}; H.forEach((k, i) => (o[k] = v[i])); return o; });
};
const TAB = path.join(__dirname, "..", "..", "outputs", "tables") + path.sep;
const legs = D("legs_base_2023-01-18.json"), P = D("params.json").params, t100 = D("params.json").t100;
let fail = 0, pass = 0;
const check = (name, got, want, tol = 0) => {
  const g = Number(got), w = Number(want);
  const ok = (Number.isNaN(g) && (Number.isNaN(w) || want === "" )) || Math.abs(g - w) <= tol;
  if (ok) pass++; else { fail++; console.log("FAIL", name, "got", got, "want", want); }
};
const PY_GRID_END = (24 + 5 - 0.25) * 60; // Python measures() horizon (23:45 ET)
const DMV = E.DMV;
function scen(L, airports, dur, extra = {}) {
  return E.runScenario(L, P, { airports, duration: dur, startET: 7 * 60 + 15, gridEnd: PY_GRID_END, ...extra });
}
// 1) scenario_h1_h5.csv (MTT 30)
const Lc = {}; const L = (mtt) => (Lc[mtt] = Lc[mtt] || E.prepare(legs, mtt));
const t0 = Date.now();
for (const r of csv(TAB + "scenario_h1_h5.csv")) {
  const dur = +r.duration_min, aps = r.stopped.split("+");
  const map = {
    "S1 shared failure": {}, "S2 local event": {}, "S1 national pause (Jan 2023 type)": { national: true },
    "S1 baseline policy": {}, "S1 + schedule slack +15 min": { slack: 15 }, "S1 + restart metering (most remaining legs first)": { metering: true },
    "S1 + slack +15 and metering": { slack: 15, metering: true }, "S1 + DCA capacity +25% (single airport)": { capUp: { DCA: true } },
    "S1 + PCT capacity +25%": { pctUp: true },
  };
  const res = scen(L(30), aps, dur, map[r.scenario]).m;
  const tag = `${r.scenario} ${r.stopped} ${dur}`;
  check(tag + " TR", res.TR_h_after_restart, r.TR_h_after_restart === "" ? NaN : r.TR_h_after_restart);
  check(tag + " R", res.resilience_loss_R_h, r.resilience_loss_R_h, 0.011);
  check(tag + " excess", res.excess_DMV_dep_delay_min, r.excess_DMV_dep_delay_min, 1);
  check(tag + " other", res.excess_delay_other_airports_min, r.excess_delay_other_airports_min, 1);
  check(tag + " spread", res.other_airports_mean_excess_over_15min, r.other_airports_mean_excess_over_15min);
  check(tag + " inbound", res.share_after_restart_delay_from_inbound, r.share_after_restart_delay_from_inbound, 0.0011);
}
// 2) phase0_sensitivity_mtt.csv (MTT 20/30/45, incl. DCA+IAD)
const smap = {
  "S1 all three": [DMV, {}], "S2 DCA": [["DCA"], {}], "S2 IAD": [["IAD"], {}], "S2 BWI": [["BWI"], {}], "S2b DCA+IAD": [["DCA", "IAD"], {}],
  "S1 + slack 15": [DMV, { slack: 15 }], "S1 + metering": [DMV, { metering: true }], "S1 + slack + metering": [DMV, { slack: 15, metering: true }],
  "S1 + DCA +25%": [DMV, { capUp: { DCA: true } }], "S1 + PCT +25%": [DMV, { pctUp: true }], "National pause": [DMV, { national: true }],
};
for (const r of csv(TAB + "phase0_sensitivity_mtt.csv")) {
  const [aps, ex] = smap[r.scenario];
  const res = scen(L(+r.MTT), aps, +r.duration_min, ex).m;
  const tag = `MTT${r.MTT} ${r.scenario} ${r.duration_min}`;
  check(tag + " TR", res.TR_h_after_restart, r.TR_h_after_restart === "" ? NaN : r.TR_h_after_restart);
  check(tag + " excess", res.excess_DMV_dep_delay_min, r.excess_DMV_dep_delay_min, 1);
  check(tag + " spread", res.other_airports_mean_excess_over_15min, r.other_airports_mean_excess_over_15min);
}
// 3) PCT sweep
for (const r of csv(TAB + "phase0_pct_capacity_sweep.csv")) {
  const c = +r.C_PCT_per_h, s1 = scen(L(30), DMV, 180, { cpct: c }).m;
  let s2 = 0; for (const a of DMV) s2 += scen(L(30), [a], 180, { cpct: c }).m.excess_DMV_dep_delay_min;
  check(`PCT ${c} S1`, s1.excess_DMV_dep_delay_min, r.S1_excess_min, 1);
  check(`PCT ${c} sumS2`, s2, r.sum_S2_excess_min, 3);
}
// 4) H3 switching model (stable-sort port; Python uses unstable quicksort on ties, so allow 3% tolerance)
const h3 = csv(TAB + "h3_switching_model.csv").filter((r) => +r.transfer_time_factor === 1);
const hprm = { ...P.h3, transfer_factor: 1.0 };
const scenAps = { "S1 shared (DCA+IAD+BWI)": [DMV, false], "S1 national pause": [DMV, true], "S2 local at DCA": [["DCA"], false], "S2 local at IAD": [["IAD"], false], "S2 local at BWI": [["BWI"], false] };
let h3n = 0, h3bad = 0;
for (const r of h3) {
  const [aps, nat] = scenAps[r.scenario];
  const start = 7 * 60 + 15 + 300, end = start + +r.duration_min;
  const stop = {}; for (const a of aps) stop[a] = [start, end];
  const run = E.simulate(L(30), { mu: P.mu, cpct: P.C_PCT, stop, national: nat ? [start, end] : null });
  const s = E.switching(L(30), run, aps, start, hprm, t100, r.rebooking === "any carrier", r.cancellations === "none" ? null : P.h3.cancel_rate_obs);
  const tol = (w) => Math.max(3, 0.03 * Math.abs(w));
  for (const k of ["affected_pax", "pax_switch_helps", "cancelled_pax", "cancelled_pax_switch_helps"]) {
    h3n++; const w = +r[k]; if (Math.abs(s[k] - w) > tol(w)) { h3bad++; console.log("H3 diff", r.scenario, r.duration_min, r.rebooking, r.cancellations, k, s[k], w); }
  }
}
console.log(`engine parity: ${pass} passed, ${fail} failed; H3 switching within tolerance: ${h3n - h3bad}/${h3n}; ${((Date.now() - t0) / 1000).toFixed(1)} s`);
process.exit(fail ? 1 : 0);
