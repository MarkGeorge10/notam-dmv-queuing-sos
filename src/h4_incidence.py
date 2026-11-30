"""H4 - who bears the cost of the January 11 outage?

Improvements over cost_estimates.py:
  * delay is split by PHASE (gate hold vs taxi-out vs airborne) from BTS; only block-time minutes
    (engines running) carry fuel and maintenance cost (A4A 2023 components);
  * passenger time uses the USDOT VTTS for air travel, brought to 2023 $ (CPI-U);
  * cancelled passengers' waiting time comes from the rebooking model (h3_switching_model.py);
  * refunds are kept apart as a TRANSFER (airline -> passenger), not a social cost;
  * the originating organization (FAA) is a row of its own; its payment to affected parties is
    set by rule (DOT: airline commitments cover only controllable disruptions), not estimated.
"""
import pandas as pd, numpy as np
from common import p, load_config

def main():
    cfg = load_config()
    pub = pd.read_csv(p("data", "external", "published_parameters.csv")).set_index("item")["value"].astype(float)
    g = lambda k: float(pub[k])
    # ---- airline cost components per block minute (A4A 2023) ----
    crew, fuel = g("A4A crew cost per block minute, 2023 (USD)"), g("A4A fuel cost per block minute, 2023 (USD)")
    mnt, own = g("A4A maintenance cost per block minute, 2023 (USD)"), g("A4A aircraft ownership cost per block minute, 2023 (USD)")
    oth, full = g("A4A other cost per block minute, 2023 (USD)"), g("A4A direct aircraft operating cost per block minute, 2023 (USD)")
    gate_low, gate_high = own + oth, crew + own + oth          # engines off: no fuel / maintenance
    # ---- VTTS (2023 $) ----
    cpi15, cpi21, cpi23 = g("CPI-U annual average 2015"), g("CPI-U annual average 2021"), g("CPI-U annual average 2023")
    w_p, w_b = 0.596, 0.404
    v21 = w_p * g("DOT VTTS air/HSR intercity personal, 2021$ per person-hour") + w_b * g("DOT VTTS air/HSR intercity business, 2021$ per person-hour")
    v_central = v21 * cpi23 / cpi21
    v_low = 38.90 * cpi23 / cpi15
    v_high = 58.30 * (v21 / 47.10) * cpi23 / cpi21
    vtts = {"low": v_low, "central": v_central, "high": v_high}
    # ---- delay phases (BTS, operated DMV departures, event minus comparison-day mean) ----
    d = pd.read_csv(p("data", "processed", "dmv_flights_2023_01.csv.gz"), parse_dates=["FlightDate"], low_memory=False)
    dep = d[(d.direction == "departure") & (d.Cancelled == 0) & (d.Diverted == 0)].copy()
    dep["blk_var"] = dep.ActualElapsedTime - dep.CRSElapsedTime
    scr = pd.read_csv(p("outputs", "tables", "comparison_day_screen.csv"), parse_dates=["FlightDate"])
    base = scr.loc[scr.selected, "FlightDate"]; ev = pd.Timestamp(cfg["dates"]["event"])
    ph = []
    for a, x in dep.groupby("Origin"):
        e = x[x.FlightDate == ev]; b = x[x.FlightDate.isin(base)]
        n = len(e)
        ph.append({"airport": a, "operated_departures": n,
                   "excess_gate_hold_min": e.positive_dep_delay.sum() - b.groupby("FlightDate").positive_dep_delay.sum().mean(),
                   "excess_taxi_out_min": e.TaxiOut.sum() - n * b.TaxiOut.mean(),
                   "excess_airborne_vs_schedule_min": e.blk_var.sum() - n * b.blk_var.mean()})
    ph = pd.DataFrame(ph).round(0)
    ph.to_csv(p("outputs", "tables", "h4_delay_phases.csv"), index=False)
    gate = ph.excess_gate_hold_min.sum()
    block = ph.excess_taxi_out_min.sum() + ph.excess_airborne_vs_schedule_min.sum()
    # ---- passengers ----
    ce = pd.read_csv(p("outputs", "tables", "cost_estimates.csv")).set_index("airport")
    tot = ce.loc["DMV total (reporting carriers)"]
    pax_h = float(tot["excess_pax_delay_hours [derived, T-100 route loads]"])
    displaced = float(tot["excess_displaced_pax [derived, T-100 route loads]"])
    hotel = float(tot["hotel_spend_usd_ASSUMED"])
    sm = pd.read_csv(p("outputs", "tables", "h3_switching_model.csv"))
    nat = sm[(sm.scenario == "S1 national pause") & (sm.duration_min == 180) & (sm.cancellations != "none") & (sm.transfer_time_factor == 1.0)]
    wait_lo = float(nat.cancelled_mean_wait_h_if_staying.min()); wait_hi = float(nat.cancelled_mean_wait_h_if_staying.max())
    meals = cfg["h4"]["meal_usd_per_displaced_pax"]
    fare = g("Average domestic one-way itinerary fare, 1Q 2023 (USD)")
    rows = []
    def add(party, item, lo, mid, hi, cls, note):
        rows.append({"party": party, "item": item, "low_usd": round(lo), "central_usd": round(mid), "high_usd": round(hi),
                     "data_class": cls, "note": note})
    add("Airlines", "Gate-hold minutes (engines off)", gate * gate_low, gate * (gate_low + gate_high) / 2, gate * gate_high,
        "observed minutes x published cost", f"{gate:,.0f} excess gate minutes; low = ownership+other ${gate_low:.2f}/min, high adds crew ${gate_high:.2f}/min")
    add("Airlines", "Extra block minutes (taxi-out + airborne)", block * full, block * full, block * full,
        "observed minutes x published cost", f"{block:,.0f} min vs comparison days (negative = saved) at ${full:.2f}/min")
    add("Passengers", "Delay on operated flights (time)", pax_h * v_low, pax_h * v_central, pax_h * v_high,
        "derived (T-100 loads) x DOT VTTS", f"{pax_h:,.0f} passenger-hours; VTTS ${v_low:.1f} / ${v_central:.1f} / ${v_high:.1f} per hour (2023 $)")
    add("Passengers", "Cancelled passengers' wait for rebooking (time)", displaced * wait_lo * v_low,
        displaced * (wait_lo + wait_hi) / 2 * v_central, displaced * wait_hi * v_high,
        "derived + model", f"{displaced:,.0f} displaced passengers x {wait_lo:.1f}-{wait_hi:.1f} h (rebooking model, national 180-min case)")
    add("Passengers", "Meals and lodging paid out of pocket", displaced * meals[0] + hotel * 0.5, displaced * np.mean(meals) + hotel,
        displaced * meals[1] + hotel * 2, "ASSUMPTION", "delay was not airline-controllable, so airline meal/hotel commitments did not apply")
    add("FAA (originating organization)", "Payments to airlines or passengers", 0, 0, 0, "rule",
        "no compensation mechanism; DOT airline commitments cover only controllable delays")
    add("Transfer airline -> passenger", "Refund exposure on cancelled trips (upper bound, not a social cost)", 0, displaced * fare / 2, displaced * fare,
        "derived x BTS average fare", f"{displaced:,.0f} displaced x ${fare:.0f} one-way fare; share actually refunded unknown (0-100%)")
    inc = pd.DataFrame(rows)
    inc.to_csv(p("outputs", "tables", "h4_cost_incidence.csv"), index=False)
    soc = inc[~inc.party.str.startswith("Transfer")]
    share = soc.groupby("party")[["low_usd", "central_usd", "high_usd"]].sum()
    share_pct = (100 * share / share.sum()).round(1)
    share_pct.to_csv(p("outputs", "tables", "h4_cost_shares.csv"))
    # ---- ground transport and lodging: did they gain? (observed counts only) ----
    taxi = pd.read_csv(p("outputs", "tables", "taxi_event_vs_baseline.csv"))
    taxi["excess_trips"] = (taxi.trips - taxi.baseline_mean).round(1)
    gt = taxi[taxi.date.isin(["2023-01-11", "2023-01-12"]) & taxi.airport.isin(["DCA", "IAD"])][["airport", "direction", "date", "excess_trips", "z"]]
    wm = pd.read_csv(p("outputs", "tables", "wmata_event_vs_baseline.csv"))
    wm["excess_entries"] = (wm.entries - wm.baseline_mean).round(0)
    wm = wm[wm.date.isin(["2023-01-11", "2023-01-12"])][["station", "date", "excess_entries", "z"]]
    gt.to_csv(p("outputs", "tables", "h4_ground_transport_change.csv"), index=False)
    pd.set_option("display.width", 220)
    print(ph.to_string(index=False)); print(inc.to_string(index=False)); print(share_pct); print(gt.to_string(index=False)); print(wm.to_string(index=False))
    print({k: round(v, 2) for k, v in vtts.items()}, wait_lo, wait_hi)

if __name__ == "__main__":
    main()
