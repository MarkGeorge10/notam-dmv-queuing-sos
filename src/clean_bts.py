"""Clean BTS On-Time records and reconstruct departure timestamps.

Timestamp logic (all DMV airports are Eastern time, so departure-side times share one zone):
  sched_dep  = FlightDate 00:00 + CRSDepTime            (CRSDepTime 2400 -> next-day 00:00)
  gate_dep   = sched_dep + DepDelay minutes             (handles any date rollover exactly)
  wheels_off = gate_dep + TaxiOut minutes
Each reconstructed instant is checked against the reported HHMM clock fields (DepTime,
WheelsOff) modulo 24 h; disagreements are flagged, never silently fixed. When DepDelay is
missing but DepTime is present, the delay is recovered from the clock difference and flagged.

Arrival-side clock times (CRSArrTime/ArrTime) are local to the destination, so inbound
flights are kept for counts and cancellations but are not converted to instants here.
"""
from __future__ import annotations

import argparse
import io
import zipfile

import numpy as np
import pandas as pd

from common import circ_diff, hhmm_to_minutes, load_config, p

WANTED = [
    "FlightDate", "DayOfWeek", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Tail_Number",
    "Origin", "Dest", "CRSDepTime", "DepTime", "DepDelay", "DepDelayMinutes", "TaxiOut", "WheelsOff",
    "CRSArrTime", "ArrTime", "ArrDelay", "Cancelled", "CancellationCode", "Diverted",
    "CRSElapsedTime", "ActualElapsedTime",
    "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay",
]
KEY = ["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "Dest", "CRSDepTime"]


def read_bts(zip_path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the CSV member of the archive, keeping WANTED columns that exist."""
    with zipfile.ZipFile(zip_path) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(member) as f:
            header = pd.read_csv(io.TextIOWrapper(f, encoding="latin-1"), nrows=0).columns
        avail = [c for c in WANTED if c in header]
        schema = pd.DataFrame({"field": WANTED, "present": [c in header for c in WANTED]})
        with z.open(member) as f:
            df = pd.read_csv(io.TextIOWrapper(f, encoding="latin-1"), usecols=avail, low_memory=False,
                             dtype={"Tail_Number": "string", "CancellationCode": "string"})
    return df, schema


def reconstruct(df: pd.DataFrame) -> pd.DataFrame:
    """Add instant columns and quality flags. Works on any subset of BTS rows."""
    d = df.copy()
    d["FlightDate"] = pd.to_datetime(d["FlightDate"])
    d["Cancelled"] = pd.to_numeric(d["Cancelled"], errors="coerce").fillna(0).astype(int)
    d["Diverted"] = pd.to_numeric(d.get("Diverted", 0), errors="coerce").fillna(0).astype(int)
    for c in ["DepDelay", "TaxiOut"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")

    crs = hhmm_to_minutes(d["CRSDepTime"]).to_numpy()
    dep_clock = hhmm_to_minutes(d["DepTime"]).to_numpy()
    woff_clock = hhmm_to_minutes(d["WheelsOff"]).to_numpy()
    d["flag_bad_crs_time"] = np.isnan(crs)
    d["sched_dep"] = d["FlightDate"] + pd.to_timedelta(crs, unit="m")

    operated = d["Cancelled"].eq(0).to_numpy()
    delay = d["DepDelay"].to_numpy(dtype=float)
    has_clock = ~np.isnan(dep_clock)
    # Recover a missing delay from the clock difference (ambiguous by +/-24 h -> flagged)
    from_clock = operated & np.isnan(delay) & has_clock
    delay = np.where(from_clock, circ_diff(dep_clock, crs), delay)
    d["dep_delay_used"] = delay
    d["flag_delay_from_clock"] = from_clock
    d["flag_missing_actual"] = operated & np.isnan(delay)

    d["gate_dep"] = d["sched_dep"] + pd.to_timedelta(np.where(operated, delay, np.nan), unit="m")
    gate_min = (crs + delay) % 1440
    mism = operated & has_clock & ~np.isnan(delay) & (np.abs(circ_diff(gate_min, dep_clock)) > 1)
    d["flag_dep_clock_mismatch"] = mism

    taxi = d["TaxiOut"].to_numpy(dtype=float)
    d["wheels_off"] = d["gate_dep"] + pd.to_timedelta(taxi, unit="m")
    woff_min = (gate_min + taxi) % 1440
    d["flag_wheels_clock_mismatch"] = (operated & ~np.isnan(woff_clock) & ~np.isnan(woff_min)
                                       & (np.abs(circ_diff(woff_min, woff_clock)) > 1))
    d["flag_missing_wheels_off"] = operated & d["wheels_off"].isna()
    d["flag_date_rollover"] = d["gate_dep"].dt.normalize() > d["FlightDate"]
    d["flag_early_departure"] = operated & (delay < 0)
    tail = d["Tail_Number"].astype("string").str.strip()
    d["flag_missing_tail"] = tail.isna() | tail.eq("")
    d["positive_dep_delay"] = np.where(operated, np.clip(delay, 0, None), np.nan)
    return d


def dedupe(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    dup = df.duplicated(KEY, keep="first")
    return df[~dup].copy(), int(dup.sum())


def main(cfg: dict) -> None:
    raw, schema = read_bts(p(cfg["data"]["bts_zip"]))
    schema.to_csv(p("outputs", "tables", "bts_schema_check.csv"), index=False)
    n_raw = len(raw)
    raw, n_dup = dedupe(raw)
    aps = cfg["airports"]
    dmv = raw[raw["Origin"].isin(aps) | raw["Dest"].isin(aps)]
    dmv = reconstruct(dmv)
    dmv["direction"] = np.where(dmv["Origin"].isin(aps), "departure", "arrival")
    dmv.to_csv(p(cfg["data"]["processed_dir"], "dmv_flights_2023_01.csv.gz"), index=False)

    if cfg["data"].get("keep_nationwide", False):
        slim = raw[["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Tail_Number",
                    "Origin", "Dest", "CRSDepTime", "DepTime", "DepDelay", "WheelsOff", "CRSArrTime",
                    "ArrTime", "ArrDelay", "Cancelled", "Diverted"]]
        slim.to_csv(p(cfg["data"]["processed_dir"], "nationwide_slim_2023_01.csv.gz"), index=False)

    dep = dmv[dmv["direction"] == "departure"]
    flags = [c for c in dmv.columns if c.startswith("flag_")]
    rep = [{"item": "raw_records_nationwide", "value": n_raw},
           {"item": "duplicate_records_removed", "value": n_dup},
           {"item": "dmv_records_origin_or_dest", "value": len(dmv)},
           {"item": "dmv_departures", "value": len(dep)},
           {"item": "dmv_departures_cancelled", "value": int(dep["Cancelled"].sum())},
           {"item": "dmv_departures_diverted", "value": int(dep["Diverted"].sum())}]
    rep += [{"item": f"departures_{f}", "value": int(dep[f].sum())} for f in flags]
    pd.DataFrame(rep).to_csv(p("outputs", "tables", "cleaning_report.csv"), index=False)
    print(pd.DataFrame(rep).to_string(index=False))
    missing = schema.loc[~schema.present, "field"].tolist()
    print("schema: all wanted fields present" if not missing else f"schema: MISSING {missing}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    main(load_config(ap.parse_args().config))
