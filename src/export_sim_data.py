"""Export data for the interactive simulation (browser engine). Times are minutes from 00:00 UTC of the day."""
import json, sys, pandas as pd, numpy as np
from common import p, load_config
import scenario_sim as ss
cfg = load_config(); OUT = str(p("simulator", "data")) + "/"
def legs(day):
    d = ss.load_day(cfg, day).reset_index(drop=True)
    m = ((d.sched - pd.Timestamp(day)).dt.total_seconds() / 60).round().astype(int)
    return {"day": day, "cols": ["tail", "car", "o", "d", "sched", "block", "air", "dd"],
            "rows": [[t, c, o, de, int(s), float(b), float(a), float(dd)] for t, c, o, de, s, b, a, dd in
                     zip(d.Tail_Number, d.Reporting_Airline, d.Origin, d.Dest, m, d.block, d.air_var, d.dep_delay)]}
base = legs(cfg["scenarios"]["base_day"]); obs = legs("2023-01-11")
json.dump(base, open(OUT + "legs_base_2023-01-18.json", "w"), separators=(",", ":"))
json.dump(obs, open(OUT + "legs_obs_2023-01-11.json", "w"), separators=(",", ":"))
T = lambda n: pd.read_csv(p("outputs", "tables", n))
rates = T("rate_estimates.csv").set_index("airport")
params = {"mu": {a: float(rates.loc[a, "mu_rolling60_max"]) for a in ss.DMV},
          "C_PCT": float(T("scenario_setup.csv").C_PCT_per_hr.iloc[0]), "MTT": cfg["network"]["mtt_minutes"],
          "ET_OFFSET_h": ss.ET_OFFSET, "base_day": cfg["scenarios"]["base_day"], "h3": cfg["h3"],
          "rate_table": T("rate_estimates.csv").to_dict("records"), "mm1": T("mm1_performance.csv").to_dict("records")}
t = pd.read_csv(p("data", "external", "t100_segment_dmv_origin_2023_01.csv"))
t = t[t.DEPARTURES_PERFORMED > 0].groupby(["UNIQUE_CARRIER", "ORIGIN", "DEST"])[["SEATS", "PASSENGERS", "DEPARTURES_PERFORMED"]].sum()
t100 = {f"{c}|{o}|{d}": [round(r.PASSENGERS / r.DEPARTURES_PERFORMED, 3), round(max(0, (r.SEATS - r.PASSENGERS) / r.DEPARTURES_PERFORMED), 3)]
        for (c, o, d), r in t.iterrows()}
json.dump({"params": params, "t100": t100}, open(OUT + "params.json", "w"), separators=(",", ":"))
# observed series
sd = json.load(open(p("data", "processed", "observed_series_bundle.json")))  # observed backlog, TSA and DC taxi hourly series (derived from BTS, TSA FOIA and DC open data)
dc = T("delay_cause_shares.csv")
obsS = {"backlog15": sd["backlog"], "backlog_grid": "04:00 to 28:00 ET, 15 min", "tsa_hourly": sd["tsa"], "taxi_dca_hourly": sd["taxi"],
        "wmata": T("wmata_event_vs_baseline.csv").to_dict("records"), "taxi_daily": T("taxi_event_vs_baseline.csv").to_dict("records"),
        "nyc": T("nyc_airport_taxi_check.csv").to_dict("records"), "delay_causes": dc.to_dict("records"),
        "recovery_backlog_rule": T("recovery_observed.csv").to_dict("records"), "event_vs_baseline": T("event_vs_baseline.csv").to_dict("records"),
        "tsa_timing": T("h3_screening_timing.csv").to_dict("records"), "tsa_bound": T("h3_switching_bound.csv").to_dict("records"),
        "validation": T("phase0_validation_matched.csv").to_dict("records"), "turn_times": T("phase0_turn_times.csv").to_dict("records"),
        "dep_gap_note": "BTS gate departures at DMV near zero ~06:00-09:00 ET on Jan 11"}
json.dump(obsS, open(OUT + "observed.json", "w"), separators=(",", ":"), default=str)
ref = {"scenario_h1_h5": T("scenario_h1_h5.csv").to_dict("records"), "sens_mtt": T("phase0_sensitivity_mtt.csv").to_dict("records"),
       "pct_sweep": T("phase0_pct_capacity_sweep.csv").to_dict("records"), "h3_model": T("h3_switching_model.csv").drop(columns=["receiving"]).to_dict("records"),
       "h4_incidence": T("h4_cost_incidence.csv").to_dict("records"), "h4_shares": T("h4_cost_shares.csv").to_dict("records"),
       "h4_phases": T("h4_delay_phases.csv").to_dict("records"), "network_replay": T("network_replay_event.csv").to_dict("records")}
json.dump(ref, open(OUT + "reference.json", "w"), separators=(",", ":"), default=str)
g = sd["geo"]
air = pd.read_csv("/tmp/airports.csv", usecols=["iata_code", "iso_region"]).dropna().drop_duplicates("iata_code").set_index("iata_code").iso_region.str[3:]
REG = {**{s: "Eastern" for s in "NY NJ PA DE MD VA WV DC".split()}, **{s: "New England" for s in "ME NH VT MA RI CT".split()},
       **{s: "Southern" for s in "KY TN NC SC GA FL AL MS PR VI".split()}, **{s: "Great Lakes" for s in "IL IN MI MN ND OH SD WI".split()},
       **{s: "Central" for s in "IA KS MO NE".split()}, **{s: "Southwest" for s in "AR LA NM OK TX".split()},
       **{s: "Northwest Mountain" for s in "CO ID MT OR UT WA WY".split()}, **{s: "Western-Pacific" for s in "AZ CA HI NV GU".split()}, "AK": "Alaskan"}
for k, v in g["air"].items():
    st = air.get(k, ""); v["state"] = st; v["region"] = REG.get(st, "Other")
json.dump({"states": g["states"], "cty": g["cty"], "air": g["air"], "metro": g["metro"], "places": g["places"]},
          open(OUT + "geo.json", "w"), separators=(",", ":"))
missing = sorted({r[2] for r in base["rows"]} | {r[3] for r in base["rows"]} | {r[2] for r in obs["rows"]} | {r[3] for r in obs["rows"]} - set(g["air"]))
print(len(base["rows"]), len(obs["rows"]), "missing geo:", [m for m in missing if m not in g["air"]])
