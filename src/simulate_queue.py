"""Queue simulations. Three DIFFERENT models are kept separate:

1. Stationary M/M/1 (Poisson arrivals, exponential service, constant rates).
   Exact Lindley recursion, vectorised over replications; used to validate the Sec. 20.4
   formulas before any disruption run.
2. Non-homogeneous single-server queue M(t)/M(t)/1 - Winston Sec. 20.16 "transient behavior":
   lambda(t) piecewise constant per 15 min (event-day scheduled demand), mu(t) = mu outside the
   suspension, 0 during it, and mu * surge for `surge_hours` after restoration.
   Solved two ways: (a) Monte-Carlo replications on a small time step; (b) the book's
   difference equations for P_i(t) (expected queue, no sampling noise).
3. Empirical-schedule queue Sched/M(t)/1: arrivals at the ACTUAL scheduled departure times,
   exponential service. Not an M/M/1 model - the arrival process is deterministic.

Suspension convention: a flight in service when mu drops to 0 simply does not complete until
service resumes (preempt-resume). With exponential service this is identical to restarting.
"""
from __future__ import annotations

import argparse
import itertools

import numpy as np
import pandas as pd

from common import clock_to_minutes, load_config, p
from mm1_analytics import mm1_metrics

DT_MIN = 0.2              # time step (minutes) for time-varying runs
REC_EVERY = 5             # record every 5 steps -> 1-minute resolution


# ---------------------------------------------------------------- 1. stationary M/M/1
def simulate_stationary(lam, mu, hours, warmup, reps, rng):
    n = int(lam * (hours + warmup) * 1.2) + 50
    A = rng.exponential(1 / lam, size=(reps, n))
    S = rng.exponential(1 / mu, size=(reps, n))
    arr = np.cumsum(A, axis=1)
    X = np.concatenate([np.zeros((reps, 1)), S[:, :-1] - A[:, 1:]], axis=1)
    C = np.cumsum(X, axis=1)
    Wq = C - np.minimum.accumulate(np.minimum(C, 0.0), axis=1)        # Lindley, exact
    dep = arr + Wq + S
    keep = (arr >= warmup) & (arr <= warmup + hours)
    res = []
    grid = np.arange(warmup, warmup + hours, 0.05)
    for r in range(reps):
        k = keep[r]
        a_s = np.sort(arr[r]); d_s = np.sort(dep[r])
        in_sys = np.searchsorted(a_s, grid, "right") - np.searchsorted(d_s, grid, "right")
        res.append({"Wq_min": 60 * Wq[r, k].mean(), "W_min": 60 * (Wq[r, k] + S[r, k]).mean(),
                    "L": in_sys.mean(), "Lq": np.clip(in_sys - 1, 0, None).mean(), "p0": (in_sys == 0).mean()})
    return pd.DataFrame(res)


