"""H3 model test - when does switching to another DMV airport actually help a passenger?

Runs the H1/H5 tail-chain simulator (scenario_sim) and, for every DMV departure delayed > 60 min,
asks: could its passengers reach another DMV airport and board a flight to the SAME destination,
with spare seats, earlier than their own delayed flight?  Seats are allocated greedily in order of
the decision time.  Passengers and spare seats per flight are T-100 carrier x route monthly averages
(observed, January 2023).  Ground transfer and re-check-in times are ASSUMPTIONS (config.yaml).
H3 predicts: switching helps many passengers in S2 (local failure) and almost none in S1 / national."""
import pandas as pd, numpy as np
from common import p, load_config
import scenario_sim as ss

DMV = ss.DMV

def run_scenarios(cfg):
    sc = cfg["scenarios"]; day = sc["base_day"]; mtt = cfg["network"]["mtt_minutes"]
    rates = pd.read_csv(p("outputs", "tables", "rate_estimates.csv")).set_index("airport")
    mu = {a: float(rates.loc[a, "mu_rolling60_max"]) for a in DMV}
    setup = pd.read_csv(p("outputs", "tables", "scenario_setup.csv"))
    c_pct = float(setup.C_PCT_per_hr.iloc[0])
    d = ss.build_chains(ss.load_day(cfg, day), mtt)
    start = pd.Timestamp(f"{day} {sc['start_et']}") + pd.Timedelta(hours=ss.ET_OFFSET)
    out = {}
    for dur in cfg["h3"]["durations_min"]:
        end = start + pd.Timedelta(minutes=dur)
        for name, aps, nat in [("S1 shared (DCA+IAD+BWI)", DMV, False), ("S1 national pause", DMV, True)] + \
                              [(f"S2 local at {a}", (a,), False) for a in DMV]:
            r = ss.simulate(d, mu, c_pct, {a: (start, end) for a in aps}, national=(start, end) if nat else None)
            out[(name, dur)] = (r, aps, start, end)
    return out

