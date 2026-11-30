"""H3 - did passengers switch airports? Tests with TSA checkpoint counts (observed, hourly).
Control: each airport's share of national TSA throughput on the same day removes the
national day-of-week / holiday-week effect (a difference-in-differences on shares)."""
import pandas as pd, numpy as np
from common import p, load_config
from tsa_throughput import load

def main():
    cfg = load_config()
    scr = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"))
    base_days = pd.to_datetime(scr.loc[scr.selected, "FlightDate"])
    ev, nxt = pd.Timestamp("2023-01-11"), pd.Timestamp("2023-01-12")
    wed = pd.to_datetime(["2023-01-04", "2023-01-18", "2023-01-25"])   # same-weekday sensitivity
    a = load(all_airports=True)
    nat = a.groupby("date").pax.sum()
    dmv = a[a.airport.isin(["DCA", "IAD", "BWI"])]
    day = dmv.groupby(["date", "airport"]).pax.sum().unstack()
    share = day.div(nat, axis=0)
    rows = []
    for bname, bd in [("comparison days", base_days), ("Wednesdays", wed)]:
        for d in [ev, nxt]:
            for apt in ["DCA", "IAD", "BWI"]:
                s = share.loc[bd, apt]
                exp = s.mean() * nat[d]
                sd_pax = s.std(ddof=1) * nat[d]
                obs = day.loc[d, apt]
                rows.append({"baseline": bname, "date": d.date(), "airport": apt, "screened_observed": int(obs),
                             "expected_from_national_share": round(exp), "excess_screened": round(obs - exp),
                             "pct_vs_expected": round(100 * (obs / exp - 1), 1), "z": round((obs - exp) / sd_pax, 2),
                             "min_detectable_excess_2sd": round(2 * sd_pax)})
    out = pd.DataFrame(rows)
    # DCA share of DMV screening (direct switching indicator)
    dshare = day["DCA"] / day.sum(axis=1)
    sw = pd.DataFrame({"date": [ev.date(), nxt.date()],
                       "dca_share_of_dmv_pct": [round(100 * dshare[ev], 1), round(100 * dshare[nxt], 1)],
                       "baseline_mean_pct": round(100 * dshare[base_days].mean(), 1),
                       "baseline_sd_pct": round(100 * dshare[base_days].std(ddof=1), 2)})
    sw["z"] = ((sw.dca_share_of_dmv_pct - sw.baseline_mean_pct) / sw.baseline_sd_pct).round(2)
    # hourly profile on the event day (counts are local time) vs comparison-day mean, scaled by national ratio
    hr = dmv.groupby(["date", "airport", "hour"]).pax.sum()
    k = nat[ev] / nat[base_days].mean()
    prof = []
    for apt in ["DCA", "IAD", "BWI"]:
        b = hr.loc[base_days, apt].groupby("hour").mean() * k
        e = hr.loc[ev, apt].reindex(range(24), fill_value=0)
        for h in range(24):
            prof.append({"airport": apt, "hour": h, "event": int(e[h]), "baseline_scaled": round(b.get(h, 0), 1)})
    prof = pd.DataFrame(prof)
    out.to_csv(p("outputs", "tables", "h3_tsa_event_vs_expected.csv"), index=False)
    sw.to_csv(p("outputs", "tables", "h3_dca_share_of_dmv.csv"), index=False)
    prof.to_csv(p("outputs", "tables", "h3_tsa_hourly_jan11.csv"), index=False)
    print(out.to_string()); print(sw.to_string())
    for apt in ["DCA", "IAD", "BWI"]:
        q = prof[prof.airport == apt]
        f = lambda h0, h1: (q[(q.hour >= h0) & (q.hour < h1)].event.sum(), round(q[(q.hour >= h0) & (q.hour < h1)].baseline_scaled.sum()))
        print(apt, "04-07", f(4, 7), "07-10", f(7, 10), "10-13", f(10, 13), "13-24", f(13, 24))

if __name__ == "__main__":
    main()

