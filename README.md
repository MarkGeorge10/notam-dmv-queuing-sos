# NOTAM outage (Jan 11, 2023): DMV flight queues with Winston Ch. 20 M/M/1

This project rebuilds the departure backlogs at DCA, IAD and BWI from BTS on-time data and applies the M/M/1 model from Section 20.4. It then tests that model's assumptions (Sec. 20.12) and simulates the outage and recovery as a transient queue (Sec. 20.16). The write-up is in **`outputs/report/report.md`**.

## Quick start

```bash
pip install -r requirements.txt
# put the BTS archive in data/raw/  (the exact file name is in config.yaml):
#   https://www.transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2023_1.zip
python run_all.py            # full pipeline, about 1 minute (--quick for a smoke test)
python -m pytest tests       # 13 unit tests
```

## Pipeline

Run these scripts from `src/` in this order:

| Step | Script | Output |
|---|---|---|
| 1 | `acquire_bts.py` | Checks for the local ZIP, or downloads it; logs SHA-256 and archive members |
| 2 | `clean_bts.py` | Checks the schema, removes duplicates, rebuilds timestamps and flags bad records |
| 3 | `reconstruct_backlog.py` | Comparison-day screen; backlog curves (by minute, 15-minute and hourly); recovery |
| 4 | `estimate_rates.py` | λ and μ; Sec. 20.12 diagnostics; Little's-law check; M/M/1 table |
| 5 | `simulate_queue.py` | Stationary validation; M(t)/M(t)/1 and Sched/M(t)/1 scenario runs |
| 6 | `validate_model.py` | Observed vs simulated; post-restoration throughput; delay-cause shares |
| 7 | `downstream_inputs.py` | Data manifest; input schemas; WMATA adapter; passenger scenarios (assumptions) |
| 8 | `plot_results.py` | Figures 1–5 |
| 9 | `data_dictionary.py` | Field definitions and provenance |

The shared formulas are in `mm1_analytics.py`, which cites Sec. 20.4 equation numbers. All settings, including the comparison-day rule, the suspension window, the capacity sensitivity range, the random seed and the passenger assumptions, are in `config.yaml`.

## Data classes

Every output is labelled with one of these classes:

- **observed**: straight from BTS or the FAA statement
- **derived**: computed from BTS
- **model**: from a Chapter 20 formula
- **simulated**: from a Monte Carlo run
- **provider-estimated**: modelled by a data vendor, e.g. AirDNA
- **assumption**: an input we chose; file names end in `_ASSUMED`
- **unavailable**: no data source exists

Rules this project follows:

- Synthetic data are never used.
- μ is never fitted to the event day.
- The departure backlog is a schedule backlog, not a measured runway queue.

## Folders

- `data/raw/`: the BTS ZIP. Not committed: 27 MB.
- `data/processed/`: cleaned DMV flights, minute-level backlog curves, simulated series and the slim nationwide file.
- `data/templates/`: blank CSV schemas for WMATA, roads, hotels, short-term rentals and T-100.
- `outputs/tables/`: every result table, `data_availability_manifest.csv` and `data_dictionary.csv`.
- `outputs/figures/`: Figures 1–5.
- `outputs/report/`: the report.
- `notebooks/`: kept for exploration. The pipeline does not depend on it.
