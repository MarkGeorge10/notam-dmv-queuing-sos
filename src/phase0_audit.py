"""Phase 0 completion analysis (audit before building the interactive simulation).
A. Empirical turn times from BTS (to ground the MTT assumption).
B. Sensitivity of H1/H5 results to MTT (20/30/45).
C. Is the shared PCT cap ever binding? Slot utilisation per 15-min bin.
D. Validation with matched definitions: national pause vs Jan 11 observed, same TR rule, horizon to 04:00 next day.
E. Additivity check for a two-airport stop (DCA+IAD)."""
import numpy as np, pandas as pd
from common import p, load_config
import scenario_sim as ss

DMV = ss.DMV
cfg = load_config(); sc = cfg["scenarios"]; DAY = sc["base_day"]
rates = pd.read_csv(p("outputs", "tables", "rate_estimates.csv")).set_index("airport")
MU = {a: float(rates.loc[a, "mu_rolling60_max"]) for a in DMV}
CP = float(pd.read_csv(p("outputs", "tables", "scenario_setup.csv")).C_PCT_per_hr.iloc[0])
scr = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
BASEDAYS = scr.loc[scr.selected, "FlightDate"].dt.strftime("%Y-%m-%d").tolist()
OUT = lambda n: p("outputs", "tables", n)

def turns():
    rows = []
    for day in BASEDAYS:
        d = ss.load_day(cfg, day)
        d["arr"] = d.sched + pd.to_timedelta(d.dep_delay + d.block + d.air_var, "m")
        d["dep"] = d.sched + pd.to_timedelta(d.dep_delay, "m")
        g = d.groupby("Tail_Number")
        d["prev_dest"], d["prev_arr"], d["prev_arr_delay"] = g.Dest.shift(), g.arr.shift(), (g.dep_delay.shift() + g.air_var.shift())
        d["prev_sched_arr"] = g.sched.shift() + pd.to_timedelta(g.block.shift(), "m")
        k = d[(d.prev_dest == d.Origin) & d.prev_arr.notna()].copy()
        k["obs_turn"] = (k.dep - k.prev_arr).dt.total_seconds() / 60
        k["sched_turn"] = (k.sched - k.prev_sched_arr).dt.total_seconds() / 60
        k = k[k.sched_turn.between(0, 24 * 60) & k.obs_turn.between(0, 24 * 60)]
        k["binding"] = (k.prev_arr > k.sched) & (k.dep_delay > 0)    # inbound landed after scheduled departure
        k["day"] = day; rows.append(k)
    k = pd.concat(rows)
    k["grp"] = np.where(k.Origin.isin(DMV), k.Origin, "other")
    def q(x): return pd.Series({"n": len(x), "p05": x.quantile(.05), "p10": x.quantile(.10), "p25": x.quantile(.25), "median": x.median()})
    t1 = k.groupby("grp").sched_turn.apply(q).unstack().round(1).assign(what="scheduled turn, all linked legs")
    t2 = k[k.binding].groupby("grp").obs_turn.apply(q).unstack().round(1).assign(what="observed turn when inbound was late (propagation binding)")
    allb = q(k[k.binding].obs_turn).round(1).to_frame().T.assign(what="observed binding turn, all airports"); allb.index = ["ALL"]
    out = pd.concat([t1, t2, allb]); out.index.name = "airport"; out.to_csv(OUT("phase0_turn_times.csv"))
    return out

