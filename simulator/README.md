# NOTAM SoS Simulator (interactive)

A browser version of the scenario model in `src/scenario_sim.py`. It replays the January 18, 2023 schedule of every aircraft that touched DCA, IAD or BWI (3,065 legs). You add a departure stop and compare the result with the same day without it. The full user guide is [`../docs/SIMULATOR_GUIDE.md`](../docs/SIMULATOR_GUIDE.md).

## Run

```bash
python -m http.server 8000     # from this folder
# open http://localhost:8000
```

Serve the folder; opening `index.html` directly from disk will not load the data. React 18 and htm load from public CDNs.

## Files

- `engine.js`: the simulation engine, a line-by-line port of `build_chains`, `simulate` and `measures` from `src/scenario_sim.py`, plus the H3 switching model and the extra metrics. Deterministic: no random numbers. Works in the browser (`window.SimEngine`) and in Node (`module.exports`).
- `app.js`, `index.html`: the interface (React UMD + htm). Tabs: DMV overview, Queue & recovery, Aircraft rotations, National spread, Scenario comparison, Passengers & ground, Cost, Hypotheses, SoS architecture, Data & limits. Every number carries a data-class tag: observed Jan 11, Jan 18 schedule, simulation, PD-3 reference, assumption, or NYC proxy.
- `data/`: legs for Jan 18 and Jan 11, parameters, T-100 loads, observed series, Python reference tables and airport geography. Built from BTS, T-100, TSA, WMATA and DC taxi files by `src/export_sim_data.py`. No synthetic data.
- `tests/`: engine checks.

## Tests

```bash
node tests/parity.test.js      # 393/393 values equal the Python tables in ../outputs/tables
node tests/acceptance.test.js  # 12/12 acceptance criteria (each control changes what it should)
```

## Cost tab

The Cost tab computes the cost incidence of the current run live:

- airlines: aircraft-minutes held at the gate × A4A cost per minute
- passengers: passenger-hours × DOT value of travel time, plus rebooking waits and out-of-pocket costs when the cancellation option is on
- FAA: zero

Refunds are shown as a transfer, not a cost. Formulas, options and calibration are in the guide, Section 6.
