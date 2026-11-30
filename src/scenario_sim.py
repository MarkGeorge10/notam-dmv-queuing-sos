"""Scenario simulator for H1 and H5 (PD-2): delay propagation through aircraft rotations,
with DMV airport departure servers and a shared Potomac TRACON (PCT) constraint.

Base day: a normal comparison day (default 2023-01-18, a Wednesday like the event). Every
aircraft (tail number) that touches DCA, IAD or BWI that day is followed through ALL of its
legs nationwide, so a disruption at DMV can spread to other airports and come back.

For leg k of a tail (times in UTC):
  own_k   = the leg's non-propagated delay on the base day (observed DepDelay minus the part
            explained by the late inbound aircraft) - exogenous "normal day" noise
  ready_k = max(sched_k + own_k, arrival_{k-1} + turn_k),  turn_k = min(MTT, scheduled turn)
  DMV origin: dep_k = FCFS server at the airport (spacing 60/mu_ap) AND at PCT (60/C_PCT),
              no departures while the airport is stopped
  other origin: dep_k = ready_k
  arrival_k = dep_k + scheduled block time + base-day airborne variation
Scenarios
  S1 shared failure: departures stopped at DCA, IAD and BWI for D minutes from 07:15 ET
  S2 local event:    departures stopped at ONE airport for the same D minutes
Design variables (H5), applied under S1
  slack+15     15 extra minutes of turn buffer on every leg of the affected tails
  metering     at restart, held flights released by number of remaining legs (most first)
  DCA cap+25%  mu at DCA x1.25 (adding capacity at a single airport)
  PCT cap+25%  shared TRACON capacity x1.25
Simplifications (stated in the report): no cancellations, crews stay with aircraft, no
capacity limits outside DMV, airports other than DMV keep their base-day delays.
"""
from __future__ import annotations

import argparse
import heapq
import io
import zipfile

import numpy as np
import pandas as pd

from common import clock_to_minutes, hhmm_to_minutes, load_config, p

DMV = ("DCA", "IAD", "BWI")
ET_OFFSET = 5  # EST = UTC-5 in January

# January standard-time UTC offsets by state (approximation; mixed-zone states use their main zone)
TZ = {**{s: 5 for s in "CT DE DC FL GA IN KY ME MD MA MI NH NJ NY NC OH PA RI SC TN VT VA WV PR VI".split()},
      **{s: 6 for s in "AL AR IL IA KS LA MN MS MO NE ND OK SD TX WI".split()},
      **{s: 7 for s in "AZ CO ID MT NM UT WY".split()},
      **{s: 8 for s in "CA NV OR WA".split()}, "AK": 9, "HI": 10, "TT": 10, "GU": -10}
TZ.update({"PR": 4, "VI": 4})


def load_day(cfg: dict, day: str) -> pd.DataFrame:
    cols = ["FlightDate", "Reporting_Airline", "Tail_Number", "Origin", "Dest", "OriginState", "CRSDepTime",
            "DepDelay", "ArrDelay", "CRSElapsedTime", "ActualElapsedTime", "Cancelled", "Diverted"]
    with zipfile.ZipFile(p(cfg["data"]["bts_zip"])) as z:
        m = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(m) as f:
            df = pd.read_csv(io.TextIOWrapper(f, encoding="latin-1"), usecols=cols, low_memory=False,
                             dtype={"Tail_Number": "string"})
    d = df[(df.FlightDate == day) & df.Tail_Number.notna()].copy()
    tails = set(d.loc[d.Origin.isin(DMV) | d.Dest.isin(DMV), "Tail_Number"])
    d = d[d.Tail_Number.isin(tails) & (d.Cancelled == 0) & (d.Diverted == 0)].copy()
    off = d.OriginState.map(TZ).fillna(5)
    d["sched"] = (pd.Timestamp(day) + pd.to_timedelta(hhmm_to_minutes(d.CRSDepTime) + off * 60, "m"))
    d["block"] = pd.to_numeric(d.CRSElapsedTime, errors="coerce")
    d["air_var"] = (pd.to_numeric(d.ActualElapsedTime, errors="coerce") - d.block).fillna(0)
    d["dep_delay"] = pd.to_numeric(d.DepDelay, errors="coerce").fillna(0)
    d = d.dropna(subset=["block"]).sort_values(["Tail_Number", "sched"]).reset_index(drop=True)
    return d


