"""Aircraft-rotation queuing network: each DMV departure needs (1) a departure slot from the
airport server and (2) its aircraft, which arrives as the OUTPUT of another queue in the national
network (the inbound leg). This is the open-network idea of Winston Sec. 20.10 - departures from
one node are arrivals to the next - applied to the aircraft flow rather than to passengers.

Linking: same Tail_Number, inbound Dest == outbound Origin, latest inbound scheduled to arrive
before the outbound's scheduled departure (within 24 h). Inbound arrival clocks are local to the
DMV airport (ET). An inbound whose CRSArrTime < CRSDepTime is taken to arrive the next day.

ready_time = max(sched_dep, inbound_actual_arrival + MTT)   (MTT = minimum turn time, config)
             = sched_dep when there is no linked inbound, or the inbound was cancelled/diverted
             (aircraft swap or overnight aircraft; flagged).

Deterministic replay of each airport-day, FCFS by ready time, one effective server with capacity
mu (comparison-day estimate), no departures inside the suspension window:
  M0 schedule-only     ready = sched_dep              (the single-queue view of earlier sections)
  M1 aircraft-coupled  ready = ready_time above       (adds the network dependency)
M1 uses OBSERVED inbound arrival times, i.e. it treats the rest of the national network as an
exogenous input. It is a conditional replay, not an independent forecast of the event.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import clock_to_minutes, hhmm_to_minutes, load_config, p
from reconstruct_backlog import backlog_curve, day_grid


def inbound_arrivals(nat: pd.DataFrame, airports: list[str]) -> pd.DataFrame:
    a = nat[nat.Dest.isin(airports) & nat.Tail_Number.notna()].copy()
    a["FlightDate"] = pd.to_datetime(a.FlightDate)
    arr = hhmm_to_minutes(a.CRSArrTime).to_numpy()
    dep = hhmm_to_minutes(a.CRSDepTime).to_numpy()
    roll = (arr < dep).astype(int)                                   # arrives after local midnight
    a["sched_arr"] = a.FlightDate + pd.to_timedelta(roll, "D") + pd.to_timedelta(arr, "m")
    a["act_arr"] = a.sched_arr + pd.to_timedelta(pd.to_numeric(a.ArrDelay, errors="coerce"), "m")
    a["in_ok"] = (a.Cancelled.fillna(0) == 0) & (a.Diverted.fillna(0) == 0) & a.act_arr.notna()
    return a[["Tail_Number", "Dest", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin",
              "sched_arr", "act_arr", "ArrDelay", "in_ok"]].rename(columns={"Origin": "in_origin"})


def link_inbound(dep: pd.DataFrame, arr: pd.DataFrame) -> pd.DataFrame:
    d = dep[dep.Tail_Number.notna()].sort_values("sched_dep")
    a = arr.sort_values("sched_arr")
    m = pd.merge_asof(d, a, left_on="sched_dep", right_on="sched_arr",
                      left_by=["Tail_Number", "Origin"], right_by=["Tail_Number", "Dest"],
                      direction="backward", tolerance=pd.Timedelta(hours=24), suffixes=("", "_in"))
    out = dep.merge(m[["row_id", "sched_arr", "act_arr", "ArrDelay", "in_ok", "in_origin"]], on="row_id", how="left")
    out["sched_turn_min"] = (out.sched_dep - out.sched_arr).dt.total_seconds() / 60
    return out


def ready_times(d: pd.DataFrame, mtt: float) -> pd.Series:
    linked = d.in_ok.fillna(False).astype(bool)
    r = d.act_arr + pd.Timedelta(minutes=mtt)
    return d.sched_dep.where(~linked, np.maximum(d.sched_dep, r))


def replay(ready: pd.Series, mu_per_hr: float, stop: tuple[pd.Timestamp, pd.Timestamp] | None) -> pd.Series:
    """Deterministic FCFS single server; service spacing 60/mu minutes; closed during stop."""
    gap = pd.Timedelta(minutes=60.0 / mu_per_hr)
    order = ready.sort_values().index
    out = pd.Series(pd.NaT, index=ready.index, dtype="datetime64[ns]")
    free = pd.Timestamp.min
    for i in order:
        t = max(ready[i], free)
        if stop is not None and stop[0] <= t < stop[1]:
            t = stop[1]
        out[i] = t
        free = t + gap
    return out


def main(cfg: dict) -> None:
    aps, ev = cfg["airports"], cfg["dates"]["event"]
    net = cfg.get("network", {"mtt_minutes": 30, "mtt_grid": [20, 30, 45]})
    nat = pd.read_csv(p(cfg["data"]["processed_dir"], "nationwide_slim_2023_01.csv.gz"),
                      dtype={"Tail_Number": "string"}, low_memory=False)
    dmv = pd.read_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"),
                      parse_dates=["FlightDate", "sched_dep", "gate_dep"], dtype={"Tail_Number": "string"}, low_memory=False)
    dep = dmv[(dmv.direction == "departure") & (dmv.Cancelled == 0)].copy().reset_index(drop=True)
    dep["row_id"] = np.arange(len(dep))
    comp = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
    base_days = comp.loc[comp.selected, "FlightDate"].dt.strftime("%Y-%m-%d").tolist()
    rates = pd.read_csv(p("outputs", "tables", "rate_estimates.csv")).set_index("airport")

    linked = link_inbound(dep, inbound_arrivals(nat, aps))
    linked["link_status"] = np.select(
        [linked.Tail_Number.isna(), linked.sched_arr.isna(), ~linked.in_ok.fillna(False).astype(bool)],
        ["no_tail", "no_inbound_found(first_flight_or_untracked)", "inbound_cancelled_or_diverted"], "linked")
    mtt = net["mtt_minutes"]
    linked["ready"] = ready_times(linked, mtt)
    linked["inbound_wait_min"] = (linked.ready - linked.sched_dep).dt.total_seconds() / 60
    linked["dep_delay_pos"] = linked.positive_dep_delay
    linked["delay_explained_by_inbound_min"] = np.minimum(linked.inbound_wait_min, linked.dep_delay_pos)

    # ---- link coverage and delay decomposition ----
    days = base_days + [ev]
    linked["day"] = linked.FlightDate.dt.strftime("%Y-%m-%d")
    sub = linked[linked.day.isin(days)].copy()
    sub["role"] = np.where(sub.day == ev, "event", "comparison")
    cov = sub.groupby(["Origin", "role", "link_status"]).size().unstack(fill_value=0)
    cov.to_csv(p("outputs", "tables", "network_link_coverage.csv"))
    sub["half"] = np.where(sub.sched_dep.dt.hour < 12, "sched_before_12", "sched_12_on")
    dec = sub.groupby(["Origin", "role", "half"]).agg(
        flights=("row_id", "size"),
        total_pos_delay_min=("dep_delay_pos", "sum"),
        explained_by_inbound_min=("delay_explained_by_inbound_min", "sum"),
        share_flights_waiting_on_inbound=("inbound_wait_min", lambda x: (x > 0).mean()))
    dec["share_delay_explained_by_inbound"] = (dec.explained_by_inbound_min / dec.total_pos_delay_min).round(3)
    dec.loc[:, ["total_pos_delay_min", "explained_by_inbound_min"]] = dec[["total_pos_delay_min", "explained_by_inbound_min"]].round(0)
    dec["share_flights_waiting_on_inbound"] = dec.share_flights_waiting_on_inbound.round(3)
    # comparison-day rows are summed over all comparison days
    dec.to_csv(p("outputs", "tables", "network_delay_decomposition.csv"))

    # ---- replay: M0 vs M1, event day and comparison days ----
    dis = cfg["disruption"]
    H = cfg["analysis"]["horizon_end_hours"]
    rule = cfg["recovery_rule"]
    rows, curves = [], []
    for ap in aps:
        mu = float(rates.loc[ap, "mu_rolling60_max"])
        for day in days:
            d = linked[(linked.Origin == ap) & (linked.day == day)].set_index("row_id")
            grid = day_grid(day, H)
            stop = ((pd.Timestamp(f"{day} {dis['base_start']}"), pd.Timestamp(f"{day} {dis['base_end']}"))
                    if day == ev else None)
            obs = backlog_curve(d.sched_dep, d.gate_dep, grid)
            res = {"observed": obs}
            for name, m_val in [("M0 schedule-only", None)] + [(f"M1 aircraft-coupled MTT={x}", x) for x in net["mtt_grid"]]:
                rd = d.sched_dep if m_val is None else ready_times(d, m_val)
                res[name] = backlog_curve(d.sched_dep, replay(rd, mu, stop), grid)
            for name, c in res.items():
                win = (grid >= pd.Timestamp(f"{day} 05:00")) & (grid < pd.Timestamp(f"{day} 23:59"))
                rows.append({"airport": ap, "day": day, "role": "event" if day == ev else "comparison", "model": name,
                             "peak": int(c.max()), "peak_time": grid[int(c.argmax())].strftime("%H:%M"),
                             "area_flight_hours": round(c.sum() / 60, 1),
                             "rmse_vs_observed_05_24": round(float(np.sqrt(((c[win] - obs[win]) ** 2).mean())), 2)})
                if day == ev:
                    curves.append(pd.DataFrame({"airport": ap, "model": name, "t": grid, "backlog": c}))
    rep = pd.DataFrame(rows)
    rep.to_csv(p("outputs", "tables", "network_replay_all_days.csv"), index=False)
    cur = pd.concat(curves)
    cur.to_csv(p(cfg["data"]["processed_dir"], "network_replay_event_curves.csv.gz"), index=False)

    # recovery hours after restoration, same rule as the observed analysis (baseline envelope)
    restore = pd.Timestamp(f"{ev} {dis['base_end']}")
    rec = []
    for ap in aps:
        env = pd.read_csv(p(cfg["data"]["processed_dir"], f"envelope_{ap}.csv"), parse_dates=["t"]).set_index("t")
        lim = env.base_mean + np.maximum(rule["k_sd"] * env.base_sd, rule["floor_flights"])
        for model, g in cur[cur.airport == ap].groupby("model"):
            s = g.set_index("t").backlog.reindex(lim.index)
            ok = (s <= lim) & (s.index >= max(s.idxmax(), restore))
            run = ok.astype(int).groupby((~ok).cumsum()).cumsum()
            hit = run[run >= rule["hold_minutes"]]
            hrs = round(((hit.index[0] - pd.Timedelta(minutes=rule["hold_minutes"] - 1)) - restore).total_seconds() / 3600, 2) if len(hit) else np.nan
            rec.append({"airport": ap, "model": model, "recovery_h_after_restore": hrs})
    ev_tab = rep[rep.role == "event"].merge(pd.DataFrame(rec), on=["airport", "model"])
    ev_tab.to_csv(p("outputs", "tables", "network_replay_event.csv"), index=False)
    cmp_tab = rep[rep.role == "comparison"].groupby(["airport", "model"])[["peak", "area_flight_hours", "rmse_vs_observed_05_24"]].mean().round(2)
    cmp_tab.to_csv(p("outputs", "tables", "network_replay_comparison_days_mean.csv"))
    pd.set_option("display.width", 220)
    print(cov); print(dec); print(ev_tab.to_string(index=False)); print(cmp_tab)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
