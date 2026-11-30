# Interactive Simulator Guide

**Project:** SYST 733 Group 3. The January 11, 2023 FAA NOTAM outage and the DMV air-transport System of Systems (DCA, IAD, BWI, Potomac TRACON).

This guide explains what the browser simulator in `simulator/` does, how to run it, how to set up an experiment, and how to read the results, including cost. The step-by-step mathematics are in `docs/PD3_scenario_mathematics_S1_S2.md`, and a fully worked single-airport example is in `docs/worked_example_BWI_200min.md`.

---

## 1. What the simulator is

The simulator is a browser port of the PD-3 scenario model (`src/scenario_sim.py`). It replays every flight leg flown on **Wednesday, January 18, 2023** (a normal day) by the 679 aircraft that touched DCA, IAD or BWI that day: 3,065 legs at airports across the U.S.

You then add a disruption, for example a 180-minute departure stop at one or more DMV airports. The engine simulates the same day twice:

1. **No-stop run:** the normal schedule with the same settings and no stop.
2. **Stop run:** the same day with the disruption.

Every result is the **difference** between the two runs (the *excess*). Because the engine has no random numbers, the same settings always give the same numbers.

| Property | Value |
|---|---|
| Engine | `simulator/engine.js`, a line-by-line port of the Python model |
| Parity with Python | 393 of 393 reference values reproduced exactly (`tests/parity.test.js`) |
| Acceptance checks | 12 of 12 pass (`tests/acceptance.test.js`) |
| Validation | National-pause preset gives TR = 15.0 h vs 15.5 h observed on Jan 11 |
| Data | BTS On-Time Performance, T-100, TSA FOIA, WMATA, DC taxi. No synthetic data |

---

## 2. How to run it

You need any static web server and an internet connection. React and htm load from public CDNs.

```bash
cd simulator
python -m http.server 8000
# open http://localhost:8000 in a browser
```

Opening `index.html` straight from the file system does not work, because browsers block `fetch()` of the JSON files from `file://`.

**Run the engine tests** (Node 18 or newer, no packages needed):

```bash
cd simulator
node tests/parity.test.js       # engine vs Python tables: 393/393
node tests/acceptance.test.js   # behavioural checks: 12/12
```

**Regenerate the step-by-step numbers** used in the docs:

```bash
cd docs
node calc.js              # S1 and S2 tables -> docs/calc.json
node calc_bwi200.js 200   # BWI-only stop of 200 min (any duration in minutes)
```

---

## 3. The model in one page

All times are minutes; ET = UTC − 5 h. Δ = 15-minute slots.

| Rule | Equation | Meaning |
|---|---|---|
| R1 Rotation | prev(i) = earlier leg of the same tail, landing where leg i departs | Links legs into aircraft rotations |
| R2 Turn | σᵢ = Schedᵢ − (Sched_prev + block_prev), τᵢ = min(MTT, σᵢ) | Scheduled turn, and required turn (MTT = 30 min) |
| R3 Own delay | ownᵢ = max(0, dd⁺ᵢ − πᵢ) | Delay the flight would have had anyway (from Jan 18 data) |
| R4 Readiness | **Readyᵢ = max(Schedᵢ + ownᵢ, Arr_prev + τᵢ)** | Ready when its time has come **and** the aircraft has arrived and turned |
| R5 Stop | A DMV departure whose Ready falls in [S, E) is held; released FCFS at E | The ground stop |
| R6 Slots | First slot k with n_airport + 1 ≤ cap and n_PCT + 1 ≤ 23; Depᵢ = max(t, 15k) | DCA 10, IAD 6, BWI 7 per slot; shared TRACON 23 per slot (92/h) |
| R7 Arrival | Arrᵢ = Depᵢ + blockᵢ + airᵢ | Uses each leg's observed block-time variation |
| R8 Parts | Delayᵢ = ownᵢ + inboundᵢ + queueᵢ | Inbound = waiting for the aircraft; queue = waiting for a slot or the stop |
| R10 Excess | Excessᵢ = Delayᵢ(stop) − Delayᵢ(no-stop) | own cancels out |

Airports outside the DMV have no capacity limit in the model: there, Depᵢ = Readyᵢ. Delay reaches them only through aircraft rotations.

**Two useful closed forms:**

- Queue clearing after a stop (fluid approximation): **T_clear ≈ B₀ / (cap − λ̄)**, where B₀ is the number of held flights and λ̄ is the new demand per slot.
- Delay carried by an aircraft when the inbound aircraft is the binding constraint: **Delayᵢ = Delay_prev + air_prev − (σᵢ − 30)**. Delay falls only by schedule buffer beyond 30 minutes, or when a flight runs faster than its scheduled block time.

