import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from clean_bts import reconstruct  # noqa: E402
from common import circ_diff, hhmm_to_minutes  # noqa: E402
from mm1_analytics import allen_cunneen_g_g_1, fluid_clearance_hours, mm1_metrics, p_n  # noqa: E402
from reconstruct_backlog import backlog_curve, day_grid  # noqa: E402
from estimate_rates import chi_square_exponential  # noqa: E402
from simulate_queue import simulate_stationary  # noqa: E402


# ---------------- queue formulas (Winston Sec. 20.4) ----------------
def test_winston_example_3_drive_in_bank():
    m = mm1_metrics(10, 15)
    assert m["p0"] == pytest.approx(1 / 3)
    assert m["Lq"] == pytest.approx(4 / 3)
    assert m["L"] == pytest.approx(2)
    assert m["W_min"] == pytest.approx(12)


def test_winston_example_4_service_station():
    assert mm1_metrics(7.5, 15)["L"] == pytest.approx(1)
    m = mm1_metrics(15, 18)
    assert m["L"] == pytest.approx(5) and m["W_min"] == pytest.approx(20)


def test_table5_and_littles_law():
    for rho, L in [(0.5, 1.0), (0.8, 4.0), (0.9, 9.0), (0.99, 99.0)]:
        m = mm1_metrics(rho * 10, 10)
        assert m["L"] == pytest.approx(L)
        assert m["L"] == pytest.approx(m["lambda"] * m["W_min"] / 60)
        assert m["Lq"] == pytest.approx(m["lambda"] * m["Wq_min"] / 60)
        assert m["L"] == pytest.approx(m["Lq"] + m["Ls"])
    assert sum(p_n(n, 0.6) for n in range(500)) == pytest.approx(1)


def test_instability_and_zero_capacity():
    for lam in (10, 12):
        m = mm1_metrics(lam, 10)
        assert not m["stable"] and m["W_min"] is None and m["L"] is None
    z = mm1_metrics(5, 0)
    assert z["regime"] == "zero_capacity" and z["Wq_min"] is None
    with pytest.raises(ValueError):
        mm1_metrics(-1, 10)
    with pytest.raises(ValueError):
        mm1_metrics(float("nan"), 10)


def test_allen_cunneen_exact_for_exponential_and_fluid():
    assert allen_cunneen_g_g_1(8, 10, 1, 1) == pytest.approx(mm1_metrics(8, 10)["Wq_min"])
    assert fluid_clearance_hours(30, 20, 40) == pytest.approx(1.5)
    assert math.isinf(fluid_clearance_hours(30, 40, 40))


def test_stationary_simulation_matches_theory():
    df = simulate_stationary(8, 10, 400, 50, 40, np.random.default_rng(1))
    assert df["L"].mean() == pytest.approx(4.0, rel=0.08)
    assert df["Wq_min"].mean() == pytest.approx(mm1_metrics(8, 10)["Wq_min"], rel=0.08)


def test_chi_square_accepts_exponential_rejects_constant():
    rng = np.random.default_rng(3)
    assert chi_square_exponential(rng.exponential(2, 2000))["decision"] == "do not reject exponential"
    assert chi_square_exponential(np.full(500, 2.0) + rng.normal(0, 0.01, 500))["decision"] == "reject exponential"


# ---------------- timestamps ----------------
def test_hhmm_parsing_including_2400_and_invalid():
    v = hhmm_to_minutes([0, 5, 1230, 2359, 2400, 1275, -5]).tolist()
    assert v[:5] == [0, 5, 750, 1439, 1440]
    assert np.isnan(v[5]) and np.isnan(v[6])
    assert circ_diff(10, 1430) == 20 and circ_diff(1430, 10) == -20


def bts_rows(rows):
    base = dict(FlightDate="2023-01-11", DayOfWeek=3, Reporting_Airline="AA", Flight_Number_Reporting_Airline=1,
                Tail_Number="N1", Origin="DCA", Dest="ORD", DepDelayMinutes=0, CRSArrTime=0, ArrTime=0,
                ArrDelay=0, CancellationCode=None, Diverted=0, Cancelled=0, TaxiOut=10, WheelsOff=None)
    return pd.DataFrame([{**base, **r} for r in rows])


def test_overnight_rollover_and_clock_validation():
    d = reconstruct(bts_rows([dict(CRSDepTime=2330, DepTime=45, DepDelay=75, WheelsOff=55)]))
    assert d.gate_dep.iloc[0] == pd.Timestamp("2023-01-12 00:45")
    assert d.wheels_off.iloc[0] == pd.Timestamp("2023-01-12 00:55")
    assert d.flag_date_rollover.iloc[0] and not d.flag_dep_clock_mismatch.iloc[0]
    assert not d.flag_wheels_clock_mismatch.iloc[0]


def test_mismatch_flagged_and_missing_delay_recovered():
    d = reconstruct(bts_rows([dict(CRSDepTime=900, DepTime=1000, DepDelay=30),
                              dict(CRSDepTime=900, DepTime=920, DepDelay=np.nan),
                              dict(CRSDepTime=900, DepTime=np.nan, DepDelay=np.nan)]))
    assert d.flag_dep_clock_mismatch.tolist() == [True, False, False]
    assert d.dep_delay_used.iloc[1] == 20 and d.flag_delay_from_clock.iloc[1]
    assert d.flag_missing_actual.iloc[2]


def test_cancelled_and_missing_tail():
    d = reconstruct(bts_rows([dict(CRSDepTime=900, DepTime=np.nan, DepDelay=np.nan, Cancelled=1, Tail_Number=None)]))
    assert pd.isna(d.gate_dep.iloc[0]) and not d.flag_missing_actual.iloc[0]
    assert d.flag_missing_tail.iloc[0]