def slot_use(r, cap_ap, cp):
    x = r[r.Origin.isin(DMV)].copy()
    x["bin"] = ((x.dep - x.dep.min().normalize()).dt.total_seconds() // 900).astype(int)
    pct = x.groupby("bin").size(); ap = x.groupby(["Origin", "bin"]).size()
    return {"pct_bins_at_cap": int((pct >= np.floor(cp * .25 + 1e-9)).sum()), "pct_max_per_15min": int(pct.max()),
            "pct_cap_per_15min": round(cp / 4, 2),
            **{f"{a}_bins_at_cap": int((ap.loc[a] >= np.floor(cap_ap[a] / 4 + 1e-9)).sum()) for a in DMV}}

def sens():
    rows = []
    for mtt in [20, 30, 45]:
        d = ss.build_chains(ss.load_day(cfg, DAY), mtt)
        st = pd.Timestamp(f"{DAY} {sc['start_et']}") + pd.Timedelta(hours=ss.ET_OFFSET)
        base = ss.simulate(d, MU, CP, {})
        def run(name, aps, dur, **kw):
            mu = dict(MU); cp = CP
            if kw.pop("dca", False): mu["DCA"] *= 1.25
            if kw.pop("pct", False): cp *= 1.25
            nat = kw.pop("national", False)
            b = ss.simulate(d, mu, cp, {}, **kw) if (mu != MU or cp != CP or kw) else base
            en = st + pd.Timedelta(minutes=dur)
            r = ss.simulate(d, mu, cp, {a: (st, en) for a in aps}, national=(st, en) if nat else None, **kw)
            m = ss.measures(r, b, DAY, en, st)
            rows.append({"MTT": mtt, "scenario": name, "duration_min": dur, **m, **slot_use(r, mu, cp)})
        for dur in [105, 180]:
            run("S1 all three", DMV, dur)
            for a in DMV: run(f"S2 {a}", (a,), dur)
            run("S2b DCA+IAD", ("DCA", "IAD"), dur)
            run("S1 + slack 15", DMV, dur, extra_slack=15.0)
            run("S1 + metering", DMV, dur, metering=True)
            run("S1 + slack + metering", DMV, dur, extra_slack=15.0, metering=True)
            run("S1 + DCA +25%", DMV, dur, dca=True)
            run("S1 + PCT +25%", DMV, dur, pct=True)
        run("National pause", DMV, 180, national=True)
    out = pd.DataFrame(rows); out.to_csv(OUT("phase0_sensitivity_mtt.csv"), index=False)
    return out

def tr_rule(dep_df, base_mean_by_bin, t0, grid):
    """PD-2 TR: first t >= t0 after which rolling-60 mean departure delay stays within 15 min of baseline."""
    md = []
    for t in grid:
        w = dep_df[(dep_df.dep > t - pd.Timedelta(minutes=60)) & (dep_df.dep <= t)]
        md.append(w.delay.mean() if len(w) else np.nan)
    md = np.array(md); ex = np.nan_to_num(md - base_mean_by_bin, nan=0.0)
    for k, t in enumerate(grid):
        if t >= t0 and (ex[k:] <= 15).all(): return round((t - t0).total_seconds() / 3600, 2)
    return np.nan

def validation():
    """Same TR rule on observed Jan 11 and on simulated national pauses, horizon to 04:00 ET next day."""
    obs = ss.load_day(cfg, "2023-01-11"); obs = obs[obs.Origin.isin(DMV)].copy()
    obs["dep"] = obs.sched + pd.to_timedelta(obs.dep_delay, "m"); obs["delay"] = obs.dep_delay
    grid_o = pd.date_range(pd.Timestamp("2023-01-11 09:00") + pd.Timedelta(hours=5), pd.Timestamp("2023-01-12 04:00") + pd.Timedelta(hours=5), freq="15min")
    # baseline: comparison days' rolling mean by clock time
    bm = []
    for day in BASEDAYS:
        b = ss.load_day(cfg, day); b = b[b.Origin.isin(DMV)].copy()
        b["dep"] = b.sched + pd.to_timedelta(b.dep_delay, "m"); b["delay"] = b.dep_delay
        g = grid_o + (pd.Timestamp(day) - pd.Timestamp("2023-01-11"))
        bm.append([b[(b.dep > t - pd.Timedelta(minutes=60)) & (b.dep <= t)].delay.mean() for t in g])
    bm = np.nanmean(np.array(bm, dtype=float), axis=0)
    rows = [{"case": "OBSERVED Jan 11 (BTS, operated flights only)", "TR_h_after_09:00": tr_rule(obs, bm, grid_o[0], grid_o),
             "excess_DMV_dep_delay_min": 58663, "note": "excess delay from cost_estimates (vs comparison days)"}]
    d = ss.build_chains(ss.load_day(cfg, DAY), cfg["network"]["mtt_minutes"]); base = ss.simulate(d, MU, CP, {})
    b = base[base.Origin.isin(DMV)]
    grid_s = pd.date_range(pd.Timestamp(f"{DAY} 09:00") + pd.Timedelta(hours=5), pd.Timestamp(f"{DAY} 04:00") + pd.Timedelta(hours=29), freq="15min")
    bms = np.array([b[(b.dep > t - pd.Timedelta(minutes=60)) & (b.dep <= t)].delay.mean() for t in grid_s], dtype=float)
    for st_et, dur in [("07:15", 105), ("07:15", 180), ("06:00", 180), ("06:00", 240)]:
        st = pd.Timestamp(f"{DAY} {st_et}") + pd.Timedelta(hours=5); en = st + pd.Timedelta(minutes=dur)
        r = ss.simulate(d, MU, CP, {a: (st, en) for a in DMV}, national=(st, en))
        rr = r[r.Origin.isin(DMV)]
        g0 = pd.Timestamp(f"{DAY} 09:00") + pd.Timedelta(hours=5)
        rows.append({"case": f"SIM national pause {st_et} + {dur} min (base day {DAY})",
                     "TR_h_after_09:00": tr_rule(rr, bms, max(en, g0), grid_s) + max(0, (en - g0).total_seconds() / 3600) if not np.isnan(tr_rule(rr, bms, max(en, g0), grid_s)) else np.nan,
                     "excess_DMV_dep_delay_min": round(float(rr.delay.sum() - b.delay.sum())), "note": "no cancellations, crews stay with aircraft"})
    out = pd.DataFrame(rows); out.to_csv(OUT("phase0_validation_matched.csv"), index=False)
    return out

if __name__ == "__main__":
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(turns().to_string())
    print(validation().to_string())
    s = sens()
    print(s[["MTT", "scenario", "duration_min", "TR_h_after_restart", "resilience_loss_R_h", "excess_DMV_dep_delay_min",
             "other_airports_mean_excess_over_15min", "pct_bins_at_cap", "pct_max_per_15min", "DCA_bins_at_cap"]].to_string())
