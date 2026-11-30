# NOTAM outage (Jan 11, 2023): queues, aircraft rotations and costs in the DMV air-transport System of Systems

On January 11, 2023 the FAA's NOTAM system failed and departures across the U.S. were stopped. This project studies what the outage did to the Washington–Baltimore (DMV) air-transport System of Systems: DCA, IAD, BWI, the shared Potomac TRACON (PCT), the aircraft rotations that link them to the rest of the country, and the passengers and ground transport around them.

The project has three parts:

1. **Analysis pipeline (Python):** rebuilds the departure backlogs from BTS on-time data, applies the M/M/1 queueing model (Winston, Ch. 20, Sec. 20.4), and simulates the outage as a transient queue (Sec. 20.16) coupled to an aircraft-rotation network. It also tests hypotheses H1–H5 on shared versus local stops, rotation-driven recovery, airport switching, cost incidence, and recovery levers.
2. **Interactive simulator (browser):** a line-by-line port of the scenario model. You can stop any DMV airport, change the stop length, turn time, capacity and recovery strategy, and see the queue, aircraft rotations, national spread and cost live.
3. **Documentation:** the report, the step-by-step mathematics, a worked example, and a guide to the simulator.

| Start here | File |
|---|---|
| How to use the simulator, metrics, cost model, hypothesis verdicts | [`docs/SIMULATOR_GUIDE.md`](docs/SIMULATOR_GUIDE.md) |
| Every rule and intermediate number for scenarios S1 and S2 | [`docs/PD3_scenario_mathematics_S1_S2.md`](docs/PD3_scenario_mathematics_S1_S2.md) |
| A single-airport experiment solved step by step (BWI, 200 min) | [`docs/worked_example_BWI_200min.md`](docs/worked_example_BWI_200min.md) |
| All results explained, with figures | [`docs/PD3_results_explained.md`](docs/PD3_results_explained.md) |
| Model audit and simulation specification | [`docs/PHASE0_readiness_and_simulation_spec.md`](docs/PHASE0_readiness_and_simulation_spec.md) |
| Full technical report | [`outputs/report/report.md`](outputs/report/report.md) |

---

## Run the interactive simulator

```bash
cd simulator
python -m http.server 8000
# then open http://localhost:8000
```

Any static web server works. A browser blocks the JSON data files when `index.html` is opened from the file system, so serve the folder. React and htm load from public CDNs, so an internet connection is needed.

**Quick tour.**

1. Pick a preset on the left: **S1 shared** (all three airports), **S2 DCA only**, **S3 national**, **S4 slack + metering**, **Validation** (Jan 11 match), or **Normal day**.
2. Or build your own scenario: choose the airports, stop length, start time, minimum turn time and recovery levers, then press **Run simulation**.
3. Read the tabs: **Queue & recovery**, **Aircraft rotations** (search a tail number), **National spread** (U.S. map), **Scenario comparison**, **Passengers & ground**, **Cost**, and **Hypotheses**.
4. Use the timeline at the bottom to play the day, or press **Guided demo**.

Full instructions are in [`docs/SIMULATOR_GUIDE.md`](docs/SIMULATOR_GUIDE.md).

**Test the engine** (Node 18 or newer, no packages):

```bash
cd simulator
node tests/parity.test.js       # 393/393 values equal the Python tables
node tests/acceptance.test.js   # 12/12 behavioural checks
```

---

## Run the analysis pipeline

```bash
pip install -r requirements.txt
# put the BTS archive in data/raw/  (the exact file name is in config.yaml):
#   https://www.transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2023_1.zip
python run_all.py            # full pipeline (--quick for a smoke test)
python -m pytest tests       # 21 unit tests
```

`run_all.py` runs these scripts from `src/` in order:

| Step | Script | Output |
|---|---|---|
| 1 | `acquire_bts.py` | Checks for the local ZIP, or downloads it; logs SHA-256 and archive members |
| 2 | `clean_bts.py` | Schema checks, duplicates removed, timestamps rebuilt, bad records flagged |
| 3 | `reconstruct_backlog.py` | Comparison-day screen; backlog curves (minute, 15-minute, hourly); recovery |
| 4 | `estimate_rates.py` | λ and μ; Sec. 20.12 diagnostics; Little's-law check; M/M/1 table |
| 5 | `simulate_queue.py` | Stationary validation; M(t)/M(t)/1 and Sched/M(t)/1 scenario runs |
| 6 | `validate_model.py` | Observed vs simulated; post-restoration throughput; delay-cause shares |
| 7 | `aircraft_network.py` | Aircraft-rotation network replay of Jan 11 (H2) |
| 8 | `scenario_sim.py` | Tail-chain discrete-event simulation: S1–S4, H1 and H5 scenarios, TR and R |
| 9 | `cost_estimates.py` | Airline and passenger delay costs from BTS and T-100 |
| 10 | `tsa_throughput.py` | TSA checkpoint throughput for the DMV airports (FOIA data) |
| 11 | `h3_switching.py` | H3 tests: DMV screening shares, placebo days, morning timing, switching bound |
| 12 | `h3_switching_model.py` | H3 rebooking and airport-switching model |
| 13 | `h4_incidence.py` | H4 cost incidence: airlines, passengers, FAA; refunds kept as a transfer |
| 14 | `downstream_inputs.py` | Data manifest; input schemas; WMATA adapter; passenger scenarios |
| 15 | `plot_results.py` | Figures 1–6 |
| 16 | `data_dictionary.py` | Field definitions and provenance |

Scripts outside `run_all.py`:

- `pd3_figures.py`: Figures 7–13.
- `phase0_audit.py`: turn-time evidence, MTT sensitivity, matched validation, PCT capacity sweep.
- `export_sim_data.py`: rebuilds `simulator/data/` (see the guide, Section 10).

The shared formulas are in `mm1_analytics.py`, which cites the Sec. 20.4 equation numbers. All settings are in `config.yaml`, including the comparison-day rule, the suspension window, capacity sensitivity, the random seed, and passenger and cost assumptions.

---

## Main results

| | Hypothesis | Verdict |
|---|---|---|
| H1 | A shared regional stop is worse than a local one | Partly supported. Larger in size, but additive at the observed TRACON throughput. Superadditive only below about 80 departures per hour. |
| H2 | Aircraft rotations carry the delay after the stop | Supported. TR is 9.25 h with rotations vs 4.50 h without. |
| H3 | Passengers switch airports | Half supported. No measurable switching on Jan 11; passengers deferred their trips instead. |
| H4 | Costs fall on passengers and airlines, not on the FAA | First half supported. Passengers 84–92%, airlines 8–16%, FAA 0%. |
| H5 | Slack and metering beat extra capacity | Supported for stops of 3 h or more. |

The validation run reproduces the observed Jan 11 recovery: TR of 15.0 h simulated vs 15.5 h observed.

---

## Data classes

Every output is labelled with one of these classes:

- **observed**: straight from BTS, TSA, WMATA, DC taxi data or the FAA statement
- **derived**: computed from observed data
- **model**: from a Chapter 20 formula
- **simulated**: from a simulation run
- **provider-estimated**: modelled by a data vendor
- **assumption**: an input we chose; file names end in `_ASSUMED`
- **unavailable**: no data source exists

Rules this project follows:

- Synthetic data are never used.
- μ is never fitted to the event day.
- The departure backlog is a schedule backlog, not a measured runway queue.
- A simulated result is never presented as an observation.

## Folders

- `data/raw/`: the BTS ZIP. Not committed: 27 MB.
- `data/external/`: published parameters, T-100, TSA FOIA throughput (JSON extracts; the PDFs are not committed), WMATA, DC taxi, weather and fuel files.
- `data/processed/`: cleaned DMV flights, backlog curves, simulated series, the slim nationwide file, and the observed-series bundle used by the simulator.
- `data/templates/`: blank CSV schemas for WMATA, roads, hotels, short-term rentals and T-100.
- `outputs/tables/`: every result table, `data_availability_manifest.csv` and `data_dictionary.csv`.
- `outputs/figures/`: Figures 1–13.
- `outputs/report/`: the report.
- `simulator/`: the interactive simulator (`index.html`, `app.js`, `engine.js`, `data/`, `tests/`).
- `docs/`: guide, mathematics, worked example, results explanation, and the scripts that produce their numbers (`calc.js`, `calc_bwi200.js`).
- `notebooks/`: kept for exploration. The pipeline does not depend on it.
