"""Reconstruct observed departure backlogs from flight-level intervals.

    B(t) = #{operated flights with sched_dep <= t < completion}

completion = gate_dep (primary) or wheels_off (secondary, includes normal taxi-out).
Each flight contributes only its own interval, so an early departure (completion < sched)
contributes nothing and can never offset another flight's lateness.
Cancelled flights are excluded from B(t) and reported separately by scheduled time;
this understates unmet scheduled demand because cancellation decision times are not in BTS.
B(t) is a SCHEDULE backlog (flights past their scheduled time but not yet pushed back),
not an observed physical runway queue.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import clock_to_minutes, load_config, p


def backlog_curve(sched: pd.Series, done: pd.Series, grid: pd.DatetimeIndex) -> np.ndarray:
    """Count of intervals [sched, done) covering each grid instant."""
    s = sched.to_numpy(dtype="datetime64[ns]")
    e = done.to_numpy(dtype="datetime64[ns]")
    ok = ~(np.isnat(s) | np.isnat(e)) & (e > s)          # early/on-time flights add nothing
    s, e = np.sort(s[ok]), np.sort(e[ok])
    g = grid.to_numpy(dtype="datetime64[ns]")
    return np.searchsorted(s, g, side="right") - np.searchsorted(e, g, side="right")


def cumulative_count(times: pd.Series, grid: pd.DatetimeIndex) -> np.ndarray:
    t = np.sort(times.dropna().to_numpy(dtype="datetime64[ns]"))
    return np.searchsorted(t, grid.to_numpy(dtype="datetime64[ns]"), side="right")


def day_grid(day, horizon_h: int, step_min: int = 1) -> pd.DatetimeIndex:
    start = pd.Timestamp(day)
    return pd.date_range(start, start + pd.Timedelta(hours=horizon_h), freq=f"{step_min}min", inclusive="left")


def select_comparison_days(dep: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Transparent, data-driven screen. Weather was not checked against external records."""
    sc, dates = cfg["comparison_screen"], cfg["dates"]
    daily = dep.groupby(["FlightDate", "Origin"]).agg(
        dow=("DayOfWeek", "first"), cancel_rate=("Cancelled", "mean"),
        mean_delay=("dep_delay_used", "mean")).reset_index()
    wide = daily.groupby("FlightDate").agg(dow=("dow", "first"), max_cancel_rate=("cancel_rate", "max"),
                                           max_mean_delay=("mean_delay", "max")).reset_index()
    lo, hi = pd.Timestamp(dates["exclude_window"][0]), pd.Timestamp(dates["exclude_window"][1])
    hol = pd.to_datetime(dates["holidays"])
    reasons = []
    for _, r in wide.iterrows():
        why = []
        if r.dow not in sc["weekdays"]: why.append("weekday")
        if r.FlightDate in hol: why.append("holiday")
        if lo <= r.FlightDate <= hi: why.append("event_window")
        if r.max_cancel_rate > sc["max_cancel_rate"]: why.append("cancellations")
        if r.max_mean_delay > sc["max_mean_dep_delay_min"]: why.append("delay")
        reasons.append(";".join(why))
    wide["excluded_because"] = reasons
    wide["selected"] = wide["excluded_because"].eq("")
    # keep the days closest to the event if more pass than max_days
    ev = pd.Timestamp(dates["event"])
    sel = wide[wide.selected].assign(dist=lambda x: (x.FlightDate - ev).abs()).nsmallest(sc["max_days"], "dist")
    wide["selected"] = wide["FlightDate"].isin(sel["FlightDate"])
    wide.loc[wide.excluded_because.eq("") & ~wide.selected, "excluded_because"] = "beyond_max_days"
    return wide


