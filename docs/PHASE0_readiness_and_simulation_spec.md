# Phase 0: Analysis Readiness Report and Simulation Specification

**Project:** SYST 733 Group 3. January 11, 2023 NOTAM outage and the DMV air transit SoS.
**Purpose:** decide, before any interactive build, whether the research is complete, consistent and implementable, and fix what can be fixed with the evidence on hand.
**Inputs reviewed:**
- `PD-3_SoS_Modeling_Simulation_Analysis.docx` (full text)
- `PD3_results_explained.md`
- `outputs/report/report.md`
- every table in `outputs/tables/`
- the model code in `src/` (`scenario_sim.py`, `aircraft_network.py`, `reconstruct_backlog.py`, `h3_*`, `h4_incidence.py`)
- the raw BTS, T-100, TSA, WMATA and DC taxi files

**New work done for this audit:** `src/phase0_audit.py`, which writes:
- `phase0_turn_times.csv`
- `phase0_sensitivity_mtt.csv`
- `phase0_validation_matched.csv`
- `phase0_pct_capacity_sweep.csv`

Status of the build: **not started.** Waiting for approval (section 7).

---

## 1. Readiness table

| # | Component | Status | Missing work found | Action taken in Phase 0 | Ready for simulation? |
|---|---|---|---|---|---|
| 1 | SoS definition and architecture | READY | — | Checked against PD-1/PD-3; constituents and couplings match the code | Yes |
| 2 | Research questions, H1–H5 | READY | Revised wording in PD-3 §8 must be used, not the PD-2 wording | Mapped each hypothesis to an experiment (§5.9) | Yes |
| 3 | Airport queue model and maths | READY | The interactive spec's fluid backlog B(t+Δt) = max(0, B + A − S) is not the code's form; the code uses 15-min slot capacity | Showed the two are the same rule at Δt = 15 min (§5.3) | Yes |
| 4 | Aircraft rotation / tail replay | PARTIALLY READY | Works at DCA and BWI. At IAD the replay misses the tail (1.0 h vs 11.1 h observed) because BTS lacks many IAD carriers | Kept as a stated data limit; no fix possible without non-BTS schedules | Yes, with IAD caveat shown in UI |
| 5 | Minimum turn time (MTT) | PARTIALLY → READY | MTT 20/30/45 was assumed, not measured | **Measured from BTS** (§3.1): when the inbound was late, observed turns had p05 = 24, p10 = 27, p25 = 32, median = 41 min (n = 220, 5 comparison days). MTT = 30 (between p10 and p25) is supported; 20 and 45 stay as sensitivity bounds | Yes |
| 6 | Delay propagation across legs | READY | Own-delay term and slack implementation were undocumented | Documented exactly (§5.4); confirmed slack = reduced required turn, equivalent to schedule padding for propagated delay | Yes |
| 7 | National network propagation | PARTIALLY READY | No capacity outside DMV; no cancellations; crews stay with aircraft; reporting carriers only | Limits documented; magnitude gap re-measured with matched definitions (#14) | Yes, as "lower bound" |
| 8 | Scenarios and experimental design | READY | Two-airport stop (DCA+IAD) never run; start time fixed | Ran DCA+IAD (additive: 25,060 vs 25,051 min); start time made a parameter | Yes |
| 9 | Recovery and resilience metrics | **PARTIALLY READY** | **Three different "recovery" rules are mixed in PD-3** (see §4, I-1); the simulator's TR is censored at midnight (MTT = 45 gives NaN) | Defined one TR rule for model-vs-observed comparisons, with the horizon extended to 04:00 next day; re-computed observed TR = 15.5 h | Yes, after the definitions in §5.7 are adopted |
| 10 | Passenger behaviour and ground transport | PARTIALLY READY | Rebooking model only (no ABM); switching inputs are assumptions; no DC rideshare data | TSA test and switching model kept; switching parameter exposed as an assumption | Yes, labelled observed vs model vs assumption |
| 11 | Economic impact and cost allocation | PARTIALLY READY | Airline cost is a lower bound; meals and lodging assumed; gate minutes differ by 3 between two scripts (58,663 vs 58,666) | Noted; difference is rounding of comparison-day means | Yes, as reference results (not recomputed live) |
| 12 | Sensitivity and interventions | PARTIALLY → READY | H1/H5 results only at MTT = 30; PCT result never stress-tested | **Ran MTT 20/30/45 for every H1/H5 case, and a PCT capacity sweep** (§3.2–3.3) | Yes |
| 13 | Data sources, quality, limits | READY | — | Provenance table (§5.2) | Yes |
| 14 | Validation against history | **PARTIALLY READY** | PD-3 compared simulated TR (13.5 h after a 10:15 restart, rolling-delay rule) with observed 14–15 h (after 09:00, backlog rule): different rules and reference points | **Re-ran with matched rule and reference** (§3.4): observed 15.5 h vs model 14.75–15.0 h; delay gap −24% to −37% depending on the stop window | Yes for timing; magnitude stays a lower bound |

---

## 2. Major analytical gaps

1. **Recovery is defined three ways.** The validation in PD-3 compared numbers made with different rules (I-1 below). Fixed for the simulation spec, but **the PD-3 text needs a correction.**
2. **The "PCT is not binding" result is conditional.** It holds at the estimated C_PCT = 92 departures/h. That is the highest combined departure rate *observed* on normal days, so it is a lower bound on what PCT can do. If PCT could only handle 80/h or less, the shared stop would become clearly worse than the sum of the single-airport stops (§3.3).
3. **The stop window that best matches the data is earlier than the one used.** Observed DMV departures fell to about zero from **06:00–06:15 to 09:00** (§3.4), but the scenarios start at 07:15. With the observed window, the excess-delay gap shrinks from −37% to −24%.
4. **No cancellations in the scenario engine** (except the rebooking variant), no crew legality, no capacity outside the DMV. These cause the magnitude gap; none can be fixed without data we do not have (§6).
5. **IAD tail coverage.** BTS lacks many IAD carriers (international and foreign carriers), so IAD rotations are under-linked.

---

## 3. Calculations completed in Phase 0

### 3.1 Turn times measured from BTS (`phase0_turn_times.csv`)

Linked legs on the 5 comparison days (same tail, previous destination = this origin):

| Measure (min) | DCA | IAD | BWI | Other airports | All |
|---|---|---|---|---|---|
| Scheduled turn, p05 / p10 / p25 / median | 35 / 40 / 45 / 55 (n = 1,681) | 45 / 45 / 55 / 67 (n = 324) | 40 / 40 / 50 / 55 (n = 961) | 33 / 35 / 45 / 55 (n = 8,642) | — |
| Observed turn when the inbound landed after the next scheduled departure, p05 / p10 / p25 / median | 26 / 26.4 / 29 / 36 (n = 25) | 23.6 / 27.2 / 35.5 / 44 (n = 7) | 29.8 / 32.5 / 39.2 / 45.5 (n = 16) | 23.6 / 27 / 32 / 41 (n = 172) | **24 / 27 / 32 / 41 (n = 220)** |

**Reading:** when a late inbound forces a short turn, the fastest 10–25% of turns take 27–32 minutes, and the fastest 5% take 24. So MTT = 30 is a defensible central value for a *minimum* turn. MTT = 20 is faster than almost every observed turn, and MTT = 45 is above the median binding turn (41), so it is conservative. The DMV sample sizes are small, so one MTT for all airports is kept.

### 3.2 Sensitivity of H1/H5 to MTT (`phase0_sensitivity_mtt.csv`)

| 180-min stop | MTT 20 | MTT 30 | MTT 45 |
|---|---|---|---|
| S1 excess DMV delay (min) | 30,605 | 32,753 | 35,797 |
| Sum of the three S2 runs | 30,605 | 32,747 | 35,787 |
| S1 TR (h after restart) | 6.75 | 9.25 | > 14.75 (censored) |
| S1 + slack 15 + metering, TR | 4.75 | 4.75 | 6.5 |
| S1 + DCA +25%, TR | 6.75 | 9.0 | > 14.75 |
| S1 + PCT +25%, TR | 6.75 | 9.25 | > 14.75 |
| Other airports with mean excess > 15 min | 37 | 50 | 71 |

- **H1 additivity holds at every MTT**, and also for a two-airport stop: DCA+IAD 25,060 vs 25,051 min at MTT 30.
- **H5's ranking holds at every MTT:** slack + metering gives the shortest TR in all three cases. The size of the gain depends on MTT, and is largest at MTT 30 and 45.

### 3.3 When does the shared TRACON bind? (`phase0_pct_capacity_sweep.csv`, S1, 180 min, MTT 30)

| C_PCT (dep/h) | S1 excess (min) | Sum of S2 (min) | S1 minus sum (superadditive) | S1 TR (h) |
|---|---|---|---|---|
| 60 | 55,184 | 34,804 | **+20,380** | > 14.75 |
| 70 | 42,724 | 32,332 | **+10,392** | 13.5 |
| 80 | 35,434 | 32,611 | +2,823 | 9.25 |
| 92 (used) | 32,753 | 32,747 | +6 | 9.25 |
| 97 (= sum of μ) | 32,753 | 32,747 | +6 | 9.25 |

**Mechanism:**
- **At 92/h the shared cap is just redundant.** In 15-minute slots the airports allow 10 + 6 + 7 = 23 departures, and the PCT allows 23. PCT is full in about 10 bins, but only when all three airports are full too, so raising it changes nothing.
- **Below about 80/h the shared cap becomes the bottleneck,** and the shared failure turns superadditive, exactly as PD-2's H1 predicted.
- **Correct statement of H1's mechanism:** "Not supported *at the observed PCT throughput*; it would hold if the shared airspace could release fewer than about 80 departures an hour."

### 3.4 Validation with matched definitions (`phase0_validation_matched.csv`)

**Setup:**
- **Rule:** TR is the first time after 09:00 ET after which the rolling 60-min mean departure delay at DCA+IAD+BWI stays within 15 minutes of the baseline.
- **Horizon:** 04:00 ET next day.
- **Baselines:** comparison days for the observed day; the no-stop run for the model.

Observed departure gap (gate departures per 15 min on Jan 11 vs normal): close to zero at all three airports from about 06:00–06:15 until 09:00. IAD restarted at 08:30, DCA at 09:00, BWI at 09:15.

| Case | TR after 09:00 (h) | Excess DMV delay (min) | Gap to observed delay |
|---|---|---|---|
| **Observed Jan 11** | **15.5** | **58,663** | — |
| National pause 07:15 + 105 min (official stop length) | 3.5 | 11,490 | −80% |
| National pause 07:15 + 180 min (used in PD-3) | 14.75 | 36,975 | −37% |
| **National pause 06:00 + 180 min (observed gap)** | **15.0** | **44,764** | **−24%** |
| National pause 06:00 + 240 min | 17.25 | 75,836 | +29% |

**Conclusions:**
- **Timing validates** when the stop window is taken from the data: 15.0 h modelled vs 15.5 h observed.
- **The official 105-minute pause does not reproduce the day.** The departure gap seen in BTS is what matters.
- **Proposed validation case:** "national pause, 06:00–09:00".

---

## 4. Inconsistencies found in the existing research

| ID | Where | Issue | Proposed fix |
|---|---|---|---|
| I-1 | PD-3 §2.2, §6.1; results md §2; web page | Three recovery rules: (a) backlog-envelope rule (observed 14.1/11.1/15.1 h after 09:00); (b) PD-2 rolling-delay rule on observed (≥ 15 h, censored at midnight); (c) rolling-delay rule in the simulator, counted from the scenario's own restart. PD-3 compared (c) 13.5 h with (a) 14–15 h | Use rule (b/c) with a 04:00 horizon and a 09:00 reference for all model-vs-observed comparisons (§5.7); report the backlog rule only as "observed backlog clearance". Update PD-3 text: model 14.75–15.0 h vs observed 15.5 h |
| I-2 | PD-3 §6.3, §5; md §5, §11 | "PCT is not a bottleneck" stated without condition | Add the §3.3 threshold (≈ 80 dep/h) |
| I-3 | PD-3 §2.2 | Validation stop window 07:15 + 180 does not match the observed 06:00–09:00 gap | Use the observed gap as the validation case (§3.4); keep 07:15 as the scenario start for H1/H5 comparability |
| I-4 | PD-3 §4.3 | "Slack" not defined in the code's terms | Define: required turn reduced by s minutes; equal to schedule padding for propagated delay; the baseline run also has slack |
| I-5 | PD-3 §4.3 | Own (non-propagated) delay comes from the base day's observed delays: base-day noise is kept in every scenario | State it; the interactive engine keeps it (it is what makes the no-stop run match 6.6 vs 6.1 min) |
| I-6 | h4 vs cost_estimates | Gate minutes 58,666 vs 58,663 | Rounding of comparison-day means; report 58,663 |
| I-7 | Simulator measures | TR censored at about midnight (NaN at MTT 45) | Extend the grid to 04:00 ET |
| I-8 | Observed R (3.94 h) vs simulated R (2.70 h) | Different P(t): observed includes cancellations; the model has none | Do not compare R across observed and model; compare R only between scenarios |
| I-9 | Web page US view | The "affected airports" count over time uses cumulative minutes ÷ legs to that time, not the final rule | In the new app, compute the count with the metric definition in §5.7 |
| I-10 | Spec text "taxi trips to Dulles 24 → 45" | It is DC-licensed taxi drop-offs at IAD for the whole day (comparison-day mean 24); small counts, z = 2.5 | Label exactly so |

---

## 5. Simulation-ready specification

### 5.1 Scope and data classes (shown on every number in the UI)

| Class | Content | Never shown as |
|---|---|---|
| **Observed Jan 11** | BTS flights (DMV-touching tails), backlog B(t), TSA hourly, WMATA station entries, DC taxi hourly, delay causes | model output |
| **Baseline schedule Jan 18** | BTS schedule, tails, block times, own delays of the normal Wednesday | Jan 11 events |
| **Replay** | Rotation replay of Jan 11 (M0/M1) | observation |
| **Simulation** | Any user-configured run of the engine on the Jan 18 schedule | observation |
| **Reference result** | PD-3 tables (costs, H3 TSA tests, switching model) | live engine output |
| **Assumption** | Parameters chosen by us (MTT range, transfer times, meals) | finding |
| **NYC proxy** | NYC TLC taxi and for-hire data | DMV data |

**No synthetic data is needed:** real BTS legs exist for both days.

### 5.2 Inputs and provenance

| Input | File | Source | Class |
|---|---|---|---|
| Legs, Jan 18: tail, carrier, origin, dest, sched (UTC), block, air_var, dep_delay | from the BTS zip via `load_day` | BTS On-Time, Jan 2023 | Baseline |
| Legs, Jan 11 (same fields) | same | BTS | Observed |
| μ_a = 42, 27, 28 dep/h | `rate_estimates.csv` | max rolling 60-min departures, comparison days | Derived |
| C_PCT = 92 dep/h | `scenario_setup.csv` | max combined rolling 60-min departures | Derived (lower bound) |
| MTT = 30 (20–45) | §3.1 | BTS turns | Derived + sensitivity |
| Observed B(t), TSA, WMATA, taxi series | existing tables | as listed | Observed |
| Reference cost and H3 results | `h4_*.csv`, `h3_*.csv` | PD-3 | Reference |

### 5.3 Airport capacity and backlog rules

- **Slots.** Time is cut into Δ = 15-minute slots. Airport a may release at most ⌊μ_a·Δ/60⌋ departures per slot (DCA 10, IAD 6, BWI 7), and all three together at most ⌊C_PCT·Δ/60⌋ (23).
- **Departure time.** A flight ready at t takes the first slot k ≥ ⌊t/Δ⌋ that has room at both its airport and PCT, and does not fall inside a stop at its airport. Its departure time is dep = max(t, kΔ).
- **Equivalence to the fluid form.** For airport a this is the spec's update B(t+Δ) = max(0, B(t) + A(t) − S(t)), with A = flights becoming ready, S(t) = min(B + A, slot capacity), and S = 0 during a stop. The slot form additionally gives each flight its own departure time.
- **Backlog (reported, same rule as the observed series).** B_a(t) = #{DMV departures at a with sched ≤ t < dep}.
- **Utilization.** ρ_a(t) = (departures in the last 60 min) / μ_a. The demand rate λ_a(t) is the number of scheduled departures in the last 60 min.
- **Queue benchmark** (Winston ch. 20, analytic, shown beside the engine):
  - L = ρ/(1−ρ), Lq = ρ²/(1−ρ), W = 1/(μ−λ), Wq = λ/(μ(μ−λ)), and L = λW.
  - It is labelled as the independent-airport benchmark (model M0). It explains why a single queue clears in 1–4 h.

### 5.4 Aircraft rotation rules (exactly as in `scenario_sim.py`)

For legs i of the base day sorted by tail and scheduled time:

- **Link.** prev(i) = i−1 if the tail is the same, Dest(i−1) = Origin(i), and the scheduled turn σ_i = sched_i − (sched_{i−1} + block_{i−1}) lies in [0, 1440] minutes. Otherwise i starts a chain.
- **Required turn.** τ_i = min(MTT, σ_i). If a schedule plans a shorter turn than MTT, no artificial delay is added.
- **Own delay** (base-day noise that is not propagated):
  - schedule slack ψ_i = max(0, σ_i − τ_i)
  - observed propagated part π_i = max(0, dd⁺_{i−1} + air_{i−1} − ψ_i)
  - own_i = max(0, dd⁺_i − π_i), where dd⁺ is the observed departure delay, floored at 0.
- **Readiness** (the spec's equation, plus own delay and design slack s ∈ {0, 15}):
  **Ready_i = max(sched_i + own_i, Arr_{prev(i)} + max(τ_i − s, 0))**
- **Departure.**
  - DMV origin: Dep_i = slot(Ready_i), using §5.3 and the stop rule in §5.5.
  - Other origin: Dep_i = Ready_i, or the end of the national pause if Ready_i falls inside it. There is no capacity limit outside the DMV.
- **Arrival.** Arr_i = Dep_i + block_i + air_i.
- **Delay and its parts.**
  - Delay_i = Dep_i − sched_i
  - inbound part = max(0, Arr_prev + max(τ_i − s, 0) − (sched_i + own_i))
  - queue part = Dep_i − Ready_i
- **No substitutions.** No aircraft swaps and no spares: a tail can only fly its own chain, which satisfies "no infinite replacement aircraft".
- **Worked example** (the spec's): sched = 10:15, Arr_prev = 11:00, MTT = 30, s = 0, own = 0 → Ready = max(10:15, 11:30) = 11:30, so delay = 75 min, all of it inbound. The UI shows this trace for any clicked flight.

### 5.5 Event processing

1. Put every chain's first leg in a min-heap keyed by its ready time.
2. Pop the earliest leg.
   - If its origin is a stopped DMV airport and Ready lies in [S, E), hold it.
   - Otherwise depart it (§5.4) and push its successor with its new ready time.
3. When the next heap time reaches the release time E, release all held flights in order:
   - first-come-first-served by ready time, or
   - with **metering**, by the number of remaining legs on the tail (most first, ties by ready time).
   Each held flight still has to win a slot.
4. National pause: only non-DMV departures with Ready in [S, E) move to E.
5. The engine is deterministic: there is no randomness, so the same inputs always give the same outputs.

### 5.6 Scenarios (all parameters live)

| Parameter | Values | Default |
|---|---|---|
| Stopped airports | any non-empty subset of {DCA, IAD, BWI} | all three |
| Stop start | 05:00–12:00 ET in 15-min steps | 07:15 |
| Stop length | 60, 105, 180, 240 min | 180 |
| National pause | on / off (same window) | off |
| MTT | 20, 30, 45 | 30 |
| Rotation propagation | on (M1) / off (M0: Ready = sched + own) | on |
| Slack s | 0 / 15 | 0 |
| Metering | on / off | off |
| μ_DCA, μ_IAD, μ_BWI | baseline / +25% | baseline |
| C_PCT | baseline 92, +25%, and a free slider 50–120 (to show the binding threshold) | 92 |

**Preset scenarios:**

| Preset | Stopped airports | National pause | Levers |
|---|---|---|---|
| S1 shared | DCA, IAD, BWI | off | none |
| S2 local | one airport | off | none |
| S3 national | DCA, IAD, BWI | on | none |
| S4 intervention | DCA, IAD, BWI | off | any of the levers |
| Validation | DCA, IAD, BWI | on, 06:00–09:00 | none |

### 5.7 Metrics (every number in the dashboard)

Each run is compared with a no-stop run that has the same levers.

| Metric | Definition |
|---|---|
| Excess DMV delay | Σ over DMV departures of (Delay − Delay_base) |
| Excess delay elsewhere | Σ over non-DMV departures of max(0, Delay − Delay_base) |
| Affected airports | count of non-DMV airports whose mean max(0, ΔDelay) per departure exceeds 15 min |
| Affected aircraft | tails with any leg ΔDelay > 15 min |
| Delayed legs | legs with ΔDelay > 15 min |
| Max delay | max over legs of ΔDelay |
| Max backlog | max over t and a of B_a(t) |
| **TR** | first t ≥ the restart E after which the rolling-60 mean DMV departure delay − baseline ≤ 15 min stays true until 04:00 next day. Reported as hours after E; for validation, as hours after 09:00 |
| **R** | Σ over 15-min grid points in [S, S + TR] of (1 − P(t))·0.25 h, where P(t) = min(1, departures in the last 60 min ÷ scheduled in the last 60 min). The 60-min window is a smoothing |
| Inbound share | inbound part ÷ (inbound + queue) for DMV legs scheduled after E |
| Regional spread | excess delay grouped by FAA region of the origin airport (new; computed from airport states) |
| Network stabilisation | first time after which no airport gains more than 15 excess minutes per 15 min (new) |

### 5.8 Passenger and ground layer

- **Shown as observed:**
  - TSA hourly screenings, with the morning-share test and the DCA share-of-DMV test
  - WMATA Reagan and Dulles station entries
  - DC taxi trips to and from DCA by hour, and drop-offs at IAD for the day
- **Shown as a model:** the switching model from `h3_switching_model.py`, re-implemented in the engine on the simulated departures.
  - User parameters: transfer time factor, re-check-in time, minimum gain, and rebooking with the same carrier or any carrier.
  - Output: passengers for whom switching helps, and the extra load at each receiving airport.
  - The "switching parameter" in the spec is this rule; it never reads as observed behaviour.
- **NYC proxy:** a separate, labelled card.
- **Costs:** PD-3 reference results with their ranges, plus a live "passenger-hours of delay × VTTS" line driven by the engine's excess delay and T-100 loads. That line is labelled as the time-cost part only.

### 5.9 Hypothesis → experiment map

| H | Experiment in the engine | Metrics | Reference result to reproduce |
|---|---|---|---|
| H1 | S1 vs each S2 vs sum of S2; DCA+IAD; C_PCT slider | excess, TR, R, affected airports, superadditive minutes | 32,753 vs 32,747 min; threshold about 80 dep/h |
| H2 | Propagation on/off (M1 vs M0) for the same stop; observed Jan 11 delay-cause shares | inbound share, TR | 88.5% inbound (national 180); 74–83% observed late-aircraft share |
| H3 | Observed TSA tests (reference); switching model on simulated runs | share helped, by S1/S2 and stop length | 0.2–6.5% (delayed), 11–48% (cancelled) |
| H4 | Reference incidence table; live time-cost line | $ by party | 84–92% passengers, FAA 0 |
| H5 | S1 with slack, metering, μ +25%, C_PCT +25% | TR, excess, spread | 9.25 / 6.75 / 9.0 / 4.75 / 9.0 / 9.25 h |

### 5.10 Validation methodology

1. **Parity.** The browser engine must reproduce `scenario_h1_h5.csv` and `phase0_sensitivity_mtt.csv`, within 1 minute on delays and exactly on TR, before any UI is built. This is an automated Node test.
2. **Historical.** Run the validation preset (06:00–09:00 national pause) and show it next to observed Jan 11 using the same rules: TR 15.0 vs 15.5 h, excess −24%.
3. **Normal day.** The no-stop run gives a mean DMV departure delay of 6.6 min against 6.1 observed.
4. **Monotonicity checks:**
   - longer stop → more delay
   - higher MTT → more delay
   - higher μ → lower or equal TR
   - PCT only matters below about 80/h

### 5.11 Proposed architecture

```
data/            legs_base_2023-01-18.json  (≈3,065 legs incl. tail numbers)
                 legs_obs_2023-01-11.json   (≈2,700 legs)
                 observed_series.json       (B(t), TSA, WMATA, taxi, delay causes)
                 reference_results.json     (PD-3 tables: costs, H3 tests)
engine/          aircraftModel.js   build_chains: links, τ, own delay
                 airportModel.js    slot capacity, backlog, utilisation
                 simulationEngine.js heap event loop, stop/release, national pause
                 metrics.js         §5.7 definitions
                 passengerModel.js  switching model
                 scenarioManager.js presets, comparison runs (Web Worker)
tests/           parity.test.js     engine vs Python tables
ui/              React (UMD, pinned) single page: map (SVG), network graph, charts,
                 timeline, comparison table, maths panels, guided demo
```

- **Look:** dark navy research design, per the build spec. It is a separate app from the watercolour page.
- **Data size:** about 700 KB, so it is published from files next to the page.
- **Performance:** one run in JavaScript is expected to take under 100 ms. A comparison of about 12 runs goes to a Web Worker so playback stays smooth.

---

## 6. Data still missing (cannot be filled from what we have)

| Need | Why | Where it could come from |
|---|---|---|
| Airline cancellation decisions and crew legality | Main cause of the −24% magnitude gap | Airline internal data (not public); a rule-based proxy is possible but would be an assumption |
| Non-BTS carriers at IAD (international, foreign) | IAD rotation tail | OAG or Cirium schedules (licensed) |
| Actual flight tracks | Real paths for the plane animation | OpenSky ADS-B history (needs an account and access request) |
| Hotel and DC rideshare trips | H4 second half, passenger layer | STR / CoStar, AirDNA, TNC data requests |
| Second event for out-of-sample validation | Validation without re-tuning | BTS Jan 2025 (DCA closure); needs a BTS download through the browser |
| Official event timestamps (NOTAM failure, ground-stop order and lift) | Timeline "jump to events" | FAA statements; to be verified with sources before showing |

---

## 7. Decisions needed before building

1. **Validation stop window:** adopt the observed 06:00–09:00 departure gap as the validation preset, keeping 07:15 for H1/H5 comparisons?
2. **Cancellations:** keep the engine without cancellations (as in the research), or add an optional, labelled "cancel the most-delayed X% at the stopped airports" rule (an assumption)?
3. **Fix PD-3 now?** Correct I-1, I-2 and I-3 in the Word document and the results markdown before the build?
4. **Style:** a dark navy research app (per the build spec), separate from the watercolour explainer?
5. **Second-event validation:** required before the build, or listed as future work?
