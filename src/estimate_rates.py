"""Estimate demand (lambda) and effective service capacity (mu), test the M/M/1 assumptions
(Winston Sec. 20.12), and tabulate Sec. 20.4 M/M/1 performance for each airport.

Customer      : a scheduled departure (reporting-carrier flight) at one airport.
Arrival time  : its scheduled departure time (CRSDepTime). This is scheduled DEMAND, not an
                observed stochastic arrival to a physical queue.
Service       : the airport's aggregate departure (push-back) process; completion = gate_dep.
One server    : an EFFECTIVE aggregate service process for the whole airport - not a claim
                that the airport has one runway or one resource.
mu            : identified only from COMPARISON days (never the event day). Observed throughput is
                demand-constrained, so every estimate is a LOWER bound on capacity; sensitivity
                multipliers are reported.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from scipy import stats

from common import clock_to_minutes, load_config, p
from mm1_analytics import allen_cunneen_g_g_1, fluid_clearance_hours, mm1_metrics


def load(cfg):
    dmv = pd.read_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"),
                      parse_dates=["FlightDate", "sched_dep", "gate_dep", "wheels_off"], low_memory=False)
    dep = dmv[dmv.direction == "departure"].copy()
    cur = pd.read_csv(p(cfg["data"]["processed_dir"], "backlog_minute.csv.gz"), parse_dates=["t"])
    comp = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
    base_days = comp.loc[comp.selected, "FlightDate"].dt.strftime("%Y-%m-%d").tolist()
    return dep, cur, base_days


def in_window(ts: pd.Series, start: str, end: str) -> pd.Series:
    m = ts.dt.hour * 60 + ts.dt.minute
    return (m >= clock_to_minutes(start)) & (m < clock_to_minutes(end))


def chi_square_exponential(x: np.ndarray, alpha: float = 0.05, k_max: int = 30) -> dict:
    """Winston Sec. 20.12 chi-square goodness-of-fit test for exponential times.
    lambda_hat = n / sum(t); k equiprobable classes with e_i >= 5, k <= 30; df = k - r - 1, r = 1."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x) & (x >= 0)]
    n = len(x)
    if n < 20 or x.sum() <= 0:
        return {"n": n, "decision": "insufficient data"}
    lam = n / x.sum()
    k = int(min(k_max, max(3, n // 5)))
    edges = stats.expon.ppf(np.linspace(0, 1, k + 1), scale=1 / lam)
    o, _ = np.histogram(x, bins=edges)
    e = np.full(k, n / k)
    chi2 = float(((o - e) ** 2 / e).sum())
    df = k - 1 - 1
    crit = float(stats.chi2.ppf(1 - alpha, df))
    return {"n": n, "lambda_hat_per_min": round(lam, 4), "k": k, "df": df, "chi2_obs": round(chi2, 1),
            "chi2_crit_0.05": round(crit, 2), "p_value": float(stats.chi2.sf(chi2, df)),
            "share_zero_gaps": round(float((x == 0).mean()), 3),
            "decision": "reject exponential" if chi2 > crit else "do not reject exponential"}


def scv(x) -> float:
    x = np.asarray(x, float)
    return float(x.var() / x.mean() ** 2) if len(x) > 1 and x.mean() > 0 else np.nan


def capacity_candidates(cur: pd.DataFrame, ap: str, days: list[str], cfg: dict) -> dict:
    a = cfg["analysis"]
    s0, s1 = clock_to_minutes(a["ops_start"]), clock_to_minutes(a["ops_end"])
    roll, hourly, busy = [], [], []
    for d in days:
        c = cur[(cur.airport == ap) & (cur.day == d)].sort_values("t")
        cum = c.cum_gate_dep.to_numpy()
        r = cum[60:] - cum[:-60]
        mins = c.minute_of_day.to_numpy()[:-60]
        roll.append(r[(mins >= s0) & (mins + 60 <= s1)].max())
        h = c[(c.minute_of_day >= s0) & (c.minute_of_day < s1)].copy()
        h["hr"] = h.minute_of_day // 60
        g = h.groupby("hr").agg(dep=("cum_gate_dep", lambda v: v.iloc[-1] - v.iloc[0]),
                                busy_share=("backlog_gate", lambda v: (v > 0).mean()))
        hourly += g.dep.tolist()
        busy += g.loc[g.busy_share >= 0.5, "dep"].tolist()
    return {"mu_rolling60_max": float(max(roll)),
            "mu_clockhour_q95": float(np.quantile(hourly, cfg["capacity"]["hourly_quantile"])),
            "mu_busy_hours_mean": float(np.mean(busy)) if busy else np.nan,
            "n_busy_hours": len(busy)}


def main(cfg: dict) -> None:
    dep, cur, base_days = load(cfg)
    dts, a = cfg["dates"], cfg["analysis"]
    ev = dts["event"]
    rates, diag, table, little, profile = [], [], [], [], []

    for ap in cfg["airports"]:
        da = dep[dep.Origin == ap]
        base = da[da.FlightDate.dt.strftime("%Y-%m-%d").isin(base_days)]
        evd = da[da.FlightDate == pd.Timestamp(ev)]
        ops_h = (clock_to_minutes(a["ops_end"]) - clock_to_minutes(a["ops_start"])) / 60

        # ---- lambda (scheduled demand, cancellations included) ----
        def per_hour(df, start, end):
            return in_window(df.sched_dep, start, end).sum() / ((clock_to_minutes(end) - clock_to_minutes(start)) / 60)

        lam_base = np.mean([per_hour(g, a["ops_start"], a["ops_end"]) for _, g in base.groupby("FlightDate")])
        peak = [g.sched_dep.dt.hour[in_window(g.sched_dep, a["ops_start"], a["ops_end"])].value_counts().max()
                for _, g in base.groupby("FlightDate")]
        lam_peak = float(np.mean(peak))
        lam_event = per_hour(evd, a["ops_start"], a["ops_end"])
        ds, de = cfg["disruption"]["base_start"], cfg["disruption"]["base_end"]
        lam_after = per_hour(evd, de, "12:00")
        lam_after_op = per_hour(evd[evd.Cancelled == 0], de, "12:00")

        # ---- mu candidates from comparison days only ----
        mu = capacity_candidates(cur, ap, base_days, cfg)
        c_ev = cur[(cur.airport == ap) & (cur.day == ev)].sort_values("t")
        cum = c_ev.cum_gate_dep.to_numpy()
        mu_event_diag = float((cum[60:] - cum[:-60]).max())   # diagnostic only - NOT used to fit
        q0 = int(c_ev.loc[c_ev.t == pd.Timestamp(f"{ev} {de}"), "backlog_gate"].iloc[0])
        rates.append({"airport": ap, "lambda_baseline_ops_avg": round(lam_base, 2),
                      "lambda_baseline_peak_hour": round(lam_peak, 2), "lambda_event_ops_avg": round(lam_event, 2),
                      "lambda_event_after_restoration": round(lam_after, 2),
                      "lambda_event_after_restoration_operated": round(lam_after_op, 2),
                      **{k: round(v, 2) if isinstance(v, float) else v for k, v in mu.items()},
                      "event_max_rolling60_departures_DIAGNOSTIC": mu_event_diag,
                      "observed_backlog_at_restoration": q0})

        # ---- Sec. 20.12 diagnostics on scheduled interarrival times ----
        for win_name, (w0, w1) in {"ops_06_22": (a["ops_start"], a["ops_end"]), "midday_10_16": ("10:00", "16:00")}.items():
            gaps = []
            for _, g in base.groupby("FlightDate"):
                t = np.sort(g.sched_dep[in_window(g.sched_dep, w0, w1)].to_numpy(dtype="datetime64[m]").astype(float))
                gaps += list(np.diff(t))
            r = chi_square_exponential(np.array(gaps))
            diag.append({"airport": ap, "series": "scheduled interarrival (comparison days)", "window": win_name,
                         "scv": round(scv(gaps), 3), **r})
        # service-time proxy: gaps between successive push-backs while the backlog is non-empty
        for lab, frame in [("comparison days", base), ("event day", evd)]:
            gaps = []
            for day, g in frame[frame.Cancelled == 0].groupby("FlightDate"):
                c = cur[(cur.airport == ap) & (cur.day == day.strftime("%Y-%m-%d"))].set_index("t")["backlog_gate"]
                t = np.sort(g.gate_dep.dropna().dt.floor("min").to_numpy())
                for t0, t1 in zip(t[:-1], t[1:]):
                    if t0 in c.index and c.loc[t0] >= 2:      # at least one other flight was waiting
                        gaps.append((t1 - t0) / np.timedelta64(1, "m"))
            r = chi_square_exponential(np.array(gaps))
            diag.append({"airport": ap, "series": f"push-back gap while backlog>=2 ({lab}) PROXY", "window": "all",
                         "scv": round(scv(gaps), 3), **r})

        # dispersion of 15-min scheduled counts: across comparison days (same clock bin)
        bins = []
        for day, g in base.groupby("FlightDate"):
            m = g.sched_dep.dt.hour * 60 + g.sched_dep.dt.minute
            bins.append(np.bincount((m // 15).clip(0, 95), minlength=96))
        B = np.array(bins)
        sl = slice(24, 88)  # 06:00-22:00
        mean_b, var_b = B[:, sl].mean(0), B[:, sl].var(0, ddof=1)
        ok = mean_b > 0
        ac = np.mean([pd.Series(b[sl]).autocorr(1) for b in B])
        diag.append({"airport": ap, "series": "15-min scheduled counts", "window": "ops_06_22",
                     "dispersion_index_across_days": round(float(np.mean(var_b[ok] / mean_b[ok])), 3),
                     "dispersion_index_within_day_10_16": round(float(np.mean(
                         [b[40:64].var(ddof=1) / b[40:64].mean() for b in B])), 3),
                     "lag1_autocorr_within_day": round(float(ac), 3),
                     "decision": "Poisson counts imply index ~1 and no autocorrelation"})
        for hr in range(24):
            profile.append({"airport": ap, "hour": hr,
                            "sched_per_hr_baseline": round(float(B[:, hr * 4:(hr + 1) * 4].sum(1).mean()), 2),
                            "sched_per_hr_event": int(evd.sched_dep.dt.hour.eq(hr).sum()),
                            "operated_per_hr_event": int(evd[evd.Cancelled == 0].sched_dep.dt.hour.eq(hr).sum())})

        # ---- Little's law check on observed data (Theorem 3, Eq. 28) ----
        for day in base_days + [ev]:
            g = da[(da.FlightDate == pd.Timestamp(day)) & (da.Cancelled == 0)]
            c = cur[(cur.airport == ap) & (cur.day == day)]
            T_h = len(c) / 60
            L_obs = c.backlog_gate.mean()
            lam_obs = len(g) / T_h
            end = c.t.max() + pd.Timedelta(minutes=1)
            done = g.gate_dep.where(g.gate_dep <= end, end)          # clip to the horizon
            W_obs_h = ((done - g.sched_dep).dt.total_seconds().clip(lower=0) / 3600).mean()
            little.append({"airport": ap, "day": day, "L_time_avg_backlog": round(L_obs, 3),
                           "lambda_per_hr": round(lam_obs, 3), "W_mean_pos_delay_min": round(W_obs_h * 60, 2),
                           "lambda_x_W": round(lam_obs * W_obs_h, 3),
                           "relative_gap": round(abs(L_obs - lam_obs * W_obs_h) / max(L_obs, 1e-9), 4),
                           "flights_completing_after_horizon": int((g.gate_dep > end).sum())})

        # ---- Sec. 20.4 M/M/1 performance table ----
        mu_base = mu["mu_rolling60_max"]
        ca2_sched = [d for d in diag if d["airport"] == ap and d["window"] == "ops_06_22"
                     and d["series"].startswith("scheduled")][0]["scv"]
        windows = {"baseline ops-hour average": lam_base, "baseline peak hour": lam_peak,
                   "event day ops-hour average": lam_event, "event 09:00-12:00 scheduled": lam_after}
        mus = {"rolling60_max": mu_base, "clockhour_q95": mu["mu_clockhour_q95"]}
        mus.update({f"rolling60_max x{m}": mu_base * m for m in cfg["capacity"]["sensitivity_multipliers"] if m != 1.0})
        for wn, lam in windows.items():
            for mn, mv in mus.items():
                r = mm1_metrics(float(lam), float(mv))
                row = {"airport": ap, "lambda_window": wn, "mu_scenario": mn,
                       "lambda_per_hr": round(lam, 2), "mu_per_hr": round(mv, 2), "rho": round(r["rho"], 3),
                       "regime": r["regime"]}
                for k in ["p0", "L", "Lq", "Ls", "W_min", "Wq_min"]:
                    row[k] = round(r[k], 3) if r[k] is not None else None
                row["Wq_allen_cunneen_cs2_0.5"] = (round(allen_cunneen_g_g_1(lam, mv, ca2_sched, 0.5), 3)
                                                   if r["stable"] else None)
                row["Wq_allen_cunneen_cs2_1.0"] = (round(allen_cunneen_g_g_1(lam, mv, ca2_sched, 1.0), 3)
                                                   if r["stable"] else None)
                if wn.startswith("event 09:00"):
                    row["fluid_clearance_h_from_obs_Q0"] = round(fluid_clearance_hours(q0, lam_after_op, mv), 2)
                table.append(row)

    out = p("outputs", "tables")
    pd.DataFrame(rates).to_csv(out / "rate_estimates.csv", index=False)
    pd.DataFrame(diag).to_csv(out / "assumption_diagnostics.csv", index=False)
    pd.DataFrame(table).to_csv(out / "mm1_performance.csv", index=False)
    pd.DataFrame(little).to_csv(out / "littles_law_check.csv", index=False)
    pd.DataFrame(profile).to_csv(out / "hourly_demand_profile.csv", index=False)
    pd.set_option("display.width", 250)
    print(pd.DataFrame(rates).T.to_string())
    print(pd.DataFrame(diag).to_string())
    t = pd.DataFrame(table)
    print(t[t.mu_scenario.isin(["rolling60_max", "clockhour_q95"])].to_string(index=False))
    print(pd.DataFrame(little).groupby("airport")[["relative_gap"]].max())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