def build_chains(d: pd.DataFrame, mtt: float) -> pd.DataFrame:
    d = d.copy()
    g = d.groupby("Tail_Number")
    prev_dest = g.Dest.shift()
    prev_arr_sched = g.sched.shift() + pd.to_timedelta(g.block.shift(), "m")
    prev_arr_delay = (g.dep_delay.shift().clip(lower=0) + g.air_var.shift())
    d["prev"] = np.where((prev_dest == d.Origin) & prev_arr_sched.notna(), d.index - 1, -1)
    d["sched_turn"] = (d.sched - prev_arr_sched).dt.total_seconds() / 60
    linked = (d.prev >= 0) & d.sched_turn.between(0, 24 * 60)
    d.loc[~linked, "prev"] = -1
    d["turn"] = np.where(linked, np.minimum(mtt, d.sched_turn), 0.0)
    slack = (d.sched_turn - d.turn).clip(lower=0)
    propagated = np.where(linked, (prev_arr_delay - slack).clip(lower=0), 0.0)
    d["own"] = (d.dep_delay.clip(lower=0) - propagated).clip(lower=0)
    nxt = -np.ones(len(d), dtype=int)
    for i, pv in enumerate(d.prev.to_numpy()):
        if pv >= 0:
            nxt[pv] = i
    d["next"] = nxt
    # remaining legs after this one (for the metering priority rule)
    rem = np.zeros(len(d), dtype=int)
    for i in range(len(d) - 1, -1, -1):
        rem[i] = 0 if nxt[i] < 0 else 1 + rem[nxt[i]]
    d["remaining"] = rem
    return d