---

## 4. The screen

### 4.1 Controls (left panel)

| Control | What it changes |
|---|---|
| Presets: S1 shared, S2 DCA only, S3 national, S4 slack + metering, Validation, Normal day | Load a standard scenario and run it. S2 changes only the stopped airports and keeps the current stop length and start time. |
| DCA / IAD / BWI | Which DMV airports stop departures (R5) |
| Shared regional stop | Shortcut for all three |
| Stop length / Start (ET) | The stop window [S, E). Lengths: 60, 105, 180 or 240 min |
| National pause | Also holds every non-DMV departure in the window, as on Jan 11 |
| Minimum turn time | MTT in R2 and R4: 20, 30 or 45 min |
| Rotation propagation | Off = aircraft do not carry delay to their next leg |
| Schedule slack | +15 min turn buffer (H5 lever) |
| Restart metering | Releases held flights by remaining legs instead of FCFS (H5 lever) |
| Capacity +25% | Raises μ at one airport (H5 lever) |
| PCT capacity | Baseline 92/h, +25% (115/h), or a custom value from 50 to 120/h |

Press **Run simulation** after changing a control. The line above the tabs shows the run that is displayed, for example `Run: S2 BWI 180 min @07:15`.

### 4.2 Headline KPIs

TR, excess DMV delay, maximum backlog, other airports affected, aircraft affected, and resilience loss R. Definitions are in Section 5.

### 4.3 Tabs

| Tab | What it shows |
|---|---|
| DMV overview | Map of the three airports and the PCT, backlog per airport, and an observed Jan 11 replay mode |
| Queue & recovery | Backlog curves, rolling mean delay vs normal, the TR threshold, and P(t) |
| Aircraft rotations | Any tail number leg by leg: Ready, Dep, Arr, inbound and queue parts, and the cause of each delay |
| National spread | U.S. map coloured by mean excess per airport, affected airports over time, delay by FAA region. Click an airport to see which aircraft brought the delay and where that delay started |
| Scenario comparison | Collect runs in one table, run the S1–S4 set, check additivity (H1), run the PCT capacity sweep, export CSV |
| Passengers & ground | TSA screening, WMATA and DC taxi data, and the airport-switching model (H3) |
| **Cost** | Live cost incidence for the current run (H4). See Section 6 |
| Hypotheses | H1–H5 with the experiment, the live result and the verdict |
| SoS architecture | The constituent systems and their links |
| Data & limits | Data sources, data-class tags, and model limits |

### 4.4 Timeline (bottom)

Play the day, change the speed, or jump to events such as the stop, restart, peak backlog and recovery. Maps and curves follow the clock. **Guided demo** (top right) walks through ten steps.

### 4.5 Data-class tags

Every number carries a tag: **observed Jan 11**, **Jan 18 schedule**, **simulation**, **PD-3 reference** (computed by the Python pipeline, not recomputed live), **assumption**, or **NYC proxy**. A simulated number is never presented as an observation.

---

## 5. Metrics

| Metric | Definition | Reads as |
|---|---|---|
| Excess DMV delay | Σ Excessᵢ over DCA, IAD and BWI departures = queue part + inbound part | Total extra departure minutes in the DMV |
| Excess elsewhere | Σ max(0, Excessᵢ) over non-DMV departures | Delay exported to the rest of the U.S. by aircraft |
| Affected airports | Non-DMV airports whose mean max(0, Excess) over their departures exceeds 15 min | Breadth of the national spread |
| Inbound share | Σ inbound ÷ Σ (inbound + queue) for DMV departures after the restart | How much of the post-restart delay is carried by late aircraft rather than the queue |
| **TR** (time to recovery) | Every 15 min, m(t) = mean DMV departure delay over the last 60 min, and m₀(t) for the no-stop run. TR = first t ≥ E after which m(t) − m₀(t) ≤ 15 min **for every later t** up to the horizon (04:00 next day), reported in hours after E | How long the region takes to return to normal |
| **R** (resilience loss) | P(t) = min(1, departures in the last 60 min ÷ scheduled in the last 60 min). R = Σ (1 − P(t)) × 0.25 h from S to S + TR | Lost throughput, expressed as equivalent hours of complete shutdown |
| Network stabilises | First time after which no airport gains more than 15 excess delay-minutes in any 15-min bin | When the national spread stops growing |

The 15-minute threshold in TR matches the BTS definition of a delayed flight. P(t) is capped at 1, so catching up after the stop does not cancel the earlier loss. P(t) is regional: in a single-airport stop it does not fall to zero, because the other two airports keep flying.

