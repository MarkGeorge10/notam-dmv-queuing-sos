"""Event-day cost estimates and weather check of comparison days.

Inputs:
  observed  - BTS excess gate-delay minutes and cancellations (this project)
  published - data/external/published_parameters.csv (A4A cost per block minute, value of time;
              BWI enplanements and operations)
  observed  - data/external/weather_asos_daily_2023_01.csv (IEM ASOS)
  ASSUMED   - hotel share, room rate (config.yaml -> costs)

Caveat: A4A cost per BLOCK minute (taxi + airborne) is applied to GATE delay. Aircraft held at the
gate burn little fuel, so the low case removes the fuel component. Road fuel waste is NOT computed:
no road observations are available yet.
"""
from __future__ import annotations

import argparse

import pandas as pd

from common import load_config, p


def main(cfg: dict) -> None:
    ext = p("data", "external", "x").parent
    pub = pd.read_csv(ext / "published_parameters.csv").set_index("item")["value"]
    c = cfg["costs"]
    dmv = pd.read_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"),
                      parse_dates=["FlightDate"], low_memory=False)
    dep = dmv[dmv.direction == "departure"]
    comp = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
    base_days = comp.loc[comp.selected, "FlightDate"]
    ev = pd.Timestamp(cfg["dates"]["event"])

    # ---- passengers per departure: monthly enplanements / (operations / 2), same method at all airports ----
    g = lambda k: float(pub[k])
    ppd_rows = [
        {"airport": "DCA", "pax_per_departure": g("DCA domestic commercial enplaned passengers, Jan 2023")
         / (g("DCA domestic commercial aircraft operations, Jan 2023") / 2), "basis": "MWAA domestic commercial"},
        {"airport": "IAD", "pax_per_departure": g("IAD domestic commercial enplaned passengers, Jan 2023")
         / (g("IAD domestic commercial aircraft operations, Jan 2023") / 2), "basis": "MWAA domestic commercial"},
        {"airport": "BWI", "pax_per_departure": g("BWI enplaned passengers, Jan 2023")
         / (g("BWI total aircraft operations, Jan 2023") / 2), "basis": "BWI all operations (incl. GA/military -> lower bound)"}]
    ppd = pd.DataFrame(ppd_rows).round(1)
    ppd.to_csv(p("outputs", "tables", "pax_per_departure_derived.csv"), index=False)
    load = ppd.set_index("airport")["pax_per_departure"]
    band = c.get("load_uncertainty", 0.15)          # +/- band: monthly average applied to one day

    # ---- excess delay and costs ----
    op = dep[dep.Cancelled == 0]
    evm = op[op.FlightDate == ev].groupby("Origin").positive_dep_delay.sum()
    bm = op[op.FlightDate.isin(base_days)].groupby(["Origin", "FlightDate"]).positive_dep_delay.sum().groupby("Origin").mean()
    cx = dep[dep.FlightDate == ev].groupby("Origin").Cancelled.sum()
    cx_base = dep[dep.FlightDate.isin(base_days)].groupby(["Origin", "FlightDate"]).Cancelled.sum().groupby("Origin").mean()
    full, fuel, vot = (pub["A4A direct aircraft operating cost per block minute, 2023 (USD)"],
                       pub["A4A fuel cost per block minute, 2023 (USD)"], pub["A4A value of passenger time (USD/hour)"])
    # ---- flight-level passengers from T-100 (carrier x route monthly average load) ----
    t = pd.read_csv(ext / "t100_segment_dmv_origin_2023_01.csv")
    t = t[t.DEPARTURES_PERFORMED > 0]
    t["pax_route"] = t.PASSENGERS / t.DEPARTURES_PERFORMED
    dep = dep.merge(t[["UNIQUE_CARRIER", "ORIGIN", "DEST", "pax_route"]], how="left",
                    left_on=["Reporting_Airline", "Origin", "Dest"], right_on=["UNIQUE_CARRIER", "ORIGIN", "DEST"])
    dep["pax_route"] = dep.pax_route.fillna(dep.Origin.map(load))
    dep["pax_delay_min"] = dep.positive_dep_delay.fillna(0) * dep.pax_route
    dep["pax_cancelled"] = dep.Cancelled * dep.pax_route
    is_ev = dep.FlightDate == ev
    is_b = dep.FlightDate.isin(base_days)
    per_day = lambda col, m: dep[m].groupby(["Origin", "FlightDate"])[col].sum().groupby("Origin").mean()
    ev_pdm, b_pdm = per_day("pax_delay_min", is_ev), per_day("pax_delay_min", is_b)
    ev_pc, b_pc = per_day("pax_cancelled", is_ev), per_day("pax_cancelled", is_b)

    rows = []
    for ap in cfg["airports"]:
        ex = float(evm[ap] - bm[ap])
        excx = float(cx[ap] - cx_base[ap])
        pdh = float(ev_pdm[ap] - b_pdm[ap]) / 60
        dpx = float(ev_pc[ap] - b_pc[ap])
        r = {"airport": ap, "excess_gate_delay_aircraft_min [observed]": round(ex),
             "excess_cancellations [observed]": round(excx, 1),
             "airline_cost_low_usd [derived, no fuel]": round(ex * (full - fuel)),
             "airline_cost_high_usd [derived, full block cost]": round(ex * full),
             "pax_per_departure_MWAA_BWI [observed monthly avg]": load[ap],
             "excess_pax_delay_hours [derived, T-100 route loads]": round(pdh),
             "pax_time_cost_usd [derived]": round(pdh * vot),
             "pax_time_cost_low_usd": round(pdh * (1 - band) * vot),
             "pax_time_cost_high_usd": round(pdh * (1 + band) * vot),
             "excess_displaced_pax [derived, T-100 route loads]": round(dpx)}
        r["hotel_room_nights_ASSUMED"] = round(dpx * c["hotel_share"] / c["persons_per_room"])
        r["hotel_spend_usd_ASSUMED"] = round(r["hotel_room_nights_ASSUMED"] * c["room_rate_usd"])
        rows.append(r)
    out = pd.DataFrame(rows)
    tot = out.drop(columns=["airport", "pax_per_departure_MWAA_BWI [observed monthly avg]"]).sum().to_frame().T
    tot.insert(0, "airport", "DMV total (reporting carriers)")
    out = pd.concat([out, tot], ignore_index=True)
    out.to_csv(p("outputs", "tables", "cost_estimates.csv"), index=False)

    # ---- weather check for the comparison-day screen ----
    w = pd.read_csv(ext / "weather_asos_daily_2023_01.csv", parse_dates=["day"])
    days = list(base_days) + [ev]
    wc = w[w.day.isin(days)].pivot(index="day", columns="station", values=["precip_in", "snow_in"])
    wc.columns = [f"{a}_{b}" for a, b in wc.columns]
    wc["role"] = ["event" if d == ev else "comparison" for d in wc.index]
    wc["any_snow"] = (wc.filter(like="snow").fillna(0) >= 0.1).any(axis=1)
    wc["max_precip_in"] = wc.filter(like="precip").max(axis=1)
    wc.reset_index().to_csv(p("outputs", "tables", "weather_check_comparison_days.csv"), index=False)
    pd.set_option("display.width", 220)
    print(ppd.to_string(index=False)); print(out.T.to_string()); print(wc[["role", "max_precip_in", "any_snow"]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