def placebo():
    """Rank the event day among all ordinary weekdays: same statistic, leave-one-out baseline."""
    scr = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"))
    base = pd.to_datetime(scr.loc[scr.selected, "FlightDate"])
    a = load(all_airports=True)
    nat = a.groupby("date").pax.sum()
    day = a[a.airport.isin(["DCA", "IAD", "BWI"])].groupby(["date", "airport"]).pax.sum().unstack()
    sh = day.div(nat, axis=0); sh["DCA_of_DMV"] = day.DCA / day.sum(axis=1)
    days = [d for d in sh.index if d.dayofweek < 5 and d.strftime("%Y-%m-%d") not in
            ("2023-01-02", "2023-01-16", "2023-01-13") and pd.Timestamp("2023-01-03") <= d <= pd.Timestamp("2023-01-27")]
    rows = []
    for d in days:
        b = [x for x in base if x != d]
        for c in ["DCA", "IAD", "BWI", "DCA_of_DMV"]:
            rows.append({"date": d.date(), "measure": c, "z": (sh.loc[d, c] - sh.loc[b, c].mean()) / sh.loc[b, c].std(ddof=1)})
    r = pd.DataFrame(rows)
    r["rank_desc"] = r.groupby("measure").z.rank(ascending=False).astype(int)
    r["n_days"] = r.groupby("measure").z.transform("size")
    r["z"] = r.z.round(2)
    r.to_csv(p("outputs", "tables", "h3_placebo_days.csv"), index=False)
    print(r[r.date.astype(str).isin(["2023-01-11", "2023-01-12"])].to_string())
    print(r.pivot(index="date", columns="measure", values="z").to_string())

def ordinary_days(index):
    return [d for d in index if d.dayofweek < 5 and pd.Timestamp("2023-01-03") <= d <= pd.Timestamp("2023-01-27")
            and d.strftime("%Y-%m-%d") not in ("2023-01-16", "2023-01-13")]  # MLK; BWI checkpoint B reported 0 on Jan 13 (data gap)

def timing_and_bound():
    """(a) share of each airport's day screened 07-10 local (ground-stop window): event rank among
    ordinary weekdays; (b) bound on DCA->IAD/BWI switching from the empirical day-to-day SD of
    DCA's share of DMV screening (placebo SD, more honest than the 5-day baseline SD)."""
    d = load()
    tot = d.groupby(["airport", "date"]).pax.sum()
    w = (d[(d.hour >= 7) & (d.hour < 10)].groupby(["airport", "date"]).pax.sum() / tot).unstack(0)
    days = ordinary_days(w.index)
    ev = pd.Timestamp("2023-01-11")
    rows = []
    for apt in ["DCA", "IAD", "BWI"]:
        s = w.loc[days, apt]
        oth = s.drop(ev)
        rows.append({"airport": apt, "share_07_10_event_pct": round(100 * s[ev], 1),
                     "ordinary_days_mean_pct": round(100 * oth.mean(), 1), "ordinary_min_pct": round(100 * oth.min(), 1),
                     "ordinary_max_pct": round(100 * oth.max(), 1), "event_rank_lowest": int((s <= s[ev]).sum()),
                     "n_days": len(s), "deferred_screenings_est": round((oth.mean() - s[ev]) * tot[(apt, ev)])})
    t = pd.DataFrame(rows)
    day = tot.unstack(0)
    sh = (day.DCA / day.sum(axis=1)).loc[days]
    sd_emp = sh.drop([ev, pd.Timestamp("2023-01-12")]).std(ddof=1)
    dmv_ev = day.loc[ev].sum()
    obs_shift = (sh.drop([ev, pd.Timestamp("2023-01-12")]).mean() - sh[ev]) * dmv_ev
    b = pd.DataFrame([{"dca_share_event_pct": round(100 * sh[ev], 2),
                       "dca_share_ordinary_mean_pct": round(100 * sh.drop([ev, pd.Timestamp('2023-01-12')]).mean(), 2),
                       "empirical_sd_pp": round(100 * sd_emp, 2), "dmv_screened_event": int(dmv_ev),
                       "point_estimate_pax_moved_from_DCA": round(obs_shift),
                       "upper_bound_95_pax": round(obs_shift + 1.96 * sd_emp * dmv_ev)}])
    t.to_csv(p("outputs", "tables", "h3_screening_timing.csv"), index=False)
    b.to_csv(p("outputs", "tables", "h3_switching_bound.csv"), index=False)
    print(t.to_string()); print(b.to_string())

if __name__ == "__main__":
    placebo(); timing_and_bound()