---

## 6. Cost tab (H4)

### 6.1 What it computes

```
Excess_i = max(0, Delay_i(stop run) − Delay_i(no-stop run))      over operated legs in scope

Airlines:    gate cost = Σ Excess_i × g,   g = $13.97 / $30.31 / $46.65 per aircraft-minute
             (A4A 2022 block-minute components: ownership $9.97 + other $4.00; high adds crew $32.68.
              Engines are off at the gate, so fuel and maintenance are excluded.)
Passengers:  time cost = Σ Excess_i × pax_i / 60 × VTTS,   VTTS = $50.0 / $66.4 / $82.2 per hour (DOT, 2023 $)
             cancelled = displaced × rebooking wait (switching model) × VTTS
             meals and lodging = displaced × $15–40 + displaced × 0.12 / 1.5 × $150   (× 0.5 / 1 / 2)
FAA:         0   (no compensation mechanism; DOT airline commitments cover only airline-controllable delays)
Share_p    = cost_p / Σ cost
Refund     = displaced × $277 × (0 to 1)   — a transfer from airlines to passengers, kept out of the total
```

`pax_i` is the T-100 average load for the carrier and route. Low, central and high use the low, central and high unit cost together.

**Why waiting passengers have a cost:** the passenger time line values lost time, not money spent. DOT's value of travel time savings is an opportunity cost based on wages. A passenger who arrives three hours late has lost those hours whether they waited at the gate, at home or on board, so every passenger on the flight counts.

### 6.2 Options

- **Scope:** *DMV departures only* matches the PD-3 scope. *Add national spread* also counts the legs the same aircraft fly elsewhere. T-100 loads cover DMV departures only, so the median DMV load is used outside the DMV (an assumption).
- **Cancellations (assumption):** the engine has no cancellations. This option cancels the most-delayed held departures at each stopped airport at the observed Jan 11 rates (DCA 19.3%, IAD 7.6%, BWI 8.6%). It displaces their passengers and removes those flights' minutes from the gate and time lines. Treat *off* as the lighter case and *on* as the heavier case.

### 6.3 Example results (07:15 start, central, DMV scope, no cancellations)

| Scenario | TR | Excess DMV (min) | Total cost | Passengers | Airlines | $ per excess minute |
|---|---|---|---|---|---|---|
| S2 IAD, 180 min | 2.00 h | 3,906 | $0.62 M | 81% | 19% | $159 |
| S2 BWI, 180 min | 2.75 h | 7,696 | $1.20 M | 81% | 19% | $156 |
| S2 BWI, 200 min* | 2.92 h | 9,247 | $1.43 M | 80% | 20% | $155 |
| S2 DCA, 105 min | 3.00 h | 6,975 | $0.70 M | 70% | 30% | $100 |
| S2 DCA, 180 min | 8.75 h | 21,145 | $2.10 M | 69% | 31% | $99 |
| S2 DCA, 240 min | 13.00 h | 35,792 | $3.55 M | 69% | 31% | $99 |
| S1 shared, 180 min | 9.25 h | 32,753 | $3.92 M | 75% | 25% | $120 |
| S1 shared, 180 min, with cancellations | 9.25 h | 32,753 | $7.71 M | 93% | 7% | — |

\* 200 minutes is not in the stop-length menu. Run it with `node docs/calc_bwi200.js 200`.

What the table shows:

- Cost grows faster than stop length: DCA from 105 to 180 min is 1.7 times longer but 3 times more costly.
- An excess minute costs more at IAD and BWI than at DCA, because their flights carry more passengers.
- Cancellations are what push the passenger share above 90%.
- The FAA's share is zero in every case.

### 6.4 How far to trust the cost numbers

Scenario costs are **counterfactual estimates**: simulated quantities multiplied by published unit costs. To calibrate, the same procedure was applied to the Validation preset (national pause, 06:00 + 180 min, with cancellations):

| | Model | PD-3, from observed Jan 11 data |
|---|---|---|
| Total, central | $7.43 M ($4.8–10.4 M) | $11.86 M ($7.9–17.0 M) |
| Passengers | 88.8% | 86.6% |
| Airlines | 11.2% | 13.4% |
| FAA | 0% | 0% |

The model reproduces the **incidence** (who pays) but understates the **level** by about a third, in line with its lower delay minutes and the parts it does not model (aircraft outside the 679, crews, missed connections, taxi and airborne time). Report scenario costs as ranges, compare scenarios with each other rather than quoting absolute forecasts, and describe them as estimates for a hypothetical stop.

