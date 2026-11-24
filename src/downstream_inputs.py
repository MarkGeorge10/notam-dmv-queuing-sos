"""Downstream data: acquisition manifest, standardised input schemas, a WMATA export adapter,
and transparent passenger-response scenarios.

Status vocabulary: observed | derived | provider_estimated | assumption | unavailable.
Nothing in this module fabricates observations. Adapters validate a file the user exports
manually; scenario outputs are ASSUMPTIONS and must never be reported as observed impacts.
"""
from __future__ import annotations

import argparse
import datetime as dt

import pandas as pd

from common import load_config, p

TODAY = dt.date.today().isoformat()

MANIFEST = [
    # component, source, url, access, status, data_class, note
    ("Flights: schedule, delays, cancellations", "BTS Reporting Carrier On-Time Performance, Jan 2023",
     "https://www.transtats.bts.gov/PREZIP/", "public ZIP", "obtained and inspected", "observed",
     "Reporting carriers only; e.g. ~114 IAD departures/day, well below total IAD traffic."),
    ("Departure backlog", "Derived from BTS timestamps", "-", "-", "computed", "derived",
     "Schedule backlog, not a physical runway queue; cancellations excluded and reported separately."),
    ("Passengers per flight", "BTS T-100 Domestic Segment (monthly, carrier x route)",
     "https://www.transtats.bts.gov/", "public download", "obtained 2026-11-22 (data/external, DMV-origin class F)", "observed (monthly average)",
     "Gives average load per route-month, not per flight; still an assumption for a specific flight."),
    ("Event timeline", "FAA NOTAM statement", "https://www.faa.gov/newsroom/faa-notam-statement",
     "public web page", "read", "observed (announcement times)",
     "7:15 a.m. pause until 9 a.m.; 8:50 a.m. ground stop lifted. Not airport-specific restriction times."),
    ("Metro daily / station-day ridership", "WMATA Ridership Data Portal (Full Data CSV export)",
     "https://www.wmata.com/about/open-data-hub/ridership-data.html", "public dashboard export",
     "obtained 2026-11-22: DCA, Dulles, all-stations weekday entries Jan-Feb 2023", "observed", "Service day 4:00-3:59; non-tapped entries added Jan 2023."),
    ("Metro rail station-hour", "WMATA planning_ridership@wmata.com request", "-", "request", "unconfirmed",
     "unavailable", "Do not assume an hourly rail extract exists."),
    ("Virginia speeds / travel times", "INRIX via RITIS PDA / RM3P", "https://pda.ritis.org/suite",
     "account required", "permission needed", "provider_estimated", "Archive covers Jan 2023; segment completeness unchecked."),
    ("Virginia counts", "VDOT / Arlington via RM3P API", "https://rm3p.ritis.org/data/", "account/API",
     "event extract required", "observed", "-"),
    ("Maryland counts", "MDOT SHA Traffic Monitoring System", "https://maps.roads.maryland.gov/itms_public/",
     "public interface", "station/date extraction required", "observed", "Do not substitute AADT."),
    ("Excess fuel and cost", "Roads data + fuel model + price series", "-", "-", "not computed", "derived",
     "Requires overlapping speed and volume observations."),
    ("Hotel daily demand", "STR/CoStar academic custom extract", "-", "request / licence", "request required",
     "observed (provider panel)", "STR submission API is not a download API."),
    ("Short-term rental demand", "AirDNA academic data", "https://www.airdna.co/academics", "request",
     "request required", "provider_estimated", "Reserved nights are modelled, not a transaction ledger."),
    ("Individual passenger transitions", "None verified", "-", "-", "not available", "unavailable",
     "Scenario-based only."),
("Weather, comparison-day check", "Iowa Environmental Mesonet ASOS daily (DCA, IAD, BWI)",
     "https://mesonet.agron.iastate.edu/", "public", "obtained (data/external)", "observed",
     "No snow on any comparison day or the event day; precipitation <= 0.08 in."),
    ("Gasoline price", "EIA weekly retail, Central Atlantic PADD 1B", "https://www.eia.gov/", "public",
     "obtained (data/external)", "observed", "$3.42/gal week ending 2023-01-09."),
    ("Passengers per departure (BWI)", "BWI Monthly Statistical Report, Jan 2023", "https://bwiairport.com/",
     "public PDF", "obtained (data/external)", "observed (monthly)", "Implies ~97-120 passengers per departure."),
    ("DCA/IAD monthly passengers", "MWAA Air Traffic Statistics PDF", "https://www.mwaa.com/", "public PDF",
     "obtained (user-supplied PDF, data/external)", "observed (monthly)", "DCA ~71, IAD ~84 domestic pax per departure"),
    ("Taxi trips to/from airports (DC-licensed taxis)", "DC DFHV / OpenDataDC Taxi Trips 2023",
     "https://dcgov.box.com/v/taxi-trips-2023", "public CC-BY", "obtained 2026-11-22 (January, airport-flagged, hourly)",
     "observed", "Taxis only; ride-hailing data are not public per DFHV; times hour-rounded, treated as UTC."),
    ("Local news evidence, event day", "DCist, CBS Baltimore, DOT testimony, Reuters", "-", "public",
     "compiled (data/external/news_evidence_2023_01_11.csv)", "observed (qualitative)", "FlightAware counts include arrivals."),
]

