"""Compare observed and simulated event-day backlog curves.

Nothing here is calibrated on the event: mu comes from comparison days, lambda(t) from the
event-day SCHEDULE (exogenous demand), and the suspension window from the FAA statement.
The 'operated' demand variant uses which flights were later cancelled - a mild use of event
outcomes that is disclosed; 'all_scheduled' avoids it.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import load_config, p


def main(cfg: dict) -> None:
    ev = cfg["dates"]["event"]
    obs = pd.read_csv(p(cfg["data"]["processed_dir"], "backlog_minute.csv.gz"), parse_dates=["t"])
    obs = obs[obs.day == ev]
    sim = pd.read_csv(p(cfg["data"]["processed_dir"], "sim_series_base.csv.gz"), parse_dates=["t"])
    sc = pd.read_csv(p("outputs", "tables", "sim_scenarios.csv"))
    rec = pd.read_csv(p("outputs", "tables", "recovery_observed.csv")).set_index("airport")
    rows = []
    for ap in cfg["airports"]:
        o = obs[obs.airport == ap].set_index("t")["backlog_gate"]
        win = (o.index >= pd.Timestamp(f"{ev} 05:00")) & (o.index < pd.Timestamp(f"{ev} 23:59"))
        rows.append({"airport": ap, "source": "observed (BTS gate backlog)", "demand": "operated",
                     "peak": int(o.max()), "peak_time": o.idxmax().strftime("%H:%M"),
                     "area_flight_hours": round(o.sum() / 60, 1),
                     "recovery_h_after_09:00": rec.loc[ap, "hours_after_09:00_restoration"],
                     "rmse_vs_observed_05_24": 0.0})
        for (model, demand), s in sim[(sim.airport == ap)].groupby(["model", "demand"]):
            s = s.set_index("t")["mean"].reindex(o.index)
            r = sc[(sc.airport == ap) & (sc.model == model) & (sc.demand == demand) & sc.base_case]
            rows.append({"airport": ap, "source": model, "demand": demand,
                         "peak": round(s.max(), 1), "peak_time": s.idxmax().strftime("%H:%M"),
                         "area_flight_hours": round(s.sum() / 60, 1),
                         "recovery_h_after_09:00": r["recovery_h_after_restore_median"].iloc[0] if len(r) else np.nan,
                         "rmse_vs_observed_05_24": round(float(np.sqrt(((s[win] - o[win]) ** 2).mean())), 2)})
    cmp_ = pd.DataFrame(rows)
    cmp_.to_csv(p("outputs", "tables", "observed_vs_simulated.csv"), index=False)

    # sensitivity: how far can the parameter grid move the simulated peak and area?
    g = sc[(sc.demand == "operated")]
    sens = g.groupby(["airport", "model"]).agg(
        peak_min=("peak_mean_curve", "min"), peak_max=("peak_mean_curve", "max"),
        area_min=("area_fh_median", "min"), area_max=("area_fh_median", "max"),
        recovery_min=("recovery_h_after_restore_median", "min"),
        recovery_max=("recovery_h_after_restore_median", "max")).round(2).reset_index()
    sens.to_csv(p("outputs", "tables", "sim_sensitivity_range.csv"), index=False)
    by_start = g.groupby(["airport", "model", "start"])["peak_mean_curve"].mean().unstack().round(1)
    by_start.to_csv(p("outputs", "tables", "sim_peak_by_start_time.csv"))
    # ---- explanatory evidence for the gap: post-restoration throughput and delay causes ----
    rates = pd.read_csv(p("outputs", "tables", "rate_estimates.csv")).set_index("airport")
    obs_all = pd.read_csv(p(cfg["data"]["processed_dir"], "backlog_minute.csv.gz"), parse_dates=["t"])
    thr = []
    for ap in cfg["airports"]:
        o = obs_all[(obs_all.airport == ap) & (obs_all.day == ev)].set_index("t")
        mu = rates.loc[ap, "mu_rolling60_max"]
        for h in range(9, 24):
            seg = o.loc[pd.Timestamp(f"{ev} {h:02d}:00"):pd.Timestamp(f"{ev} {h:02d}:59")]
            thr.append({"airport": ap, "hour": h, "gate_departures": int(seg.cum_gate_dep.iloc[-1] - seg.cum_gate_dep.iloc[0]),
                        "mean_backlog": round(seg.backlog_gate.mean(), 1), "mu_assumed": mu})
    thr = pd.DataFrame(thr)
    thr["utilisation_of_mu"] = (thr.gate_departures / thr.mu_assumed).round(2)
    thr.to_csv(p("outputs", "tables", "post_restoration_throughput.csv"), index=False)

    dmv = pd.read_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"),
                      parse_dates=["FlightDate", "sched_dep"], low_memory=False)
    d = dmv[(dmv.direction == "departure") & (dmv.Cancelled == 0)].copy()
    comp = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
    base_days = comp.loc[comp.selected, "FlightDate"]
    d["period"] = np.select([d.FlightDate.eq(pd.Timestamp(ev)) & (d.sched_dep.dt.hour < 12),
                             d.FlightDate.eq(pd.Timestamp(ev)) & (d.sched_dep.dt.hour >= 12),
                             d.FlightDate.isin(base_days)], ["event_sched_before_12", "event_sched_12_on", "comparison_days"], "other")
    causes = ["CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]
    cz = d[d.period != "other"].groupby(["Origin", "period"])[causes].sum()
    share = cz.div(cz.sum(axis=1), axis=0).round(3).add_suffix("_share")
    share["cause_minutes_total"] = cz.sum(axis=1)
    share.reset_index().to_csv(p("outputs", "tables", "delay_cause_shares.csv"), index=False)
    print(share.to_string())
    print(thr.pivot(index="hour", columns="airport", values="utilisation_of_mu").to_string())

    pd.set_option("display.width", 220)
    print(cmp_.to_string(index=False))
    print(sens.to_string(index=False))
    print(by_start)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