def simulate(d: pd.DataFrame, mu: dict, c_pct: float, stop: dict, extra_slack: float = 0.0,
             metering: bool = False, national: tuple | None = None) -> pd.DataFrame:
    """stop = {airport: (start_utc, end_utc)}; returns per-leg dep/arr and delay components."""
    n = len(d)
    sched = d.sched.to_numpy(dtype="datetime64[m]").astype(np.int64).astype(float)   # minutes since epoch
    own, turn, block, air = d.own.to_numpy(), d.turn.to_numpy(), d.block.to_numpy(), d.air_var.to_numpy()
    nxt, prev, origin, rem = d["next"].to_numpy(), d.prev.to_numpy(), d.Origin.to_numpy(), d.remaining.to_numpy()
    stop_m = {a: (float(np.datetime64(s, "m").astype(np.int64)), float(np.datetime64(e, "m").astype(np.int64)))
              for a, (s, e) in stop.items()}
    dep, arr, wait_in, wait_q = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n), np.zeros(n)
    # capacity as 15-minute slots (order-independent): airport cap mu/4, shared PCT cap C_PCT/4
    BIN = 15.0
    used_ap = {a: {} for a in DMV}
    used_pct = {}
    cap_ap = {a: mu[a] * BIN / 60.0 for a in DMV}
    cap_pct = c_pct * BIN / 60.0
    heap = [(sched[i] + own[i], i) for i in range(n) if prev[i] < 0]
    heapq.heapify(heap)
    held = []                                 # flights waiting at a stopped airport
    release_at = min((e for _, e in stop_m.values()), default=np.inf)
    national_m = (None if national is None else
                  (float(np.datetime64(national[0], "m").astype(np.int64)), float(np.datetime64(national[1], "m").astype(np.int64))))

    def serve(i, t_ready, t_min):
        a = origin[i]
        t = t_min
        if a in stop_m and stop_m[a][0] <= t < stop_m[a][1]:
            t = stop_m[a][1]
        b = int(t // BIN)
        while used_ap[a].get(b, 0) + 1 > cap_ap[a] + 1e-9 or used_pct.get(b, 0) + 1 > cap_pct + 1e-9 \
                or (a in stop_m and stop_m[a][0] <= max(t, b * BIN) < stop_m[a][1]):
            b += 1
        used_ap[a][b] = used_ap[a].get(b, 0) + 1
        used_pct[b] = used_pct.get(b, 0) + 1
        return max(t, b * BIN)

    def finish(i, t_dep, t_ready):
        dep[i] = t_dep
        wait_q[i] = t_dep - t_ready
        arr[i] = t_dep + block[i] + air[i]
        j = nxt[i]
        if j >= 0:
            base = sched[j] + own[j]
            inbound = arr[i] + max(turn[j] - extra_slack, 0.0)
            wait_in[j] = max(0.0, inbound - base)
            heapq.heappush(heap, (max(base, inbound), j))

    def flush():
        nonlocal held, release_at
        order = sorted(held, key=(lambda x: (-rem[x[1]], x[0])) if metering else (lambda x: x[0]))
        for t_ready, i in order:
            finish(i, serve(i, t_ready, max(t_ready, release_at)), t_ready)
        held = []
        release_at = np.inf

    while heap or held:
        if held and (not heap or heap[0][0] >= release_at):
            flush()
            continue
        t_ready, i = heapq.heappop(heap)
        a = origin[i]
        if a in DMV:
            if a in stop_m and stop_m[a][0] <= t_ready < stop_m[a][1]:
                held.append((t_ready, i))
                continue
            finish(i, serve(i, t_ready, t_ready), t_ready)
        else:
            t = t_ready
            if national_m is not None and national_m[0] <= t < national_m[1]:
                t = national_m[1]                      # nationwide departure pause (delta-level input)
            finish(i, t, t_ready)
    out = d[["Tail_Number", "Reporting_Airline", "Origin", "Dest", "sched"]].copy()
    out["dep"] = pd.to_datetime(dep, unit="m")
    out["delay"] = (dep - sched)
    out["wait_inbound"] = wait_in
    out["wait_queue"] = wait_q
    return out


def measures(run: pd.DataFrame, base: pd.DataFrame, day: str, stop_end_utc: pd.Timestamp, start_utc: pd.Timestamp) -> dict:
    """PD-2 Table 9 measures for DMV departures, relative to the no-disruption run."""
    r, b = run[run.Origin.isin(DMV)], base[base.Origin.isin(DMV)]
    grid = pd.date_range(start_utc - pd.Timedelta(hours=1), pd.Timestamp(day) + pd.Timedelta(hours=24 + ET_OFFSET - 0.25),
                         freq="15min")
    def roll(x):
        md, P = [], []
        for t in grid:
            w = x[(x.dep > t - pd.Timedelta(minutes=60)) & (x.dep <= t)]
            s = ((x.sched > t - pd.Timedelta(minutes=60)) & (x.sched <= t)).sum()
            md.append(w.delay.mean() if len(w) else np.nan)
            P.append(min(1.0, len(w) / s) if s else 1.0)
        return np.array(md), np.array(P)
    md_r, P_r = roll(r)
    md_b, _ = roll(b)
    ok = np.nan_to_num(md_r - md_b, nan=0.0) <= 15
    tr = None
    for k, t in enumerate(grid):
        if t >= stop_end_utc and ok[k:].all():
            tr = t
            break
    in_win = (grid >= start_utc) & (grid <= (tr if tr is not None else grid[-1]))
    after = r[r.sched >= stop_end_utc]
    extra = r.delay.sum() - b.delay.sum()
    non = run[~run.Origin.isin(DMV)].merge(base[~base.Origin.isin(DMV)][["delay"]], left_index=True, right_index=True,
                                           suffixes=("", "_b"))
    non_extra = (non.delay - non.delay_b).clip(lower=0)
    by_ap = non.assign(x=non_extra).groupby("Origin").x.mean()
    return {"TR_h_after_restart": round((tr - stop_end_utc).total_seconds() / 3600, 2) if tr is not None else np.nan,
            "TR_censored_at_midnight": tr is None,
            "resilience_loss_R_h": round(float((1 - P_r[in_win]).sum() * 0.25), 2),
            "excess_DMV_dep_delay_min": round(float(extra)),
            "excess_delay_other_airports_min": round(float(non_extra.sum())),
            "other_airports_mean_excess_over_15min": int((by_ap > 15).sum()),
            "share_after_restart_delay_from_inbound": round(float(after.wait_inbound.sum() /
                                                                  max(after.wait_inbound.sum() + after.wait_queue.sum(), 1)), 3)}


def main(cfg: dict) -> None:
    sc = cfg.get("scenarios", {})
    day = sc.get("base_day", "2023-01-18")
    durations = sc.get("durations_min", [60, 105, 180, 240])
    start_et = sc.get("start_et", "07:15")
    mtt = cfg["network"]["mtt_minutes"]
    rates = pd.read_csv(p("outputs", "tables", "rate_estimates.csv")).set_index("airport")
    mu = {a: float(rates.loc[a, "mu_rolling60_max"]) for a in DMV}
    # shared PCT capacity: highest combined 60-minute DMV departures on comparison days
    cur = pd.read_csv(p(cfg["data"]["processed_dir"], "backlog_minute.csv.gz"), parse_dates=["t"])
    comp = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
    bdays = comp.loc[comp.selected, "FlightDate"].dt.strftime("%Y-%m-%d")
    tot = cur[cur.day.isin(bdays)].groupby(["day", "minute_of_day"]).cum_gate_dep.sum()
    c_pct = float(max((g.to_numpy()[60:] - g.to_numpy()[:-60]).max() for _, g in tot.groupby(level=0)))

    d = build_chains(load_day(cfg, day), mtt)
    start_utc = pd.Timestamp(f"{day} {start_et}") + pd.Timedelta(hours=ET_OFFSET)
    base = simulate(d, mu, c_pct, {})
    rows = []

    def run(label, scen, stop_aps, dur, **kw):
        stop = {a: (start_utc, start_utc + pd.Timedelta(minutes=dur)) for a in stop_aps}
        mu_k = dict(mu)
        if kw.pop("dca_cap", False):
            mu_k["DCA"] *= 1.25
        cp = c_pct * (1.25 if kw.pop("pct_cap", False) else 1.0)
        nat = kw.pop("national", False)
        b = simulate(d, mu_k, cp, {}, **kw) if (mu_k != mu or cp != c_pct or kw) else base
        r = simulate(d, mu_k, cp, stop, national=((start_utc, start_utc + pd.Timedelta(minutes=dur)) if nat else None), **kw)
        m = measures(r, b, day, start_utc + pd.Timedelta(minutes=dur), start_utc)
        rows.append({"test": label, "scenario": scen, "stopped": "+".join(stop_aps), "duration_min": dur, **m})

    for dur in durations:
        run("H1", "S1 shared failure", DMV, dur)
        for a in DMV:
            run("H1", "S2 local event", (a,), dur)
    for dur in durations:
        run("H1-national", "S1 national pause (Jan 2023 type)", DMV, dur, national=True)
    for dur in sc.get("h5_durations_min", [105, 180]):
        run("H5", "S1 baseline policy", DMV, dur)
        run("H5", "S1 + schedule slack +15 min", DMV, dur, extra_slack=15.0)
        run("H5", "S1 + restart metering (most remaining legs first)", DMV, dur, metering=True)
        run("H5", "S1 + slack +15 and metering", DMV, dur, extra_slack=15.0, metering=True)
        run("H5", "S1 + DCA capacity +25% (single airport)", DMV, dur, dca_cap=True)
        run("H5", "S1 + PCT capacity +25%", DMV, dur, pct_cap=True)
    res = pd.DataFrame(rows)
    res.to_csv(p("outputs", "tables", "scenario_h1_h5.csv"), index=False)
    meta = pd.DataFrame([{"base_day": day, "tails": d.Tail_Number.nunique(), "legs": len(d),
                          "dmv_departures": int(d.Origin.isin(DMV).sum()), "mu": mu, "C_PCT_per_hr": c_pct,
                          "mtt_min": mtt, "start_et": start_et}])
    meta.to_csv(p("outputs", "tables", "scenario_setup.csv"), index=False)
    pd.set_option("display.width", 250)
    print(meta.T.to_string())
    print(res.to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