SCHEMAS = {
    "wmata_station_day.csv": ["service_date", "station_name", "mode", "entries", "exits",
                              "tapped_entries", "non_tapped_entries_estimated", "source_extract_date"],
    "road_segment_timeseries.csv": ["segment_or_station_id", "timestamp_local", "timezone", "direction",
                                    "segment_length_mi", "speed_mph", "travel_time_min", "vehicle_count",
                                    "vehicle_class", "quality_flag", "map_version", "source"],
    "hotel_daily.csv": ["stay_date", "market_or_submarket", "rooms_available", "rooms_sold", "occupancy",
                        "average_daily_rate", "room_revenue", "sample_size_if_available",
                        "booking_creation_date_optional"],
    "str_daily.csv": ["listing_or_geo_id", "geographic_unit", "stay_date", "estimated_reserved_nights",
                      "available_nights", "blocked_nights_if_distinguished", "daily_rate",
                      "estimated_revenue", "platform", "active_status", "methodology_version"],
    "passenger_loads.csv": ["carrier", "origin", "dest", "year", "month", "passengers", "seats",
                            "departures_performed"],
}

WMATA_ALIASES = {"service_date": ["date", "service date", "day of date", "servicedate"],
                 "station_name": ["station", "station name", "stationname"],
                 "entries": ["entries", "avg daily tapped entries", "entry", "sum of entries"],
                 "exits": ["exits", "exit", "sum of exits"]}


def load_wmata_export(path) -> pd.DataFrame:
    """Map a WMATA 'Full Data' text export onto the standard schema. Untested against a real
    export in this environment; column aliases may need extending."""
    raw = pd.read_csv(path, sep=None, engine="python")
    low = {c.lower().strip(): c for c in raw.columns}
    out = {}
    for std, al in WMATA_ALIASES.items():
        hit = next((low[a] for a in al if a in low), None)
        if hit is None and std in ("service_date", "station_name", "entries"):
            raise ValueError(f"WMATA export lacks a column for '{std}'. Columns: {list(raw.columns)}")
        if hit is not None:
            out[std] = raw[hit]
    df = pd.DataFrame(out)
    df["service_date"] = pd.to_datetime(df["service_date"])
    return df


def passenger_scenarios(cfg: dict) -> pd.DataFrame:
    """ASSUMPTION-based: cancelled departures x assumed passengers x assumed response shares.
    A response (e.g. hotel) may also generate a road leg; categories are responses, not legs."""
    met = pd.read_csv(p("outputs", "tables", "airport_day_metrics.csv"))
    ev = met[met.role == "event"].set_index("airport")
    pax = cfg["passengers"]["pax_per_cancelled_departure"]
    rows = []
    for ap in cfg["airports"]:
        cx = int(ev.loc[ap, "cancelled"])
        for level in ["low", "base", "high"]:
            shares = cfg["passengers"]["response_shares"][level]
            assert abs(sum(shares.values()) - 1) < 1e-9
            total = cx * pax[level]
            for resp, sh in shares.items():
                rows.append({"airport": ap, "scenario": level, "cancelled_departures_observed": cx,
                             "pax_per_cancelled_departure_ASSUMED": pax[level],
                             "displaced_pax_ASSUMED": total, "response": resp, "share_ASSUMED": sh,
                             "passengers_ASSUMED": round(total * sh),
                             "generates_landside_trip": resp in ("return_home", "hotel_or_str", "switch_airport", "rail_or_road")})
    return pd.DataFrame(rows)


def main(cfg: dict) -> None:
    man = pd.DataFrame(MANIFEST, columns=["component", "source", "url", "access", "status", "data_class", "note"])
    man["status_checked"] = TODAY
    man.to_csv(p("outputs", "tables", "data_availability_manifest.csv"), index=False)
    sdir = p("data", "templates", "x").parent
    for name, cols in SCHEMAS.items():
        pd.DataFrame(columns=cols).to_csv(sdir / name, index=False)
    sc = passenger_scenarios(cfg)
    sc.to_csv(p("outputs", "tables", "passenger_response_scenarios_ASSUMED.csv"), index=False)
    print(man[["component", "status", "data_class"]].to_string(index=False))
    print(sc.groupby(["airport", "scenario"]).passengers_ASSUMED.sum().unstack())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