# ---------------- backlog ----------------
def test_early_departure_never_offsets_lateness():
    grid = day_grid("2023-01-11", 24)
    sched = pd.Series(pd.to_datetime(["2023-01-11 09:00", "2023-01-11 09:00"]))
    done = pd.Series(pd.to_datetime(["2023-01-11 08:50", "2023-01-11 09:30"]))   # early, late
    b = backlog_curve(sched, done, grid)
    at = lambda hhmm: b[int(hhmm[:2]) * 60 + int(hhmm[3:])]
    assert at("08:55") == 0 and at("09:00") == 1 and at("09:29") == 1 and at("09:30") == 0
    assert b.min() >= 0


def test_cancelled_rows_excluded_by_caller_and_area():
    grid = day_grid("2023-01-11", 24)
    sched = pd.Series(pd.to_datetime(["2023-01-11 10:00"] * 3))
    done = pd.Series(pd.to_datetime(["2023-01-11 11:00", "2023-01-11 10:30", pd.NaT]))   # NaT = cancelled
    b = backlog_curve(sched, done, grid)
    assert b.max() == 2 and b.sum() / 60 == pytest.approx(1.5)


# ---------------- aircraft-rotation network ----------------
from aircraft_network import ready_times, replay  # noqa: E402


def test_ready_time_waits_for_late_inbound_only():
    d = pd.DataFrame({"sched_dep": pd.to_datetime(["2023-01-11 10:00"] * 3),
                      "act_arr": pd.to_datetime(["2023-01-11 10:20", "2023-01-11 09:00", pd.NaT]),
                      "in_ok": [True, True, False]})
    r = ready_times(d, 30)
    assert r.tolist() == list(pd.to_datetime(["2023-01-11 10:50", "2023-01-11 10:00", "2023-01-11 10:00"]))


def test_replay_respects_capacity_and_stop():
    ready = pd.Series(pd.to_datetime(["2023-01-11 07:20", "2023-01-11 07:20", "2023-01-11 10:00"]))
    stop = (pd.Timestamp("2023-01-11 07:15"), pd.Timestamp("2023-01-11 09:00"))
    out = replay(ready, 30, stop)                     # 2-minute spacing
    assert out.iloc[0] == pd.Timestamp("2023-01-11 09:00")
    assert out.iloc[1] == pd.Timestamp("2023-01-11 09:02")
    assert out.iloc[2] == pd.Timestamp("2023-01-11 10:00")


# ---------------- scenario simulator (H1/H5) ----------------
import scenario_sim as SS  # noqa: E402


def _chain():
    t0 = pd.Timestamp("2023-01-18 12:00")
    d = pd.DataFrame({"Tail_Number": ["N1", "N1"], "Reporting_Airline": ["AA", "AA"],
                      "Origin": ["DCA", "BOS"], "Dest": ["BOS", "DCA"],
                      "sched": [t0, t0 + pd.Timedelta(minutes=150)], "block": [90.0, 90.0],
                      "air_var": [0.0, 0.0], "dep_delay": [0.0, 0.0]})
    return SS.build_chains(d, 30)


def test_chain_links_and_turn():
    d = _chain()
    assert d.prev.tolist() == [-1, 0] and d["next"].tolist() == [1, -1]
    assert d.turn.iloc[1] == 30 and d.remaining.tolist() == [1, 0]


def test_stop_holds_and_propagates_with_slack():
    d = _chain()
    mu = {"DCA": 40, "IAD": 30, "BWI": 30}
    stop = {"DCA": (pd.Timestamp("2023-01-18 11:30"), pd.Timestamp("2023-01-18 13:00"))}
    r = SS.simulate(d, mu, 90, stop)
    assert r.delay.iloc[0] == pytest.approx(60)             # held until the stop ends
    # arrives BOS 14:30, scheduled next dep 14:30 -> ready 15:00 -> 30 min propagated
    assert r.delay.iloc[1] == pytest.approx(30)
    r2 = SS.simulate(d, mu, 90, stop, extra_slack=15)
    assert r2.delay.iloc[1] == pytest.approx(15)


def test_slot_capacity_limits_departures():
    t0 = pd.Timestamp("2023-01-18 12:00")
    n = 20
    d = pd.DataFrame({"Tail_Number": [f"N{i}" for i in range(n)], "Reporting_Airline": "AA", "Origin": "DCA",
                      "Dest": "BOS", "sched": [t0] * n, "block": 60.0, "air_var": 0.0, "dep_delay": 0.0})
    r = SS.simulate(SS.build_chains(d, 30), {"DCA": 40, "IAD": 30, "BWI": 30}, 1000, {})
    assert (r.delay == 0).sum() == 10                        # 40/h -> 10 per 15-min slot
    assert r.delay.max() == pytest.approx(15)


# ---------------- H3 / H4 additions ----------------
def test_tsa_loader_dmv_only_and_nonnegative():
    from tsa_throughput import load
    d = load()
    assert set(d.airport) == {"DCA", "IAD", "BWI"}
    assert (d.pax >= 0).all() and d.hour.between(0, 23).all()


def test_tsa_national_january_total_matches_official():
    """Parsed hourly FOIA data vs TSA's published January 2023 total (60,548,344): within 3%."""
    from tsa_throughput import load
    a = load(all_airports=True)
    jan = a[(a.date >= "2023-01-01") & (a.date <= "2023-01-31")].pax.sum()
    assert abs(jan / 60548344 - 1) < 0.03


def test_vtts_central_value():
    v21 = 0.596 * 45.30 + 0.404 * 79.30
    assert abs(v21 * 304.702 / 270.970 - 66.39) < 0.05