**Refunds.** A cancelled passenger who chooses not to travel is owed a refund whatever the cause, including an FAA outage. Public data do not show how many passengers took refunds on Jan 11. Airlines announced fee-free rebooking, and DOT complaint data are monthly and national. The tab therefore shows refunds as a 0–100% range. If every displaced passenger on Jan 11 had been refunded, the airline share would rise from 13% to about 30%, and passengers would still bear about 70%.

---

## 7. How to run an experiment on one airport

1. Press **S2 DCA only** to reset the levers. Check Stop length = 180 and Start = 07:15. The S2 preset keeps these from the previous run.
2. Under *Disruption*, select only the airport you want (for example **IAD**). Leave **National pause** off.
3. Press **Run simulation** and confirm the run label, for example `Run: S2 IAD 180 min @07:15`.
4. Read the results in this order:
   1. KPIs: TR, excess, affected airports.
   2. **Queue & recovery:** peak backlog and when it clears. Compare with T_clear ≈ B₀ / (cap − λ̄).
   3. **Aircraft rotations:** the aircraft that carried the delay longest.
   4. **National spread:** where the delay went.
   5. **Cost:** total, range and shares, with cancellations off and on.
5. In **Scenario comparison**, press **Add current scenario**. Repeat with one change at a time (another airport, another duration, MTT, slack, metering), then **Copy results as CSV**.

Useful checks:

- Turn **Rotation propagation** off. Excess elsewhere and affected airports fall to zero, and TR shrinks to roughly the queue-clearing time. This isolates H2.
- Set **PCT capacity** to custom values below about 80/h. S1 becomes worse than the sum of the three S2 runs. This shows when the shared TRACON matters (H1).

---

## 8. Hypothesis verdicts and why

| | Hypothesis | Verdict | Reason |
|---|---|---|---|
| H1 | A shared regional stop (S1) is worse than a local one (S2) | **Partly supported** | S1 is larger than any single S2 (32,753 vs 21,145 excess minutes; 50 vs 29 affected airports), so it is worse in size. But it is **additive**: the three S2 runs sum to 32,747 min, within 6 min of S1. At the observed TRACON throughput (92/h), the shared airspace is not a bottleneck: raising PCT capacity by 25% changes no departure time. The hypothesised extra interaction effect appears only if PCT capacity falls below about 80/h (+2,823 min at 80/h, +10,392 at 70/h). Breadth is not additive (50 affected airports vs 29 + 3 + 8 = 40), and TR is not additive. |
| H2 | Aircraft rotations carry the delay after the stop | Supported | TR 9.25 h with rotations vs 4.50 h without. Inbound share after restart 65–89%. Observed late-aircraft share after noon on Jan 11: 74–83%. |
| H3 | Passengers switch airports | Half supported | No measurable switching on Jan 11 (DCA share of DMV screenings 34.4% vs 34.5%). The morning screening share was the lowest of 17 weekdays at DCA and BWI: people deferred instead. The switching model helps 0–3% of passengers without cancellations and 8–24% with them. |
| H4 | Costs fall on passengers and airlines, not on the FAA | First half supported | Passengers 84–92%, airlines 8–16%, FAA 0% (70–92% for passengers once refunds are allowed for). The part of the hypothesis about taxis and Metro gaining is not supported: they did not gain on Jan 11. |
| H5 | Slack and metering beat extra capacity | Supported for long stops | For stops of 3 h or more, slack plus metering roughly halves TR. For short stops, single-airport capacity helps more. |

---

## 9. Limitations

- One base day (Jan 18, 2023) and reporting carriers only. Aircraft that never touched the DMV that day are not included.
- No cancellations, aircraft swaps or spare aircraft in the engine. Crews stay with their aircraft, with no duty-time limits.
- Airports outside the DMV have no capacity limits or queues.
- Departure delay stands in for arrival delay. Missed connections are not counted.
- All delay is treated as gate hold, because the engine does not separate taxi and airborne time.
- Because of these limits, absolute delay and cost totals are lower bounds. Comparisons between scenarios are more reliable than single totals.

---

## 10. Reproducing the simulator data

`simulator/data/*.json` is committed and is the exact data the tests run on. `src/export_sim_data.py` rebuilds the leg and observed files from the pipeline outputs (it needs the BTS ZIP in `data/raw/`). Two later steps were applied to the committed files: NaN values were written as `null` so the browser can parse the JSON, and `geo.json` gained airport coordinates and FAA regions for the national map. If you regenerate the data, re-apply those two steps and re-run both test files.