def airport_day_metrics(d: pd.DataFrame, curve: np.ndarray, grid, step_min: int) -> dict:
    op = d[d.Cancelled == 0]
    pos = op["positive_dep_delay"]
    pos = pos[pos > 0]
    i = int(np.argmax(curve))
    return {
        "scheduled": len(d), "operated": len(op), "cancelled": int(d.Cancelled.sum()),
        "diverted": int(d.Diverted.sum()),
        "cancel_pct": round(100 * d.Cancelled.mean(), 2),
        "mean_dep_delay_min": round(op.dep_delay_used.mean(), 1),
        "mean_pos_delay_min": round(pos.mean(), 1) if len(pos) else 0.0,
        "median_pos_delay_min": round(pos.median(), 1) if len(pos) else 0.0,
        "p95_pos_delay_min": round(pos.quantile(0.95), 1) if len(pos) else 0.0,
        "share_delayed_15_pct": round(100 * (op.dep_delay_used >= 15).mean(), 1),
        "mean_taxi_out_min": round(op.TaxiOut.mean(), 1),
        "peak_backlog": int(curve[i]), "peak_backlog_time": grid[i].strftime("%H:%M"),
        "backlog_area_flight_hours": round(curve.sum() * step_min / 60, 1),
    }


def recovery_time(ev: pd.Series, base_mean: pd.Series, base_sd: pd.Series, rule: dict,
                  restore: pd.Timestamp) -> tuple[pd.Timestamp | None, float]:
    """First instant after the event peak (and after restoration) from which the event backlog
    stays within the baseline envelope for `hold_minutes`."""
    env = base_mean + np.maximum(rule["k_sd"] * base_sd, rule["floor_flights"])
    ok = (ev.values <= env.values)
    start = max(ev.idxmax(), restore)
    hold = rule["hold_minutes"]
    idx = ev.index
    ok_s = pd.Series(ok, index=idx)
    run = ok_s.astype(int).groupby((~ok_s).cumsum()).cumsum()       # length of current ok-run (minutes)
    cand = run[(run >= hold) & (idx >= start + pd.Timedelta(minutes=hold - 1))]
    if cand.empty:
        return None, np.nan
    t_rec = cand.index[0] - pd.Timedelta(minutes=hold - 1)
    return t_rec, round((t_rec - restore).total_seconds() / 3600, 2)


