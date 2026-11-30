// Acceptance criteria (Phase 0 spec / build spec section 15) checked on the engine itself.
const fs = require("fs"), path = require("path"), E = require("../engine.js");
const D = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", f)));
const legs = D("legs_base_2023-01-18.json"), P = D("params.json").params, geo = D("geo.json");
const L30 = E.prepare(legs, 30), L45 = E.prepare(legs, 45), DMV = E.DMV;
const S = (L, o) => E.runScenario(L, P, { airports: DMV, duration: 180, startET: 435, ...o });
const aff = (r) => { const m = E.extraMetrics(L30, r.run, r.base, geo); return new Set([...m.byAp].filter(([a, e]) => !E.isDMV(a) && e.pos / e.n > 15).map(([a]) => a)); };
const out = []; const ok = (name, c) => out.push([c ? "PASS" : "FAIL", name]);
const s60 = S(L30, { duration: 60 }), s180 = S(L30, {});
ok("Stop duration changes the simulation (60 vs 180 min excess)", s60.m.excess_DMV_dep_delay_min !== s180.m.excess_DMV_dep_delay_min);
const a1 = aff(S(L30, { airports: ["DCA"] })), a2 = aff(S(L30, { airports: ["IAD"] }));
ok("Selected airports change the affected network (S2 DCA vs S2 IAD sets differ)", [...a1].join() !== [...a2].join());
ok("MTT changes readiness and downstream delay (30 vs 45)", S(L45, {}).m.excess_DMV_dep_delay_min > s180.m.excess_DMV_dep_delay_min);
ok("Slack changes rotation propagation", S(L30, { slack: 15 }).m.excess_delay_other_airports_min < s180.m.excess_delay_other_airports_min);
ok("Metering changes recovery", S(L30, { metering: true }).m.TR_h_after_restart !== s180.m.TR_h_after_restart);
const bs = (r) => { const s = E.backlogSeries(L30, r.run, 540, 1980, 15); return s.DCA.reduce((a, v, k) => (v > 10 ? s.t[k] : a), 0); };
ok("DCA capacity +25% clears the DCA backlog sooner", bs(S(L30, { capUp: { DCA: true } })) < bs(s180));
const pUp = S(L30, { cpct: P.C_PCT * 1.25 }), p70 = S(L30, { cpct: 70 });
ok("PCT +25% has no effect where PCT is not binding (92/h)", pUp.m.excess_DMV_dep_delay_min === s180.m.excess_DMV_dep_delay_min);
ok("PCT matters where it binds (70/h)", p70.m.excess_DMV_dep_delay_min > s180.m.excess_DMV_dep_delay_min + 1000);
const noProp = S(L30, { propagation: false });
ok("National propagation comes only from aircraft connections (rotations off => no delay elsewhere)", noProp.m.excess_delay_other_airports_min === 0 && s180.m.excess_delay_other_airports_min > 0);
ok("Rotations extend recovery beyond the queue (TR M1 > TR M0)", s180.m.TR_h_after_restart > noProp.m.TR_h_after_restart);
let pick = -1, best = 0; for (let i = 0; i < L30.n; i++) { const x = s180.run.waitIn[i] - s180.base.waitIn[i]; if (x > best) { best = x; pick = i; } }
const t = E.trace(L30, s180.run, pick), root = t[t.length - 1];
ok(`The leg with the most extra inbound wait traces back through its tail chain to a leg held at a stopped DMV airport (${t.length} steps, root ${root.o}->${root.d})`, t.length >= 2 && E.isDMV(root.o) && root.waitQ > 0);
const n = E.runScenario(L30, P, { airports: [], duration: 180, startET: 435 });
ok("Normal day: no excess delay", n.m.excess_DMV_dep_delay_min === 0);
let pass = 0; for (const [s, nme] of out) { console.log(s, nme); if (s === "PASS") pass++; }
console.log(`${pass}/${out.length} acceptance checks passed`); process.exit(pass === out.length ? 0 : 1);