# ---------------------------------------------------------------- rate paths
def rate_paths(lam_15: np.ndarray, mu: float, start: str | None, end: str | None,
               surge: float, surge_hours: float, horizon_h: int):
    steps = int(horizon_h * 60 / DT_MIN)
    tmin = np.arange(steps) * DT_MIN
    lam = lam_15[np.minimum((tmin // 15).astype(int), len(lam_15) - 1)]      # per hour
    mu_t = np.full(steps, float(mu))
    if start is not None:
        s, e = clock_to_minutes(start), clock_to_minutes(end)
        mu_t[(tmin >= s) & (tmin < e)] = 0.0
        mu_t[(tmin >= e) & (tmin < e + 60 * surge_hours)] = mu * surge
    return tmin, lam, mu_t


def simulate_nh(lam, mu_t, reps, rng):
    """M(t)/M(t)/1 Monte Carlo; Poisson counts per small step, completions capped by queue."""
    n = np.zeros(reps, dtype=np.int64)
    out = []
    dt_h = DT_MIN / 60
    for i in range(len(lam)):
        n = n + rng.poisson(lam[i] * dt_h, reps)                     # arrivals first ...
        if mu_t[i] > 0:                                               # ... then completions
            n = n - np.minimum(rng.poisson(mu_t[i] * dt_h, reps), n)
        if i % REC_EVERY == 0:
            out.append(n.copy())
    return np.array(out)                         # (minutes, reps)


def simulate_sched(arrival_minutes: np.ndarray, mu_t, steps, reps, rng):
    """Sched/M(t)/1: deterministic arrivals at scheduled minutes, exponential service."""
    counts = np.bincount((arrival_minutes / DT_MIN).astype(int).clip(0, steps - 1), minlength=steps)
    n = np.zeros(reps, dtype=np.int64)
    out = []
    dt_h = DT_MIN / 60
    for i in range(steps):
        n = n + counts[i]
        if mu_t[i] > 0:
            n = n - np.minimum(rng.poisson(mu_t[i] * dt_h, reps), n)
        if i % REC_EVERY == 0:
            out.append(n.copy())
    return np.array(out)


def kolmogorov_expected(lam, mu_t, N=400):
    """Winston Sec. 20.16 difference equations; returns E[N(t)] per minute (system starts empty)."""
    P = np.zeros(N + 1); P[0] = 1.0
    dt_h = DT_MIN / 60
    idx = np.arange(N + 1)
    out = []
    for i in range(len(lam)):
        la, m = lam[i] * dt_h, mu_t[i] * dt_h
        new = P * (1 - la * (idx < N) - m * (idx > 0))
        new[1:] += la * P[:-1]
        new[:-1] += m * P[1:]
        P = new
        if i % REC_EVERY == 0:
            out.append((idx * P).sum())
    return np.array(out)


def summarize_paths(paths: np.ndarray, t0: pd.Timestamp, restore_min: int, nodis_mean: np.ndarray | None):
    mean = paths.mean(1)
    peak_rep = paths.max(0)
    area = paths.sum(0) / 60.0                                   # flight-hours (1-min resolution)
    rec = []
    if nodis_mean is not None:
        env = nodis_mean + 2.0
        for r in range(paths.shape[1]):
            ok = paths[restore_min:, r] <= env[restore_min:]
            run = 0
            hit = np.nan
            for j, v in enumerate(ok):
                run = run + 1 if v else 0
                if run >= 60 and j >= 59:
                    hit = (j - 59) / 60.0
                    break
            rec.append(hit)
    rec = np.array(rec) if rec else np.array([np.nan])
    q = lambda x, a: float(np.nanquantile(x, a)) if np.isfinite(x).any() else np.nan
    return {"peak_mean_curve": float(mean.max()), "peak_time": (t0 + pd.Timedelta(minutes=int(mean.argmax()))).strftime("%H:%M"),
            "peak_rep_median": q(peak_rep, .5), "peak_rep_p05": q(peak_rep, .05), "peak_rep_p95": q(peak_rep, .95),
            "area_fh_median": q(area, .5), "area_fh_p05": q(area, .05), "area_fh_p95": q(area, .95),
            "recovery_h_after_restore_median": q(rec, .5), "recovery_h_p05": q(rec, .05), "recovery_h_p95": q(rec, .95),
            "share_reps_not_recovered": float(np.isnan(rec).mean())}


def main(cfg: dict, quick: bool = False) -> None:
    sim, dis = cfg["simulation"], cfg["disruption"]
    rng = np.random.default_rng(sim["seed"])
    reps = 60 if quick else sim["replications"]
    H = cfg["analysis"]["horizon_end_hours"]
    ev = cfg["dates"]["event"]
    t0 = pd.Timestamp(ev)

    # ---------- 1. stationary validation against Sec. 20.4 ----------
    rows = []
    mu0 = sim["stationary_mu"]
    for rho in sim["stationary_rhos"]:
        lam = rho * mu0
        df = simulate_stationary(lam, mu0, sim["stationary_hours"] / (4 if quick else 1), sim["warmup_hours"],
                                 min(reps, 100), rng)
        th = mm1_metrics(lam, mu0)
        for m in ["L", "Lq", "W_min", "Wq_min", "p0"]:
            se = df[m].std(ddof=1) / np.sqrt(len(df))
            rows.append({"model": "stationary M/M/1 (Lindley, exact)", "rho": rho, "metric": m, "theory": round(th[m], 4),
                         "sim_mean": round(df[m].mean(), 4), "ci95_low": round(df[m].mean() - 1.96 * se, 4),
                         "ci95_high": round(df[m].mean() + 1.96 * se, 4),
                         "rel_error": round(abs(df[m].mean() - th[m]) / th[m], 4),
                         "theory_inside_ci": bool(abs(df[m].mean() - th[m]) <= 1.96 * se)})
        # same check for the time-stepped engine used in the disruption runs
        steps_h = 300
        lam_c = np.full(int(steps_h * 60 / DT_MIN), lam)
        paths = simulate_nh(lam_c, np.full_like(lam_c, mu0), min(reps, 100), rng)[60 * 50:]   # 50 h warm-up
        L_rep = paths.mean(0)
        se = L_rep.std(ddof=1) / np.sqrt(len(L_rep))
        rows.append({"model": f"time-stepped engine dt={DT_MIN} min", "rho": rho, "metric": "L", "theory": round(th["L"], 4),
                     "sim_mean": round(L_rep.mean(), 4), "ci95_low": round(L_rep.mean() - 1.96 * se, 4),
                     "ci95_high": round(L_rep.mean() + 1.96 * se, 4),
                     "rel_error": round(abs(L_rep.mean() - th["L"]) / th["L"], 4),
                     "theory_inside_ci": bool(abs(L_rep.mean() - th["L"]) <= 1.96 * se)})
    val = pd.DataFrame(rows)
    val.to_csv(p("outputs", "tables", "sim_stationary_validation.csv"), index=False)
    print(val.to_string(index=False))

    # ---------- 2-3. disruption runs ----------
    rates = pd.read_csv(p("outputs", "tables", "rate_estimates.csv")).set_index("airport")
    dmv = pd.read_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"),
                      parse_dates=["FlightDate", "sched_dep"], low_memory=False)
    evd = dmv[(dmv.direction == "departure") & (dmv.FlightDate == t0)]
    restore_min = clock_to_minutes(dis["base_end"])
    series, scen = [], []
    for ap in cfg["airports"]:
        mu = float(rates.loc[ap, "mu_rolling60_max"])
        d = evd[evd.Origin == ap]
        for demand in ["operated", "all_scheduled"]:
            dd = d[d.Cancelled == 0] if demand == "operated" else d
            mins = ((dd.sched_dep - t0).dt.total_seconds() / 60).to_numpy()
            lam_15 = np.bincount((mins // 15).astype(int), minlength=H * 4)[: H * 4] * 4.0
            # no-disruption reference (same demand, constant mu)
            _, lam, mu_nd = rate_paths(lam_15, mu, None, None, 1, 0, H)
            nodis = simulate_nh(lam, mu_nd, reps, rng).mean(1)
            nodis_s = simulate_sched(mins, mu_nd, len(lam), reps, rng).mean(1)
            grid = [(dis["base_start"], dis["base_end"], 1.0)] if demand == "all_scheduled" else \
                list(itertools.product(dis["start_grid"], dis["end_grid"], dis["surge_multipliers"]))
            for s, e, sg in grid:
                tmin, lam, mu_t = rate_paths(lam_15, mu, s, e, sg, 3.0, H)
                r_min = clock_to_minutes(e)
                base_case = (s, e, sg) == (dis["base_start"], dis["base_end"], 1.0)
                nr = reps if base_case else max(100, reps // 3)
                for model, fn, ref in [("M(t)/M(t)/1", lambda: simulate_nh(lam, mu_t, nr, rng), nodis),
                                       ("Sched/M(t)/1", lambda: simulate_sched(mins, mu_t, len(lam), nr, rng), nodis_s)]:
                    paths = fn()
                    row = {"airport": ap, "model": model, "demand": demand, "start": s, "end": e, "surge": sg,
                           "mu_per_hr": mu, "replications": nr, "base_case": base_case}
                    row.update(summarize_paths(paths, t0, r_min, ref))
                    scen.append(row)
                    if base_case:
                        minute = np.arange(paths.shape[0])
                        series.append(pd.DataFrame({
                            "airport": ap, "model": model, "demand": demand, "t": t0 + pd.to_timedelta(minute, "m"),
                            "mean": paths.mean(1), "p05": np.quantile(paths, .05, 1), "p95": np.quantile(paths, .95, 1),
                            "no_disruption_mean": ref}))
                if base_case and demand == "operated":
                    kexp = kolmogorov_expected(lam, mu_t)
                    series.append(pd.DataFrame({"airport": ap, "model": "Sec20.16 difference equations E[N]",
                                                "demand": demand, "t": t0 + pd.to_timedelta(np.arange(len(kexp)), "m"),
                                                "mean": kexp, "p05": np.nan, "p95": np.nan, "no_disruption_mean": np.nan}))
            print(f"{ap} {demand} done")
    pd.concat(series).to_csv(p(cfg["data"]["processed_dir"], "sim_series_base.csv.gz"), index=False)
    sc = pd.DataFrame(scen).round(3)
    sc.to_csv(p("outputs", "tables", "sim_scenarios.csv"), index=False)
    print(sc[sc.base_case].to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--quick", action="store_true", help="fewer replications for a smoke test")
    a = ap.parse_args()
    main(load_config(a.config), quick=a.quick)