def main(cfg: dict) -> None:
    dmv = pd.read_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"),
                      parse_dates=["FlightDate", "sched_dep", "gate_dep", "wheels_off"], low_memory=False)
    dep = dmv[dmv.direction == "departure"].copy()
    comp = select_comparison_days(dep, cfg)
    comp.to_csv(p("outputs", "tables", "comparison_day_screen.csv"), index=False)
    base_days = comp.loc[comp.selected, "FlightDate"].dt.strftime("%Y-%m-%d").tolist()
    dts = cfg["dates"]
    focus = [dts["pre_event"], dts["event"], *dts["recovery"]]
    days = sorted(set(focus) | set(base_days))
    H, B = cfg["analysis"]["horizon_end_hours"], cfg["analysis"]["bin_minutes"]

    curves, metrics = [], []
    for ap in cfg["airports"]:
        for day in days:
            d = dep[(dep.Origin == ap) & (dep.FlightDate == pd.Timestamp(day))]
            op = d[d.Cancelled == 0]
            grid = day_grid(day, H)
            cg = backlog_curve(op.sched_dep, op.gate_dep, grid)
            cw = backlog_curve(op.sched_dep, op.wheels_off, grid)
            c = pd.DataFrame({"airport": ap, "day": day, "t": grid,
                              "minute_of_day": np.arange(len(grid)),
                              "backlog_gate": cg, "backlog_wheels": cw,
                              "cum_sched_operated": cumulative_count(op.sched_dep, grid),
                              "cum_gate_dep": cumulative_count(op.gate_dep, grid),
                              "cum_wheels_off": cumulative_count(op.wheels_off, grid),
                              "cum_cancelled_by_sched": cumulative_count(d.loc[d.Cancelled == 1, "sched_dep"], grid)})
            curves.append(c)
            m = {"airport": ap, "day": day,
                 "role": "event" if day == dts["event"] else "pre_event" if day == dts["pre_event"]
                 else "recovery" if day in dts["recovery"] else "comparison"}
            m.update(airport_day_metrics(d, cg, grid, 1))
            m["peak_wheels_backlog"] = int(cw.max())
            metrics.append(m)
    cur = pd.concat(curves, ignore_index=True)
    cur.to_csv(p(cfg["data"]["processed_dir"], "backlog_minute.csv.gz"), index=False)

    # 15-minute and hourly summaries (mean and max of the minute-level curve; counts per bin)
    for label, freq in [("15min", f"{B}min"), ("hourly", "60min")]:
        g = cur.set_index("t").groupby(["airport", "day"]).resample(freq).agg(
            backlog_gate_mean=("backlog_gate", "mean"), backlog_gate_max=("backlog_gate", "max"),
            backlog_wheels_mean=("backlog_wheels", "mean"),
            sched_operated_cum=("cum_sched_operated", "last"), gate_dep_cum=("cum_gate_dep", "last"),
            wheels_off_cum=("cum_wheels_off", "last"), cancelled_cum=("cum_cancelled_by_sched", "last")).reset_index()
        for c in ["sched_operated", "gate_dep", "wheels_off", "cancelled"]:
            g[f"{c}_in_bin"] = g.groupby(["airport", "day"])[f"{c}_cum"].diff().fillna(g[f"{c}_cum"])
        num = g.select_dtypes("number").columns
        g[num] = g[num].round(2)
        g.to_csv(p("outputs", "tables", f"backlog_{label}.csv"), index=False)

    # Baseline envelope and recovery
    restore = pd.Timestamp(f"{dts['event']} {cfg['disruption']['base_end']}")
    met = pd.DataFrame(metrics)
    rec_rows = []
    for ap in cfg["airports"]:
        b = cur[(cur.airport == ap) & cur.day.isin(base_days)].pivot(index="minute_of_day", columns="day",
                                                                       values="backlog_gate")
        ev = cur[(cur.airport == ap) & (cur.day == dts["event"])].set_index("t")["backlog_gate"]
        bm = pd.Series(b.mean(axis=1).values, index=ev.index)
        bs = pd.Series(b.std(axis=1, ddof=1).values, index=ev.index)
        t_rec, hrs = recovery_time(ev, bm, bs, cfg["recovery_rule"], restore)
        rec_rows.append({"airport": ap, "event_peak_backlog": int(ev.max()),
                         "event_peak_time": ev.idxmax().strftime("%H:%M"),
                         "baseline_peak_backlog_mean": round(b.max().mean(), 1),
                         "recovered_at": t_rec.strftime("%Y-%m-%d %H:%M") if t_rec is not None else "not within horizon",
                         "hours_after_09:00_restoration": hrs})
        env = pd.DataFrame({"airport": ap, "t": ev.index, "event": ev.values, "base_mean": bm.values, "base_sd": bs.values})
        env.to_csv(p(cfg["data"]["processed_dir"], f"envelope_{ap}.csv"), index=False)
    rec = pd.DataFrame(rec_rows)
    rec.to_csv(p("outputs", "tables", "recovery_observed.csv"), index=False)

    # Event vs baseline differences
    base_mean = met[met.role == "comparison"].groupby("airport").mean(numeric_only=True)
    diff_cols = ["scheduled", "cancelled", "cancel_pct", "mean_pos_delay_min", "p95_pos_delay_min",
                 "share_delayed_15_pct", "mean_taxi_out_min", "peak_backlog", "backlog_area_flight_hours"]
    rows = []
    for ap in cfg["airports"]:
        e = met[(met.airport == ap) & (met.role == "event")].iloc[0]
        for c in diff_cols:
            rows.append({"airport": ap, "metric": c, "event": e[c], "baseline_mean": round(base_mean.loc[ap, c], 2),
                         "difference": round(e[c] - base_mean.loc[ap, c], 2)})
    pd.DataFrame(rows).to_csv(p("outputs", "tables", "event_vs_baseline.csv"), index=False)
    met.to_csv(p("outputs", "tables", "airport_day_metrics.csv"), index=False)
    print("comparison days:", base_days)
    print(met[met.role != "comparison"].to_string(index=False))
    print(rec.to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