def switching(r, stopped, start, cfg, any_carrier, cancel_rate=None):
    h = cfg["h3"]
    t = pd.read_csv(p("data", "external", "t100_segment_dmv_origin_2023_01.csv"))
    t = t[t.DEPARTURES_PERFORMED > 0].groupby(["UNIQUE_CARRIER", "ORIGIN", "DEST"])[["SEATS", "PASSENGERS", "DEPARTURES_PERFORMED"]].sum()
    t["pax"] = t.PASSENGERS / t.DEPARTURES_PERFORMED; t["spare"] = ((t.SEATS - t.PASSENGERS) / t.DEPARTURES_PERFORMED).clip(lower=0)
    f = r[r.Origin.isin(DMV)].copy()
    f = f.join(t[["pax", "spare"]], on=["Reporting_Airline", "Origin", "Dest"])
    f["pax"] = f.pax.fillna(f.pax.median()); f["spare"] = f.spare.fillna(0.0)
    f["spare_left"] = f.spare.round().astype(int)
    tt = {tuple(sorted(k.split("-"))): v for k, v in h["transfer_min"].items()}
    need = f[(f.delay > 60) & f.Origin.isin(stopped)].copy()
    need["t0"] = need.sched.where(need.sched > start, start)          # decision time
    need["cancelled"] = False
    if cancel_rate:   # cancel the most-delayed flights at each stopped airport (observed Jan 11 excess rate)
        for a in stopped:
            k = int(round(cancel_rate[a] * (f.Origin == a).sum()))
            idx = need[need.Origin == a].sort_values("delay", ascending=False).index[:k]
            need.loc[idx, "cancelled"] = True
            f.loc[idx, "spare_left"] = 0
    canc = set(need.index[need.cancelled])
    need = need.sort_values("t0")
    rows = []
    for i, x in need.iterrows():
        left = int(round(x.pax)); moved = 0; saved = 0.0
        if x.cancelled:   # waiting = next flight from the SAME airport to the same destination with seats
            pool = f[(f.Origin == x.Origin) & (f.Dest == x.Dest) & (f.dep >= x.t0) & (f.spare_left > 0) & ~f.index.isin(canc)]
            if not any_carrier:
                pool = pool[pool.Reporting_Airline == x.Reporting_Airline]
            own_dep = []
            for j, y in pool.sort_values("dep").iterrows():
                k = min(left - sum(n for n, _ in own_dep), int(f.at[j, "spare_left"]))
                if k > 0: own_dep.append((k, y.dep))
                if sum(n for n, _ in own_dep) >= left: break
            # passengers not placed today wait for the first flight on the route tomorrow
            first = f[(f.Origin == x.Origin) & (f.Dest == x.Dest)].sched.min() + pd.Timedelta(days=1)
            wait_dep = own_dep[0][1] if own_dep else first
            x = x.copy(); x["dep"] = wait_dep
            need.at[i, "cx_wait_h"] = (wait_dep - x.sched).total_seconds() / 3600
        cand = f[(f.Dest == x.Dest) & (f.Origin != x.Origin) & (f.spare_left > 0)]
        if not any_carrier:
            cand = cand[cand.Reporting_Airline == x.Reporting_Airline]
        for j, y in cand.sort_values("dep").iterrows():
            if left == 0: break
            reach = x.t0 + pd.Timedelta(minutes=tt[tuple(sorted((x.Origin, y.Origin)))] * h["transfer_factor"] + h["recheck_min"])
            gain = (x.dep - y.dep).total_seconds() / 60
            if y.dep >= reach and y.dep >= y.sched - pd.Timedelta(minutes=0) and gain >= h["min_gain_min"]:
                k = min(left, int(f.at[j, "spare_left"]))
                f.at[j, "spare_left"] -= k; left -= k; moved += k; saved += k * gain
                rows.append({"to_airport": y.Origin, "pax": k, "arrive_landside": reach})
        need.at[i, "moved"] = moved; need.at[i, "saved_min"] = saved
    aff = need.pax.round().sum()
    cx = need[need.cancelled]; cx_pax = cx.pax.round().sum()
    mv = need.moved.sum() if len(need) else 0
    return {"affected_pax": int(aff), "pax_switch_helps": int(mv),
            "share_pct": round(100 * mv / aff, 1) if aff else 0.0,
            "mean_time_saved_h": round(need.saved_min.sum() / mv / 60, 2) if mv else 0.0,
            "cancelled_flights": int(len(cx)), "cancelled_pax": int(cx_pax),
            "cancelled_pax_switch_helps": int(cx.moved.sum()) if len(cx) else 0,
            "cancelled_mean_wait_h_if_staying": round(float((cx.cx_wait_h * cx.pax).sum() / cx.pax.sum()), 2) if len(cx) else np.nan,
            "cancelled_share_switch_helps_pct": round(100 * cx.moved.sum() / cx_pax, 1) if len(cx) else 0.0,
            "receiving": pd.DataFrame(rows).groupby("to_airport").pax.sum().to_dict() if rows else {}}

def main():
    cfg = load_config()
    res = []
    sims = run_scenarios(cfg)
    for factor in cfg["h3"]["transfer_factor_grid"]:
        cfg["h3"]["transfer_factor"] = factor
        for (name, dur), (r, aps, start, end) in sims.items():
            for anyc in (False, True):
                for cxl in (False, True):
                    m = switching(r, aps, start, cfg, anyc, cancel_rate=cfg["h3"]["cancel_rate_obs"] if cxl else None)
                    res.append({"scenario": name, "duration_min": dur, "rebooking": "any carrier" if anyc else "same carrier",
                                "cancellations": "observed Jan 11 rate" if cxl else "none",
                                "transfer_time_factor": factor, **m})
    df = pd.DataFrame(res)
    df.to_csv(p("outputs", "tables", "h3_switching_model.csv"), index=False)
    pd.set_option("display.width", 250)
    k = df[(df.transfer_time_factor == 1.0)]
    print(k.pivot_table(index=["duration_min", "scenario"], columns=["cancellations", "rebooking"],
                        values=["share_pct", "cancelled_share_switch_helps_pct"]).round(1).to_string())

if __name__ == "__main__":
    main()
