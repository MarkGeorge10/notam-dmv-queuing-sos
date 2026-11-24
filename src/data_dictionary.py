"""Write a data dictionary with provenance and data class for every derived field."""
import pandas as pd

from common import p

ROWS = [
    # field, file, definition, data_class, source
    ("sched_dep", "dmv_flights_2023_01.csv.gz", "FlightDate + CRSDepTime (local ET); 2400 -> next-day 00:00", "observed", "BTS"),
    ("gate_dep", "dmv_flights_2023_01.csv.gz", "sched_dep + DepDelay minutes; validated vs DepTime mod 24h", "derived", "BTS"),
    ("wheels_off", "dmv_flights_2023_01.csv.gz", "gate_dep + TaxiOut; validated vs WheelsOff mod 24h", "derived", "BTS"),
    ("dep_delay_used", "dmv_flights_2023_01.csv.gz", "DepDelay, or clock difference if DepDelay missing (flagged)", "observed/derived", "BTS"),
    ("positive_dep_delay", "dmv_flights_2023_01.csv.gz", "max(0, dep_delay_used) for operated flights", "derived", "BTS"),
    ("flag_*", "dmv_flights_2023_01.csv.gz", "quality flags: clock mismatch, rollover, early departure, missing tail/actuals", "derived", "-"),
    ("direction", "dmv_flights_2023_01.csv.gz", "departure if Origin in DMV else arrival", "derived", "-"),
    ("backlog_gate", "backlog_minute.csv.gz", "#operated flights with sched_dep <= t < gate_dep (1-min grid)", "derived", "BTS"),
    ("backlog_wheels", "backlog_minute.csv.gz", "#operated flights with sched_dep <= t < wheels_off (includes normal taxi)", "derived", "BTS"),
    ("cum_*", "backlog_minute.csv.gz", "cumulative counts of scheduled (operated), gate departures, wheels-off, cancellations by scheduled time", "derived", "BTS"),
    ("lambda_*", "rate_estimates.csv", "scheduled departures per hour (cancellations included) in the named window", "derived", "BTS"),
    ("mu_rolling60_max", "rate_estimates.csv", "max 60-min gate departures on comparison days (lower bound on capacity)", "derived", "BTS"),
    ("mu_clockhour_q95", "rate_estimates.csv", "95th pct clock-hour gate departures on comparison days", "derived", "BTS"),
    ("event_max_rolling60_departures_DIAGNOSTIC", "rate_estimates.csv", "event-day max 60-min throughput; never used for fitting", "derived", "BTS"),
    ("rho, p0, L, Lq, Ls, W_min, Wq_min", "mm1_performance.csv", "Winston Sec. 20.4 Eqs. (24)-(32); blank when rho >= 1", "model", "Winston Ch. 20"),
    ("Wq_allen_cunneen_*", "mm1_performance.csv", "Sec. 20.14 G/G/1 approximation with scheduled-arrival SCV and assumed cs2", "model", "Winston Ch. 20"),
    ("fluid_clearance_h_from_obs_Q0", "mm1_performance.csv", "Q0/(mu - lambda_after): deterministic clearance, not M/M/1", "model", "-"),
    ("mean, p05, p95", "sim_series_base.csv.gz", "simulated queue across replications (1-min)", "simulated", "-"),
    ("*_ASSUMED", "passenger_response_scenarios_ASSUMED.csv", "scenario inputs and outputs; not observations", "assumption", "config.yaml"),
]

if __name__ == "__main__":
    pd.DataFrame(ROWS, columns=["field", "file", "definition", "data_class", "source"]).to_csv(
        p("outputs", "tables", "data_dictionary.csv"), index=False)
    print("data dictionary written")
